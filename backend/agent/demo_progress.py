"""Where the live demo is up to, tracked apart from the chat history.

The chat history says what the agent *generated*; this records what the prospect actually
*heard*, per product-map feature, so an interrupted walkthrough resumes from the cut-off
point instead of restarting. The browser acknowledges each agent turn once its audio has
finished playing (``voice.played``); a ``turn.cancel`` turns every unacknowledged line into
"cut off". Callers with no browser to acknowledge (eval, LiveKit, no TTS) mark lines heard
as soon as they are sent.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field

FeatureStatus = Literal["pending", "in_progress", "partial", "done"]

_MAX_RECENT = 6
_MAX_CUT_OFF = 3
_LINE_CHARS = 160
_LEAD_IN = re.compile(r"^(?:first|next|then|finally|now)\s*,?\s+", re.IGNORECASE)


def normalize_line(text: str) -> str:
    """Compare spoken lines regardless of the "First, / Next, / Finally," lead-in and punctuation."""
    clean = _LEAD_IN.sub("", text.strip())
    clean = re.sub(r"[^\w\s]", " ", clean.lower())
    return " ".join(clean.split())


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= _LINE_CHARS else f"{text[: _LINE_CHARS - 1]}…"


class FeatureProgress(BaseModel):
    feature_id: str
    name: str
    page: str = ""
    status: FeatureStatus = "pending"
    actions_finished: bool = False
    heard: list[str] = Field(default_factory=list)


class SentLine(BaseModel):
    text: str
    feature_id: str | None = None


class DemoProgress(BaseModel):
    """Per-call demo progress. Lives on ``CallState.demo``."""

    product: str = ""
    features: list[FeatureProgress] = Field(default_factory=list)
    current_feature_id: str | None = None
    return_to: str | None = None
    recent_heard: list[str] = Field(default_factory=list)
    cut_off: list[str] = Field(default_factory=list)
    unacked: dict[str, SentLine] = Field(default_factory=dict)

    # ---- plan -------------------------------------------------------------------------

    def rebuild(self, product_map: dict[str, Any]) -> None:
        """Start a fresh plan from the active product map (Orbit or a just-studied website)."""
        self.product = str(product_map.get("product") or "")
        self.features = [
            FeatureProgress(
                feature_id=str(f.get("id")),
                name=str(f.get("name") or f.get("id")),
                page=str(f.get("page") or ""),
            )
            for f in product_map.get("features") or []
            if f.get("id")
        ]
        self.current_feature_id = None
        self.return_to = None
        self.recent_heard = []
        self.cut_off = []
        self.unacked = {}

    def same_product(self, product_map: dict[str, Any]) -> bool:
        """True when the map describes the product already being demoed (keep its progress)."""
        ids = [str(f.get("id")) for f in product_map.get("features") or [] if f.get("id")]
        return (
            bool(self.features)
            and self.product == str(product_map.get("product") or "")
            and (ids == [f.feature_id for f in self.features[: len(ids)]])
        )

    def feature(self, feature_id: str | None) -> FeatureProgress | None:
        if not feature_id:
            return None
        for item in self.features:
            if item.feature_id == feature_id:
                return item
        return None

    def start_feature(self, feature_id: str, *, name: str = "", page: str = "") -> FeatureProgress:
        """Open a feature; leaving an unfinished one remembers it as the return point."""
        target = self.feature(feature_id)
        if target is None:
            target = FeatureProgress(feature_id=feature_id, name=name or feature_id, page=page)
            self.features.append(target)
        returning = self.return_to == feature_id
        previous = self.feature(self.current_feature_id)
        if (
            previous is not None
            and previous is not target
            and previous.status
            in {
                "in_progress",
                "partial",
            }
        ):
            previous.status = "partial"
            if not returning:
                self.return_to = previous.feature_id
        if returning:
            self.return_to = None
        self.current_feature_id = feature_id
        target.status = "in_progress"
        target.actions_finished = False
        return target

    def finish_actions(self, feature_id: str, *, completed: bool) -> None:
        """Record whether the browser walkthrough ran to the end or was stopped part-way."""
        item = self.feature(feature_id)
        if item is None:
            return
        item.actions_finished = completed
        if not completed:
            item.status = "partial"
        self._refresh(item)

    def heard_lines(self, feature_id: str) -> set[str]:
        item = self.feature(feature_id)
        return set(item.heard) if item else set()

    def forget_heard(self, feature_id: str) -> None:
        """The prospect asked to see a finished feature again: narrate it from the start."""
        item = self.feature(feature_id)
        if item is not None:
            item.heard = []

    # ---- what was heard ---------------------------------------------------------------

    def line_sent(
        self, turn_id: str, text: str, *, feature_id: str | None, heard_now: bool
    ) -> None:
        if not turn_id or not text.strip():
            return
        line = SentLine(text=text.strip(), feature_id=feature_id)
        if heard_now:
            self._mark_heard(line)
        else:
            self.unacked[turn_id] = line

    def line_heard(self, turn_id: str) -> None:
        """Browser finished playing this turn's audio (idempotent)."""
        line = self.unacked.pop(turn_id, None)
        if line is not None:
            self._mark_heard(line)

    def interrupted(self) -> None:
        """The prospect cut in: every line not yet acknowledged was not (fully) heard."""
        self.cut_off = []  # only the latest interruption matters
        if not self.unacked:
            return
        lines = list(self.unacked.values())
        self.unacked = {}
        self.cut_off = [_short(line.text) for line in lines][:_MAX_CUT_OFF]
        for line in lines:
            item = self.feature(line.feature_id)
            if item is not None:
                item.status = "partial"

    def settle_unacked(self) -> None:
        """No interruption arrived before the next turn, so whatever was sent was heard."""
        for turn_id in list(self.unacked):
            self.line_heard(turn_id)

    def new_turn(self) -> None:
        """Called once per prospect turn, after any interruption has been recorded."""
        self.settle_unacked()

    def _mark_heard(self, line: SentLine) -> None:
        self.recent_heard = [*self.recent_heard, _short(line.text)][-_MAX_RECENT:]
        item = self.feature(line.feature_id)
        if item is not None:
            norm = normalize_line(line.text)
            if norm and norm not in item.heard:
                item.heard.append(norm)
            self._refresh(item)

    def _refresh(self, item: FeatureProgress) -> None:
        waiting = any(line.feature_id == item.feature_id for line in self.unacked.values())
        if item.status == "in_progress" and item.actions_finished and not waiting:
            item.status = "done"

    # ---- prompt -----------------------------------------------------------------------

    def prompt_block(self) -> str:
        """Compact, spoken-demo view of progress for the system prompt."""
        lines: list[str] = []
        current = self.feature(self.current_feature_id)
        if current is None:
            lines.append("Current step: none yet. Nothing has been shown on screen.")
        else:
            state = {
                "in_progress": "being shown now",
                "partial": "started but cut off; continue it, do not restart it",
                "done": "finished",
                "pending": "not started",
            }[current.status]
            lines.append(f"Current step: {current.name} [{current.feature_id}], {state}.")
        if self.cut_off:
            quoted = " | ".join(f'"{t}"' for t in self.cut_off)
            lines.append(
                f"Cut off before the prospect heard it (re-say in new words if still relevant): {quoted}"
            )
        back = self.feature(self.return_to)
        if back is not None:
            lines.append(
                f"Return point: {back.name} [{back.feature_id}] was left unfinished; "
                "after this, offer to go back to it."
            )
        done = [f.name for f in self.features if f.status == "done"]
        partial = [
            f.name
            for f in self.features
            if f.status == "partial"
            and f.feature_id not in {self.current_feature_id, self.return_to}
        ]
        todo = [f"{f.name} [{f.feature_id}]" for f in self.features if f.status == "pending"]
        if done:
            lines.append(
                f"Already shown (don't explain again unless asked): {', '.join(done[:8])}."
            )
        if partial:
            lines.append(f"Started but unfinished: {', '.join(partial[:4])}.")
        if todo:
            more = f" and {len(todo) - 6} more" if len(todo) > 6 else ""
            lines.append(f"Not shown yet: {', '.join(todo[:6])}{more}.")
        if self.recent_heard:
            quoted = " | ".join(f'"{t}"' for t in self.recent_heard[-4:])
            lines.append(f"You recently said (don't repeat these words): {quoted}")
        return "\n".join(lines)
