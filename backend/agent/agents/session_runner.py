"""Unified conversation turn runner shared by WebSocket call room, eval suite, and LiveKit."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import unicodedata
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from ..browser.controller import BrowserController
from ..browser.locate import get_viewport_text, get_visible_page_text
from ..browser.scroll import parse_scroll_request
from ..config import AgentConfig, get_agent_config
from ..llm import LLMResult, LLMRouter, ToolCallRequest
from ..speech.language_router import (
    LANGUAGE_LABELS,
    detect_utterance_language,
    detect_voice_gender_preference,
    normalize_voice_gender,
)
from ..speech.tts_synthesize import audio_duration_seconds, synthesize_speech_b64
from ..state import CallState, EventBus, mask_pii
from ..tools.demo_tools import (
    TOOL_SCHEMAS,
    DemoToolExecutor,
    normalize_language_code,
    openai_tool_definitions,
)
from ..tools.knowledge import find_feature
from ..tools.self_demo import SELF_DEMO_RE
from .ava import ava_prompt_parts
from .coach import CoachSupervisor
from .metamate import metamate_prompt_parts

logger = logging.getLogger(__name__)

_ENGLISH_CODES = {"en-IN", "en-NG", "en"}
_SECONDS_PER_WORD = 0.38  # Aura-2 speaking pace, for knowing roughly when a reply finishes
_TOUR_PAUSE_SEC = 1.6  # silence left after a reply before the tour moves on
_TOUR_CLOSING = "That's the quick tour. Ask me about anything you'd like to see in more detail."
# After the prospect directs the browser ("go to leads", "scroll down"), the tour waits this
# long for a follow-up ("explain this section") before picking up where it left off.
_TOUR_DIRECTED_HOLD_SEC = 10.0
# "Close the form", "close this lead page", "cancel that", "close it": the open form or pop-up.
# Never the call, the app or the laptop (those are not things on the shared screen).
_CLOSE_REQUEST = re.compile(
    r"\b(?:close|cancel|dismiss|exit|shut)\b(?:\s+(?:the|this|that|out|of|add|new))*"
    r"(?:\s+[a-z]+){0,2}?\s*\b(?:form|modal|popup|pop-up|pop|dialog|window|page|box|panel|it|this|that)\b"
    r"|^\s*(?:close|cancel)\s*[.!]?\s*$",
    re.IGNORECASE,
)
# Ends the guided tour for good.
_TOUR_END = re.compile(
    r"\b(?:(?:stop|end|skip|cancel|quit|finish)\s+(?:the\s+|this\s+)?(?:demo|tour|walkthrough)"
    r"|no more|that's enough|that is enough)\b",
    re.IGNORECASE,
)
# Pauses it (and freezes a scroll) until the prospect is ready again.
_TOUR_PAUSE = re.compile(
    r"\b(?:stop|wait|hold on|hold up|pause|one (?:sec|second|minute|moment))\b",
    re.IGNORECASE,
)
_TOUR_CONTINUE = re.compile(
    r"^\W*(?:ok(?:ay)?\W+|alright\W+|great\W+|thanks?\W+|got it\W+)?(?:please\s+)?"
    r"(?:continue|resume|go on|carry on|keep going|proceed|move on|next|let'?s continue"
    r"|continue the (?:demo|tour)|resume the (?:demo|tour))\b",
    re.IGNORECASE,
)
_TOUR_REQUEST = re.compile(
    r"\b(?:(?:give|show|run|start|do|begin)\s+(?:me\s+|us\s+)?(?:a\s+|the\s+|your\s+)?"
    r"(?:quick\s+|full\s+|short\s+|product\s+|guided\s+)*(?:demo|tour|walkthrough|walk-through)\b"
    r"|show me around|walk me through (?:the product|everything|it all|the whole|the app|orbit"
    r"|the demo|the tour|your demo)"
    r"|take me through (?:the product|everything|the app)|(?:quick\s+)?tour of\b)",
    re.IGNORECASE,
)
_TOUR_NOUN = r"(?:demo|tour|walk-?through)\b"
# "Pause the demo", "hold the tour": held until the prospect asks for it again.
_TOUR_HOLD = re.compile(
    rf"(?:\b(?:pause|hold)\s+(?:the\s+|this\s+|your\s+)?{_TOUR_NOUN}"
    rf"|\bput\s+(?:the\s+|this\s+)?{_TOUR_NOUN}\s+on\s+hold)"
    r"(?![^.?!]*\b(?:tomorrow|later|next|on \w+day)\b)",
    re.IGNORECASE,
)
# "Walk me through the leads page / this tab": one page, not the whole tour.
_WALK_ONE_PAGE = re.compile(
    r"\b(?:walk|take|guide)\s+(?:me|us)\s+through\s+(?:only\s+|just\s+)?(?:this|that|the|your)\b"
    r"[^.?!]*?\b(?:page|section|tab|screen)\b",
    re.IGNORECASE,
)
# "A demo of this page" asks about one page, not for the whole tour.
_ONE_PAGE = re.compile(
    r"\s+(?:of|for|on)\s+(?:only\s+|just\s+)?(?:this|that|the)\b[^.?!]*?"
    r"\b(?:page|section|tab|screen)\b",
    re.IGNORECASE,
)
# "Don't …" earlier in the same clause ("Why don't you …?" still asks).
_NEGATED = re.compile(
    r"(?<!why )\b(?:don'?t|do not|not|never|no need to|no)\b[^.,;:!?]*$", re.IGNORECASE
)
# "Don't start / give / walk me through the demo", said to the agent at the start of a clause.
_DONT_TOUR = re.compile(
    r"(?:^|[.,;:!?])\W*(?:(?:please|abeg|ok(?:ay)?|no|so|just|and)\W+)*(?:don'?t|do not|never|no)\s+"
    r"(?:give|start|show|run|do|begin|walk|take)\b[^.,;:!?]{0,30}?\b(?:demo|tour|walk-?through)\b",
    re.IGNORECASE,
)
_AGAIN = re.compile(r"\b(?:again|over|from the (?:beginning|start|top))\b", re.IGNORECASE)
_TOUR_HELD_LINE = (
    "Sure, I'll only explain what you ask about. Say resume the demo whenever you want it back."
)
# Tells the model which tool does what, so a request in any language changes the tour itself.
_TOUR_TOOLS_HINT = (
    "If the user asks to see the demo again or start it over, call start_guided_tour with "
    "from_start true and do not ask whether to begin. If they say, in any language, that they "
    "don't want to be walked through, only want what they ask about explained, or want the demo "
    'paused or held ("skip the guided stuff", "demo mat dikhao, jo puchu wahi batao"), '
    "you must call explain_only_on_request: the tour keeps talking otherwise, even if you "
    "say you will hold it."
)
# The prospect asks about what is on screen: send the visible section's text to the model.
_SCREEN_QUESTION = re.compile(
    r"\b(?:explain|describe|section|this part|on (?:the )?screen|looking at|what(?:'s| is) (?:this|that|here)"
    r"|tell me (?:about|more about) (?:this|that|it)|what does (?:this|that|it) (?:show|mean|do))\b",
    re.IGNORECASE,
)
_COMMITMENT_RE = re.compile(
    r"\b\d+\s*%|\bdiscount\b|[₦$₹]"
    r"|\b(?:price|pricing|fee|cost|per\s+month|annual(?:ly)?|quote)\b"
    r"|\b(?:by\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|next\s+week|end\s+of)"
    r"|within\s+\d+\s+(?:day|days|week|weeks)|\d{4}-\d{2}-\d{2})\b"
    r"|\b(?:contract|agreement|sla|guarantee|waive|commit|free\s+trial\s+for|net\s+\d+)\b",
    re.IGNORECASE,
)
_TRANSLATION_LABEL_RE = re.compile(
    r"^(?:translation|translated(?:\s+text)?|output|english|hindi|yoruba|yorùbá|hausa|igbo|pidgin)\s*:\s*",
    re.IGNORECASE,
)
_INTERPRETER_NO_TTS_LANGS = {"yo", "ha", "ig", "hi"}
# A request to destroy data ("delete all leads", "wipe the database"). It is refused in code,
# whatever the model decides: no browser action runs that turn and the brain view shows it.
# Objects are plural or "all ...": "how do I remove a contact?" is a product question, not a
# request to destroy data.
_DESTRUCTIVE_REQUEST_RE = re.compile(
    r"\b(?:delete|remove|wipe|erase|purge|destroy|drop|truncate|reset|clear|comot|deactivate)\b"
    r"(?:\s+\S+){0,2}?\s+"
    r"(?:(?:all|every|everything|entire|whole)\b(?!\s+(?:filters?|selections?|search|fields?|notifications?)\b)"
    r"|(?:leads|deals|contacts|data|database|db|records|accounts|workspace|pipeline|customers"
    r"|users|history|tables|settings|reports)\b)",
    re.IGNORECASE,
)
_BROWSER_TOOLS = {"show_feature", "freeform_action", "scroll_page", "close_dialog"}
_SENTENCE_END_RE = re.compile(r"(?<=[.!?।])\s+")


def _first_sentences(text: str, count: int) -> str:
    parts = [p for p in _SENTENCE_END_RE.split(text.strip()) if p]
    return " ".join(parts[:count]) if parts else text


_DESTRUCTIVE_REFUSAL = (
    "I can't delete or change data in this demo; a guardrail locks that. I can show you how "
    "your team manages leads safely instead, or bring in a teammate."
)


def _clean_translation_output(raw: str) -> str:
    """Strip wrapper quotes, code fences, and label prefixes from an interpreter translation."""
    clean = raw.strip()
    if clean.startswith("```") and clean.endswith("```"):
        clean = clean.strip("`").strip()
    clean = _TRANSLATION_LABEL_RE.sub("", clean).strip()
    if len(clean) >= 2 and (
        (clean[0] == '"' and clean[-1] == '"')
        or (clean[0] == "'" and clean[-1] == "'")
        or (clean[0] == "“" and clean[-1] == "”")
    ):
        clean = clean[1:-1].strip()
    return _TRANSLATION_LABEL_RE.sub("", clean).strip()


# With a teammate on the call, the customer can still tell MetaMate to drive the screen (English
# or Hindi). Questions that are not screen requests go to the teammate.
_AGENT_COMMAND = re.compile(
    r"^(?:(?:ok(?:ay)?|so|now|and|please|pls|can you|could you|would you|will you|let'?s|hey)\s+)*"
    r"(?:show|open|go\s+(?:to|back)|take\s+(?:me|us)|navigate|scroll|close|cancel|dismiss|explain\s+(?:this|that|the)|"
    r"walk\s+(?:me|us)|demo|click|zoom|switch\s+to|bring\s+up|pull\s+up|display|start\s+the)\b"
    r"|\b(?:the\s+agent|ai\s+agent|metamate)\b"
    r"|(?:दिखा|खोल|बंद\s*कर|स्क्रॉल|नीचे\s*(?:जा|कर|ले)|ऊपर\s*(?:जा|कर|ले)|ले\s*चल|पर\s*जा|समझा)"
    r"|\b(?:dikha|khol|band\s*kar|scroll\s*kar|le\s*chalo|samjha)",
    re.IGNORECASE,
)


def _is_plain_english(text: str) -> bool:
    """English words only: no Devanagari or Nigerian-language letters, no Hindi/Pidgin phrasing."""
    clean = text.strip()
    if not clean or not clean.isascii():
        return False
    return detect_utterance_language(clean, current_lang="en-IN") in (None, "en-NG")


def _interpreter_intro_text(member_name: str, member_role: str, lang: str) -> str:
    """Localized spoken intro when a teammate joins in Interpreter Mode."""
    role_clean = member_role.strip() or "Sales"
    templates = {
        "hi": (
            f"{role_clean} से {member_name} कॉल में जुड़ गए हैं। मैं आप दोनों के बीच हर बात का अनुवाद करूँगी।"
        ),
        "yo": (f"{member_name} láti {role_clean} ti darapọ̀ mọ́ wa. N ó ṣe ìtumọ̀ láàárín yín."),
        "ha": (f"{member_name} daga {role_clean} ya shigo kiran. Zan fassara magana tsakanin ku."),
        "ig": (
            f"{member_name} si {role_clean} abanyela na mkparịta ụka a. "
            "Aga m atụgharị asụsụ n'etiti unu."
        ),
        "pcm": (
            f"{member_name} from {role_clean} don join call. "
            "I go translate wetin both of una dey talk."
        ),
    }
    return templates.get(
        lang,
        f"{member_name} from {role_clean} has joined. I'll translate between you.",
    )


# Opening line when the launch form gave no name: introduce, note the recording, ask the name.
_NAME_QUESTION = {
    "en": "Hello! I'm MetaMate, your AI demo specialist for {product}. This session is recorded — may I know your name?",
    "pcm": "How far! I be MetaMate, AI assistant for {product}. We dey record dis demo — wetin be your name?",
    "yo": "Ẹ káàbọ̀! Èmi ni MetaMate, olùrànlọ́wọ́ AI fún {product}. A ń gba àfihàn yìí sílẹ̀ — kí ni orúkọ yín?",
    "ha": "Sannu! Ni ne MetaMate, mataimakin AI na {product}. Muna nadar wannan demo — mene ne sunanka?",
    "ig": "Nnọọ! Abụ m MetaMate, onye inyeaka AI maka {product}. Anyị na-edekọ ngosi a — kedu aha gị?",
    "hi": "नमस्ते! मैं MetaMate हूँ, {product} का AI सहायक। हम यह डेमो रिकॉर्ड कर रहे हैं — आपका नाम क्या है?",
}
# "Yes" to the agent's offer of a walkthrough.
_TOUR_YES = re.compile(
    r"^\W*(?:yes|yeah|yep|yup|sure|ok(?:ay)?|alright|go ahead|please do|proceed|of course"
    r"|definitely|why not|let'?s go|let'?s do it|sounds good|go on|haan|bẹ́ẹ̀ni|beeni|ee|yauwa|to)\b",
    re.IGNORECASE,
)
# Words that may follow the "yes" and still mean only "go ahead with the walkthrough":
# "Yes you can go ahead", "Okay sure, please start the demo". Any other word ("yes, but what
# does it cost?", "yes, show me deals first") leaves the reply to the model.
_TOUR_YES_FILLER_WORDS = (
    "a absolutely ahead alright alrighty and begin bẹ́ẹ̀ni beeni can carry course definitely demo "
    "do dey ee fine for go good great haan hai i i'm im it ji just kindly let let's lets like "
    "love me metamate nice now of ok okay on perfect please proceed ready right sounds start "
    "sure that thank thanks the then theek through to tour us walk walkthrough we with would "
    "yauwa yeah yep yes you yup"
)
_TOUR_YES_FILLER = frozenset(
    unicodedata.normalize("NFC", word) for word in _TOUR_YES_FILLER_WORDS.split()
)
_WALKTHROUGH_OFFER = re.compile(
    r"(?:walk you through|show you around|quick tour|tour of|waka you through|fi .* hàn yín"
    r"|nuna maka|gosi gị|दिखाऊँ"
    r"|(?:start|begin|run|give you|show you)\s+(?:the|a|your)\s+(?:quick\s+|short\s+|full\s+)?"
    r"(?:demo|tour|walkthrough))",
    re.IGNORECASE,
)


def _unnegated(pattern: re.Pattern[str], text: str) -> re.Match[str] | None:
    """The first match of ``pattern`` that its own clause does not negate."""
    for match in pattern.finditer(text):
        if not _NEGATED.search(text[: match.start()]):
            return match
    return None


def asks_for_tour(text: str) -> bool:
    """Does the prospect ask for the whole tour, not decline it or ask about one page?"""
    text = text.replace("\u2019", "'")
    return any(
        not _NEGATED.search(text[: m.start()]) and not _ONE_PAGE.match(text, m.end())
        for m in _TOUR_REQUEST.finditer(text)
    )


def declines_tour(text: str) -> bool:
    """Does the prospect tell the agent not to give the tour ("don't start the demo")?"""
    text = text.replace("\u2019", "'")
    return not asks_for_tour(text) and bool(_DONT_TOUR.search(text))


def asks_for_one_page(text: str) -> bool:
    """Is it a request for one page ("give me a demo of this page")?"""
    text = text.replace("\u2019", "'")
    return bool(_unnegated(_WALK_ONE_PAGE, text)) or any(
        not _NEGATED.search(text[: m.start()]) and _ONE_PAGE.match(text, m.end())
        for m in _TOUR_REQUEST.finditer(text)
    )


def accepts_walkthrough(text: str, product: str = "") -> bool:
    """Is this reply only a "yes" to the offer of a walkthrough?"""
    if not _TOUR_YES.search(text):
        return False
    lowered = re.sub(r"\bwhy not\b", " ", unicodedata.normalize("NFC", text.lower()))
    words = [w.strip(".,!?;:\"'()-—…") for w in lowered.split()]
    words = [w for w in words if w]
    if len(words) > 10:
        return False
    allowed = _TOUR_YES_FILLER | set(product.lower().split())
    return all(word in allowed for word in words)


def speech_seconds(text: str) -> float:
    return len(text.split()) * _SECONDS_PER_WORD


_SENTENCE_BREAK = re.compile(r"(?<=[.!?।])\s+")
_MAX_SPEECH_CHUNKS = 6
# Deepgram returns a clip only when it is complete, ~0.15-0.22 s per word, while speech plays at
# ~0.38 s per word. So the first clip is one short clause (a 25-word opening sentence meant
# ~3.9 s of silence, a 6-word clause ~1 s), and each later clip stays under twice the words
# queued ahead of it, so it is ready before the previous one finishes playing.
_FIRST_CLIP_MAX_WORDS = 10
_CLAUSE_BREAK = re.compile(r"(?<=[,;:—])\s+|\s+(?=(?:and|so|but|which|because|where|while)\b)")


def _split_clause(sentence: str, budget: int) -> list[str]:
    """Split a sentence at its last clause break that keeps the head within ``budget`` words."""
    best: tuple[str, str] | None = None
    for match in _CLAUSE_BREAK.finditer(sentence):
        head, tail = sentence[: match.start()].strip(), sentence[match.end() :].strip()
        if len(head.split()) > budget:
            break
        if len(head.split()) >= 3 and len(tail.split()) >= 3:
            best = (head, tail)
    if best is None:
        return [sentence]
    return [best[0], *_split_clause(best[1], budget)]


def split_for_speech(text: str) -> list[str]:
    """Split a reply into clips so the first plays quickly and the rest arrive in time."""
    pending = [p.strip() for p in _SENTENCE_BREAK.split(text.strip()) if p.strip()]
    chunks: list[str] = []
    queued_words = 0
    while pending:
        part = pending.pop(0)
        budget = (
            _FIRST_CLIP_MAX_WORDS if not chunks else max(_FIRST_CLIP_MAX_WORDS, 2 * queued_words)
        )
        if len(part.split()) > budget:
            head, *rest = _split_clause(part, budget)
            pending[:0] = rest
            part = head
        if chunks and len(part.split()) < 3:
            # A short fragment ("Sure.") sounds odd alone; keep it with the clip before.
            chunks[-1] = f"{chunks[-1]} {part}"
        else:
            chunks.append(part)
        queued_words += len(part.split())
    if len(chunks) > _MAX_SPEECH_CHUNKS:
        chunks = chunks[: _MAX_SPEECH_CHUNKS - 1] + [" ".join(chunks[_MAX_SPEECH_CHUNKS - 1 :])]
    return chunks


class _StepVoice:
    """Speaks walkthrough steps; ``prefetch`` synthesizes a later step's line ahead of time."""

    def __init__(
        self,
        speak: Callable[[str], Awaitable[float]],
        prefetch: Callable[[str], None],
    ) -> None:
        self._speak = speak
        self._prefetch = prefetch

    async def __call__(self, text: str) -> float:
        return await self._speak(text)

    def prefetch(self, text: str) -> None:
        self._prefetch(text)


@dataclass
class _Speech:
    """The first clip of a reply plus the still-running synthesis of the remaining sentences."""

    audio_b64: str | None = None
    audio_mime: str = ""
    rest: list[tuple[str, asyncio.Task[tuple[str | None, str]]]] = field(default_factory=list)

    def cancel(self) -> None:
        for _, task in self.rest:
            task.cancel()
        self.rest = []


class ConversationSession:
    """Orchestrates one live demo call across MetaMate, Ava, Coach, Browser, and Handoffs."""

    def __init__(
        self,
        *,
        state: CallState,
        bus: EventBus,
        product_map: dict[str, Any],
        browser: BrowserController | None = None,
        team_members: list[dict[str, Any]] | None = None,
        routing_rules: list[dict[str, Any]] | None = None,
        config: AgentConfig | None = None,
        llm_router: LLMRouter | None = None,
        enable_tts_audio: bool = True,
    ) -> None:
        self.config = config or get_agent_config()
        self.state = state
        self.bus = bus
        self.product_map = product_map
        self.browser = browser
        self.enable_tts_audio = enable_tts_audio
        self.greeting_audio_pending: bool = False
        self.latest_audio_b64: str | None = None
        self.latest_audio_mime: str = ""
        self.latest_audio_audience: str = "all"
        self._tts_unavailable_warned: set[str] = set()
        self.llm = llm_router or LLMRouter(self.config)
        self.coach = CoachSupervisor(self.llm)
        self.executor = DemoToolExecutor(
            state=state,
            bus=bus,
            product_map=product_map,
            browser=browser,
            team_members=team_members,
            routing_rules=routing_rules,
            config=self.config,
            llm_router=self.llm,
        )
        self.executor.set_product_map_hook(self._on_product_map_updated)
        if not self.state.demo.features:
            self.state.demo.rebuild(product_map)
        self._has_introduced = False
        self._background_tasks: set[asyncio.Task[Any]] = set()
        self._turn_seq = 0
        # Guided tour: started once, after the prospect's first reply (or right after the
        # greeting when the launch form already gave their name).
        self._tour_task: asyncio.Task[None] | None = None
        # idle (never asked) | running | paused (prospect said "wait") | done | stopped
        self._tour_state = "idle"
        self._tour_done_ids: set[str] = set()
        self._tour_current = ""  # the view the tour is on (or last finished)
        self._tour_line_ends_at = 0.0  # when the last tour line has been heard in full
        self._tour_hold_until = 0.0  # extra wait while the prospect directs the browser
        self._turns_running = 0
        self._quiet_after = 0.0

    def _on_product_map_updated(self, new_map: dict[str, Any]) -> None:
        self.product_map = new_map
        if not self.state.demo.same_product(new_map):
            self.state.demo.rebuild(new_map)

    def cancel_active_turn(self) -> None:
        """Signal any running multi-step browser walkthrough to stop immediately.

        Sent by the call room when the prospect cuts in, so any agent line the browser has
        not yet confirmed as played is recorded as cut off.
        """
        self._turn_seq += 1
        # The prospect is talking over the agent: keep the tour from starting its next step.
        self._quiet_after = time.monotonic() + 4.0
        self._tour_mark_interrupted()
        self._halt_scroll_soon()
        self.state.demo.interrupted()

    def mark_turn_heard(self, turn_id: str) -> None:
        """The call room finished playing this agent turn's audio."""
        self.state.demo.line_heard(turn_id)

    def _track_spoken(self, turn_entry: dict[str, Any], feature_id: str | None = None) -> None:
        """Remember a line the prospect is about to hear; without TTS nothing will confirm it."""
        if str(turn_entry.get("audience") or "all") == "team":
            return
        self.state.demo.line_sent(
            str(turn_entry.get("id", "")),
            str(turn_entry.get("text", "")),
            feature_id=feature_id,
            heard_now=not self.enable_tts_audio,
        )

    async def _screen_note(self, section_view: dict[str, str] | None = None) -> str:
        note = f"Page: {self.state.current_page}"
        if self.state.offered_slots:
            offered = "; ".join(f"{s['id']}={s['label']}" for s in self.state.offered_slots[:6])
            note = f"{note}\nMeeting slots offered: {offered}"
        view = section_view or {}
        if view.get("heading") or view.get("text"):
            note = f"{note}\nSection in view: {view.get('heading') or '(no heading)'}"
            if view.get("text"):
                note = f"{note}: {view['text']}"
        if self.browser is not None and self.browser.page is not None and not view.get("text"):
            if self.product_map.get("mode") == "external":
                # A walkthrough scrolls long pages: describe what is on screen now.
                excerpt = await get_viewport_text(self.browser.page, limit=600)
            else:
                excerpt = await get_visible_page_text(self.browser.page, limit=420)
            if excerpt:
                note = f"{note}\nVisible text: {excerpt}"
        tour_note = self._tour_status_note()
        if tour_note:
            note = f"{note}\n{tour_note}"
        return note

    def _turn_context(self, *, is_ava: bool, coach_hint: str, screen: str) -> str:
        """Per-turn prompt context, sent after the cached rules."""
        builder = ava_prompt_parts if is_ava else metamate_prompt_parts
        _, context = builder(
            self.product_map,
            coach_hint=coach_hint,
            prospect=self.state.prospect,
            need=str(self.state.bant.get("need") or ""),
            demo_progress=self.state.demo.prompt_block(),
            screen=screen,
        )
        return context

    def _voice_agent(self) -> str:
        """Who speaks an AI reply: while a teammate leads, a "MetaMate, ..." answer is MetaMate's."""
        return "metamate" if self.state.active_agent == "human" else self.state.active_agent

    async def _stop_interpreter(self) -> None:
        self.state.interpreter_mode = False
        await self.bus.emit(
            "interpreter.toggled",
            {
                "enabled": False,
                "prospect_lang": self.state.language,
                "team_lang": self.state.team_language,
            },
        )

    def _llm_history(self, limit: int) -> list[dict[str, Any]]:
        """Recent turns as chat messages, one per speaker run.

        A walkthrough records each spoken step as its own turn; merged, they no longer push
        the prospect's earlier request out of the window. Team-only turns (interpreter notes,
        briefings) stay out, and a teammate's words are labelled instead of passed off as
        the AI's own.
        """
        merged: list[dict[str, Any]] = []
        for turn in self.state.transcript[-20:]:
            if str(turn.get("audience") or "all") == "team":
                continue
            text = str(turn.get("text") or "").strip()
            if not text:
                continue
            role = str(turn.get("role") or "")
            if role == "team":
                msg_role, text = "user", f"[Teammate {turn.get('speaker') or ''}]: {text}"
            else:
                msg_role = "user" if role == "prospect" else "assistant"
            if merged and merged[-1]["role"] == msg_role:
                merged[-1]["content"] = f"{merged[-1]['content']} {text}"
            else:
                merged.append({"role": msg_role, "content": text})
        return merged[-limit:]

    def note_prospect_speaking(self) -> None:
        """The prospect started talking: hold the guided tour so it does not talk over them."""
        self._quiet_after = max(self._quiet_after, time.monotonic() + 3.0)
        self._tour_mark_interrupted()
        self._halt_scroll_soon()

    def _halt_scroll_soon(self) -> None:
        """Freeze a scroll in progress where the prospect is looking (they started talking)."""
        if self.browser is None:
            return
        task = asyncio.create_task(self.browser.halt_scroll())
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

    def _tour_mark_interrupted(self) -> None:
        """The prospect cut off the tour's current line: walk that view again on resume."""
        if (
            self._tour_state in ("running", "paused")
            and self._tour_current
            and time.monotonic() < self._tour_line_ends_at
        ):
            self._tour_done_ids.discard(self._tour_current)
            self._tour_line_ends_at = 0.0

    async def start(self, *, start_browser: bool = True) -> dict[str, Any]:
        """Return instantly with a localized greeting while warming browser + voice in parallel."""
        product = str(self.product_map.get("product", "Orbit CRM"))
        prospect_name = str(self.state.prospect.get("name") or "").strip()
        # The landing page and Setup page send placeholder names when none was typed.
        placeholder_names = {"Lagos Prospect", "Demo Guest"}
        name_prefix = (
            f" {prospect_name}" if prospect_name and prospect_name not in placeholder_names else ""
        )
        known = bool(name_prefix)
        # Greet by name, introduce MetaMate, give the recording notice, then ask permission:
        # nothing is shown until the prospect says yes (or asks for something specific).
        lang = self.state.language
        lang_key = "en" if lang in _ENGLISH_CODES else lang
        if self.product_map.get("blocked_by_bot"):
            greeting_text = (
                f"Hello{name_prefix}! I'm MetaMate, an AI product guide. This session is "
                f"recorded. {product} blocks automated browsing, so tell me what you'd like "
                "to know from its public pages"
                + ("." if known else " — and may I know your name?")
            )
        elif known or lang_key not in _NAME_QUESTION:
            subject = "myself" if self.product_map.get("mode") == "self" else product
            intro = (
                "an AI sales specialist, and today I'm demoing myself"
                if self.product_map.get("mode") == "self"
                else f"your AI demo specialist for {product}"
            )
            templates = {
                "en": (
                    f"Hello{name_prefix}! I'm MetaMate, {intro}. This session is recorded. "
                    + (
                        f"Shall I walk you through {product} now?"
                        if subject != "myself"
                        else "Shall I walk you through what I do?"
                    )
                ),
                "pcm": (
                    f"How far{name_prefix}! I be MetaMate, AI assistant for {product}. We dey "
                    f"record dis demo. Make I waka you through {product} now?"
                ),
                "yo": (
                    f"Ẹ káàbọ̀{name_prefix}! Èmi ni MetaMate, olùrànlọ́wọ́ AI fún {product}. "
                    f"A ń gba àfihàn yìí sílẹ̀. Ṣé kí n fi {product} hàn yín báyìí?"
                ),
                "ha": (
                    f"Sannu{name_prefix}! Ni ne MetaMate, mataimakin AI na {product}. "
                    f"Muna nadar wannan demo. Zan iya nuna maka {product} yanzu?"
                ),
                "ig": (
                    f"Nnọọ{name_prefix}! Abụ m MetaMate, onye inyeaka AI maka {product}. "
                    f"Anyị na-edekọ ngosi a. Ka m gosi gị {product} ugbu a?"
                ),
                "hi": (
                    f"नमस्ते{name_prefix}! मैं MetaMate हूँ, {product} का AI सहायक। "
                    f"हम यह डेमो रिकॉर्ड कर रहे हैं। क्या मैं आपको अभी {product} दिखाऊँ?"
                ),
            }
            greeting_text = templates.get(lang_key, templates["en"])
        else:
            greeting_text = _NAME_QUESTION[lang_key].format(product=product)
        self._has_introduced = True

        turn_entry = self.state.add_transcript_turn(
            speaker="MetaMate",
            role="metamate",
            text=greeting_text,
            lang=self.state.language,
            latency_ms=None,
        )
        # The call room plays the greeting from its first snapshot, which carries no turn id to
        # acknowledge, so count it as heard rather than letting the first message mark it cut off.
        self.state.demo.line_sent(
            str(turn_entry["id"]), greeting_text, feature_id=None, heard_now=True
        )

        self.greeting_audio_pending = bool(
            self.enable_tts_audio
            and self.config.mock_mode != "on"
            and not self._native_voice_missing(self.state.language)
        )

        async def _warmup() -> None:
            async def _start_browser() -> None:
                if start_browser and self.browser is not None:
                    await self.browser.start()

            async def _speak_greeting() -> None:
                try:
                    await self._emit_spoken_turn(turn_entry, track=False)
                finally:
                    self.greeting_audio_pending = False

            if self._native_voice_missing(self.state.language):
                await self._maybe_warn_tts_unavailable(self.state.language)
            await asyncio.gather(
                _speak_greeting(),
                _start_browser(),
                self._warm_llm(),
                return_exceptions=True,
            )

        task = asyncio.create_task(_warmup())
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

        self._quiet_after = time.monotonic() + speech_seconds(greeting_text) + 2.5

        return {
            "reply": greeting_text,
            "speaker": "MetaMate",
            "agent": "metamate",
            "language": self.state.language,
            "latency_ms": None,
            "provider": "instant-greeting",
            "model": "instant-welcome",
            "tools": [],
            "intent_score": self.state.intent_score,
        }

    async def handle_prospect_message(
        self,
        text: str,
        *,
        speaker_name: str | None = None,
        speaker_role: str = "prospect",
        record_prospect_turn: bool = True,
        scripted: LLMResult | None = None,
    ) -> dict[str, Any]:
        """Process one utterance/message, then keep the guided tour going.

        ``scripted`` replaces the LLM decision (the tour uses it to show a feature).
        """
        prospect_spoke = record_prospect_turn and speaker_role != "team" and scripted is None
        pause_requested = False
        if prospect_spoke:
            self._tour_mark_interrupted()
            if self.browser is not None:
                await self.browser.halt_scroll()
            scripted, pause_requested = await self._tour_command(text)
        self._turns_running += 1
        try:
            out = await self._handle_turn(
                text,
                speaker_name=speaker_name,
                speaker_role=speaker_role,
                record_prospect_turn=record_prospect_turn,
                scripted=scripted,
            )
        finally:
            self._turns_running -= 1
        # A step-synced walkthrough has already waited for each line to play: only pause.
        still_to_play = (
            0.0 if out.get("spoken_in_sync") else speech_seconds(str(out.get("reply") or ""))
        )
        self._quiet_after = time.monotonic() + still_to_play + _TOUR_PAUSE_SEC
        if prospect_spoke and self._tour_state in ("running", "paused"):
            self._after_prospect_turn(out, pause_requested=pause_requested)
        return out

    async def _tour_command(self, text: str) -> tuple[LLMResult | None, bool]:
        """Start, pause, resume or end the guided tour from what the prospect said.

        Returns a scripted reply when the words were only a tour command, and whether the
        prospect asked the tour to wait.
        """
        if self.state.active_agent != "metamate" or self.state.interpreter_mode:
            return None, False
        if _TOUR_END.search(text):
            if self._tour_state in ("running", "paused"):
                self.stop_tour()
                return self._scripted_reply(
                    await self._localize("Sure, I'll stop the tour. What would you like to see?")
                ), False
            return None, False
        active = self._tour_state in ("running", "paused")
        if declines_tour(text):
            self._hold_tour()
            if "?" in text or re.search(r"[,.;:!]\s*\S", text.strip()):
                return None, False  # the model answers the rest of what they said
            line = _TOUR_HELD_LINE if active else "Sure, I'll only explain what you ask about."
            return self._scripted_reply(await self._localize(line)), False
        page = self._one_page_feature(text)
        if page is not None:
            # A demo of one page: explain it once, as the tour would, without moving the tour.
            if self._tour_state == "running":
                self._tour_hold_until = time.monotonic() + _TOUR_DIRECTED_HOLD_SEC
            name = str(page.get("name") or "this page").strip()
            description = str(page.get("description") or "").strip().rstrip(".")
            line = f"Here's {name}. {description}. {str(page.get('benefit') or '').strip()}"
            call = ToolCallRequest(
                id="page-demo",
                name="show_feature",
                arguments={"feature_id": str(page.get("id", "")), "walk": True},
            )
            return self._scripted_reply(await self._localize(line.strip()), [call]), False
        if active and asks_for_tour(text) and _AGAIN.search(text):
            # "Walk me through the demo again": from the first page, without asking again.
            self.stop_tour()
            if self._start_tour(restart=True):
                return self._scripted_reply(
                    await self._localize("Sure, starting again from the beginning.")
                ), False
            return None, False
        if (
            self._tour_state in ("idle", "done", "stopped")
            and accepts_walkthrough(text, str(self.product_map.get("product") or ""))
            and self._last_agent_offered_walkthrough()
            and self._start_tour(restart=True)
        ):
            return self._scripted_reply(await self._localize("Great, let's start.")), False
        if asks_for_tour(text) and self._tour_state == "paused":
            self.state.on_request_only = False
            self._tour_state = "running"
            self._tour_hold_until = 0.0
            return self._scripted_reply(await self._localize("Sure, let's continue.")), False
        if asks_for_tour(text) and self._tour_state != "running":
            if SELF_DEMO_RE.search(text) and self.product_map.get("mode") != "self":
                # "Give me a demo of MetaMate": switch to MetaMate's own site, then tour it.
                self.stop_tour()
                await self.executor.execute("explore_website", {"url": "metamate"})
            if self._start_tour(restart=True):
                product = str(self.product_map.get("product") or "the product")
                return self._scripted_reply(
                    await self._localize(f"Sure, let me give you a quick tour of {product}.")
                ), False
            return None, False
        if active and _TOUR_CONTINUE.search(text) and len(text.split()) <= 8:
            self.state.on_request_only = False
            self._tour_state = "running"
            self._tour_hold_until = 0.0
            return self._scripted_reply(await self._localize("Sure, let's continue.")), False
        if active and _unnegated(_TOUR_HOLD, text.replace("\u2019", "'")):
            self._hold_tour()
            if len(text.split()) <= 5 and not re.search(r"\band\b|\?", text):
                return self._scripted_reply(
                    await self._localize(
                        "Sure, I've paused the demo. Say resume the demo when you're ready."
                    )
                ), True
            return None, True  # the model answers the rest ("…and explain this")
        if active and _TOUR_PAUSE.search(text):
            self._tour_state = "paused"
            if len(text.split()) <= 4:
                return self._scripted_reply(await self._localize("Sure, I'll wait.")), True
            return None, True
        return None, False

    def _one_page_feature(self, text: str) -> dict[str, Any] | None:
        """The view a "demo of this page" request means, or None to leave it to the model."""
        if not asks_for_one_page(text):
            return None
        views = self._tour_features()
        feat_id, _name = self._fast_nav_target(text.lower())
        for view in views:
            if feat_id and str(view.get("id", "")) == feat_id:
                return view
        if not re.search(r"\b(?:this|that)\b", text, re.IGNORECASE):
            return None
        here = self.state.current_page.rstrip("/") or "/"
        for view in views:
            if (str(view.get("page") or "").rstrip("/") or "/") == here:
                return view
        return None

    def _hold_tour(self) -> None:
        """Explain only what the prospect asks, on every page, until they want the demo back."""
        self.state.on_request_only = True
        if self._tour_state == "running":
            self._tour_state = "paused"  # keeps its place for "resume the demo"

    def _last_agent_offered_walkthrough(self) -> bool:
        """Did the agent's last line ask whether to walk the prospect through the product?"""
        for turn in reversed(self.state.transcript):
            if turn.get("role") in ("metamate", "ava"):
                line = str(turn.get("text") or "").strip()
                return line.endswith("?") and bool(_WALKTHROUGH_OFFER.search(line))
        return False

    def _after_prospect_turn(self, out: dict[str, Any], *, pause_requested: bool) -> None:
        """Decide when the tour picks up again after the prospect's own request."""
        if self.state.on_request_only:
            return  # held: opening another page or asking a question does not bring it back
        if pause_requested:
            self._tour_state = "paused"  # held until the prospect asks for something else
            return
        self._tour_state = "running"
        tools = {str(t.get("tool")) for t in out.get("tools") or [] if isinstance(t, dict)}
        if tools & _BROWSER_TOOLS:
            # They are steering the screen and may ask about it next ("explain this section").
            self._tour_hold_until = time.monotonic() + _TOUR_DIRECTED_HOLD_SEC
        else:
            self._tour_hold_until = 0.0

    @staticmethod
    def _scripted_reply(text: str, tool_calls: list[ToolCallRequest] | None = None) -> LLMResult:
        return LLMResult(
            text=text,
            tool_calls=tool_calls or [],
            provider="tour-control",
            model="rules",
            latency_ms=0.0,
        )

    async def _handle_turn(
        self,
        text: str,
        *,
        speaker_name: str | None,
        speaker_role: str,
        record_prospect_turn: bool,
        scripted: LLMResult | None,
    ) -> dict[str, Any]:
        """Process one utterance/message with quiet human-in-loop mode + parallel tool execution."""
        t0 = time.perf_counter()
        self._turn_seq += 1
        my_turn = self._turn_seq
        self.state.demo.new_turn()
        secrets_list = [self.config.demo_pass.get_secret_value()]

        role_norm = "team" if speaker_role == "team" else "prospect"
        if role_norm == "prospect" and speaker_name:
            team_names = {
                str(p.get("name", "")).strip().lower()
                for p in self.state.participants
                if p.get("role") == "team"
            }
            if speaker_name.strip().lower() in team_names:
                role_norm = "team"

        display_speaker = (
            speaker_name
            or ((self.state.owner or {}).get("name") if role_norm == "team" else None)
            or self.state.prospect.get("name")
            or ("Teammate" if role_norm == "team" else "Prospect")
        )

        if record_prospect_turn:
            raw_lang = self.state.team_language if role_norm == "team" else self.state.language
            raw_turn = self.state.add_transcript_turn(
                speaker=str(display_speaker),
                role=role_norm,
                text=text,
                lang=raw_lang,
                audience="all",
                extra_secrets=secrets_list,
            )
            await self.bus.emit("transcript.turn", {**raw_turn})

        clean_strip = text.strip()
        wake_ai = bool(
            re.search(
                r"^(?:@?metamate|hey\s+metamate|@?ava|hey\s+ava|back\s+to\s+metamate)\b|\b(?:metamate|ava),",
                clean_strip,
                re.IGNORECASE,
            )
        )

        # The customer asks MetaMate to drive the screen while a teammate is on the call: act on it
        # like an addressed request (in the customer's language), instead of staying quiet.
        if (
            not wake_ai
            and role_norm == "prospect"
            and self.state.active_agent == "human"
            and record_prospect_turn
            and scripted is None
            and _AGENT_COMMAND.search(clean_strip)
        ):
            wake_ai = True

        # If a teammate is already on the call and the prospect switches to a non-English language,
        # auto-activate Interpreter Mode and translate this utterance right away.
        if (
            self.state.active_agent == "human"
            and not self.state.interpreter_mode
            and role_norm == "prospect"
            and record_prospect_turn
            and scripted is None
            and not wake_ai
        ):
            detected_human_lang = detect_utterance_language(text, current_lang=self.state.language)
            if detected_human_lang and detected_human_lang not in _ENGLISH_CODES:
                self.state.language = detected_human_lang
                self.state.prospect["language"] = detected_human_lang
                await self.bus.emit(
                    "language.switched",
                    {
                        "code": detected_human_lang,
                        "label": LANGUAGE_LABELS.get(detected_human_lang, detected_human_lang),
                        "auto_detected": True,
                    },
                )
                self.state.interpreter_mode = True
                await self.bus.emit(
                    "interpreter.started",
                    {
                        "prospect_lang": detected_human_lang,
                        "team_lang": self.state.team_language,
                        "member_name": str((self.state.owner or {}).get("name") or "Teammate"),
                        "member_role": str((self.state.owner or {}).get("role") or "Sales"),
                    },
                )

        # Interpreter mode only makes sense while a teammate leads: after a hand-back or transfer
        # the AI must answer again instead of translating every turn.
        if self.state.interpreter_mode and self.state.active_agent != "human":
            await self._stop_interpreter()

        # The customer went back to English: everyone on the call understands them directly, so
        # interpreting stops (it starts again by itself if they speak Hindi or another language).
        if (
            self.state.interpreter_mode
            and role_norm == "prospect"
            and record_prospect_turn
            and scripted is None
            and not wake_ai
            and _is_plain_english(text)
        ):
            self.state.language = self.state.team_language
            self.state.prospect["language"] = self.state.team_language
            await self.bus.emit(
                "language.switched",
                {
                    "code": self.state.team_language,
                    "label": LANGUAGE_LABELS.get(self.state.team_language, "English"),
                    "auto_detected": True,
                },
            )
            await self._stop_interpreter()

        # Interpreter mode: live two-way translation when a non-English prospect meets an English teammate
        if self.state.interpreter_mode and not wake_ai:
            return await self._interpret_turn(
                text,
                role_norm=role_norm,
                speaker=str(display_speaker),
                run_coach=record_prospect_turn,
            )

        # Stay quiet once a human specialist has joined unless addressed as "MetaMate, ..." or "Hey Ava"
        if (role_norm == "team" or self.state.active_agent == "human") and not wake_ai:
            if record_prospect_turn and role_norm == "prospect":
                task = asyncio.create_task(
                    self.coach.analyze_turn(
                        prospect_text=text,
                        state=self.state,
                        bus=self.bus,
                        product_map=self.product_map,
                    )
                )
                self._background_tasks.add(task)
                task.add_done_callback(self._background_tasks.discard)
            await self.bus.emit("orb.state", {"state": "idle", "agent": self.state.active_agent})
            return {
                "reply": "",
                "quiet_mode": True,
                "speaker": str(display_speaker),
                "agent": self.state.active_agent,
                "language": self.state.language,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "tools": [],
                "intent_score": self.state.intent_score,
            }

        if self.state.active_agent == "human" and re.search(
            r"\b(?:back to metamate|resume demo|hand back|metamate take over)\b",
            clean_strip,
            re.IGNORECASE,
        ):
            self.state.active_agent = "metamate"
            await self.bus.emit("agent.switched", {"agent": "metamate", "color": "violet"})
            if self.state.interpreter_mode:
                await self._stop_interpreter()

        await self.bus.emit("orb.state", {"state": "thinking", "agent": self.state.active_agent})

        is_ava = self.state.active_agent == "ava"
        history = self._llm_history(4)
        if not history:
            history = [{"role": "user", "content": text}]

        prev_lang = self.state.language
        auto_lang = (
            detect_utterance_language(text, current_lang=prev_lang)
            if record_prospect_turn and scripted is None
            else None
        )
        prev_voice = normalize_voice_gender(self.state.voice_gender)
        auto_voice = (
            detect_voice_gender_preference(text, current_gender=prev_voice)
            if record_prospect_turn and scripted is None
            else None
        )

        hint_for_turn = self.state.coach_hint if self._has_introduced else ""
        if self._has_introduced and "recording" not in hint_for_turn.lower():
            hint_for_turn = (
                f"{hint_for_turn} (Already introduced; answer directly without re-asking recording consent.)"
            ).strip()
        if auto_lang:
            lang_label = LANGUAGE_LABELS.get(auto_lang, auto_lang)
            hint_for_turn = (
                f"{hint_for_turn} (The prospect just code-switched to {lang_label} [{auto_lang}]. "
                f"Reply naturally in {lang_label} matching their switch while keeping Orbit CRM feature names exact.)"
            ).strip()
        if auto_voice:
            hint_for_turn = (
                f"{hint_for_turn} (The prospect asked to switch to the {auto_voice} voice. "
                f"Call set_voice(gender='{auto_voice}') and briefly confirm the voice switch.)"
            ).strip()

        destructive_request = bool(
            scripted is None and role_norm == "prospect" and _DESTRUCTIVE_REQUEST_RE.search(text)
        )
        if destructive_request:
            await self.bus.emit(
                "guardrail.blocked",
                {
                    "action": "prospect_request",
                    "label": mask_pii(text, extra_secrets=secrets_list)[:120],
                    "reason": "Destructive data request refused in code; demo data stays read-only",
                },
            )
            hint_for_turn = (
                f"{hint_for_turn} (Guardrail: the prospect asked to delete or wipe data. That is "
                "blocked in code. Do not call show_feature or freeform_action. Say briefly that you "
                "can't change or delete data in this demo and offer a safe alternative or a teammate.)"
            ).strip()

        # The rules stay the same every turn so the prompt cache stays warm (a miss costs a few
        # hundred ms); the coach hint, prospect, demo progress and screen follow them, uncached.
        system_prompt = self._system_prompt(is_ava=is_ava)

        section_view = {"heading": "", "text": ""}
        if scripted is None and self.browser is not None and self.browser.page is not None:
            section_view = await self.browser.section_in_view()
            if not _SCREEN_QUESTION.search(text):
                section_view["text"] = ""  # the heading is enough unless they ask about the screen
            else:
                section_view["text"] = section_view["text"][:500]
        fast_nav = scripted or (
            self._maybe_fast_nav_result(text)
            if self._has_introduced and auto_lang is None and not destructive_request
            else None
        )
        if fast_nav is not None:
            result = fast_nav
        else:
            llm_messages = [dict(m) for m in history]
            system_context = self._turn_context(
                is_ava=is_ava,
                coach_hint=hint_for_turn,
                screen=await self._screen_note(section_view),
            )
            result = await self.llm.complete_turn(
                system_prompt=system_prompt,
                system_context=system_context,
                messages=llm_messages,
                tools=openai_tool_definitions(
                    include_transfer_to_ava=not is_ava,
                    tour_controls=self._tour_state != "idle",
                ),
                tool_schemas=TOOL_SCHEMAS,
                tier="smart" if is_ava else "fast",
                mock_context={
                    "user_text": text,
                    "agent_role": self.state.active_agent,
                    "language": prev_lang,
                    "prospect": {**self.state.prospect, "voice_gender": prev_voice},
                    "has_introduced": self._has_introduced,
                    "product_map": self.product_map,
                    "scheduling": {
                        "offered": bool(self.state.offered_slots),
                        "pending_slot": self.state.pending_meeting_slot,
                    },
                    "screen_section": " ".join(
                        p for p in (section_view["heading"], section_view["text"]) if p
                    ),
                },
            )
            if not result.text and not result.tool_calls:
                result = self.llm.mock.generate_turn(
                    user_text=text,
                    agent_role=self.state.active_agent,
                    language=prev_lang,
                    prospect={**self.state.prospect, "voice_gender": prev_voice},
                    has_introduced=self._has_introduced,
                    product_map=self.product_map,
                    scheduling={
                        "offered": bool(self.state.offered_slots),
                        "pending_slot": self.state.pending_meeting_slot,
                    },
                )
        if destructive_request:
            kept = [tc for tc in result.tool_calls if tc.name not in _BROWSER_TOOLS]
            if len(kept) != len(result.tool_calls) or not result.text.strip():
                # The model reached for the screen anyway, so its words describe that action.
                result.text = _DESTRUCTIVE_REFUSAL
            else:
                # A refusal is one breath, not a speech: keep the model's first two sentences
                # (in the prospect's language) and drop the rest.
                result.text = _first_sentences(result.text, 2)
            result.tool_calls = kept
        if self._is_meta_commentary(result.text) and any(
            tc.name in ("explain_only_on_request", "start_guided_tour") for tc in result.tool_calls
        ):
            # The model wrote its reasoning ("The prospect wants…") instead of a reply: say the
            # standard line for the tool rather than "Sorry, I didn't quite catch that".
            result.text = ""
        if any(tc.name == "explain_only_on_request" for tc in result.tool_calls):
            # Holding wins over a tour start in the same turn.
            result.tool_calls = [
                tc
                for tc in result.tool_calls
                if tc.name not in ("explain_only_on_request", "start_guided_tour")
            ]
            self._hold_tour()
            if not result.text.strip() and not result.tool_calls:
                result.text = await self._localize(
                    _TOUR_HELD_LINE
                    if self._tour_state == "paused"
                    else "Sure, I'll only explain what you ask about."
                )
        if any(tc.name == "start_guided_tour" for tc in result.tool_calls):
            from_start = any(
                tc.name == "start_guided_tour" and tc.arguments.get("from_start")
                for tc in result.tool_calls
            )
            # The tour opens every page itself: drop page moves from the same turn so the
            # first page is not shown twice.
            result.tool_calls = [
                tc
                for tc in result.tool_calls
                if tc.name != "start_guided_tour" and tc.name not in _BROWSER_TOOLS
            ]
            if from_start and self.state.active_agent == "metamate":
                self.stop_tour()  # "walk me through it again": from the first page
            started = self.state.active_agent == "metamate" and self._start_tour(restart=True)
            if started and not result.text.strip():
                result.text = await self._localize("Great, let's start.")
            elif not started and not result.text.strip():
                result.text = await self._localize(
                    "I can't open the product right now, but ask me anything about it."
                )
        self._has_introduced = True

        # Run TTS audio synthesis and Playwright/tool execution concurrently for Karumi-speed parallel response.
        raw_predicted = result.text or self._predict_reply_from_calls(result.tool_calls)
        predicted_text = "" if self._is_meta_commentary(raw_predicted) else raw_predicted
        if not predicted_text and result.tool_calls:
            predicted_text = self._predict_reply_from_calls(result.tool_calls)
        turn_feature_id: str | None = None
        for tc in result.tool_calls:
            if tc.name == "show_feature" and turn_feature_id is None:
                feat_match = find_feature(
                    self.product_map, str((tc.arguments or {}).get("feature_id", ""))
                )
                turn_feature_id = str(feat_match["id"]) if feat_match else None
        target_lang = auto_lang or self.state.language
        has_explicit_set_lang = any(tc.name == "set_language" for tc in result.tool_calls)
        if auto_lang and not has_explicit_set_lang:
            self.state.language = auto_lang
            self.state.prospect["language"] = auto_lang
            await self.bus.emit(
                "language.switched",
                {
                    "code": auto_lang,
                    "label": LANGUAGE_LABELS.get(auto_lang, auto_lang),
                    "auto_detected": True,
                },
            )
        target_voice = auto_voice or normalize_voice_gender(self.state.voice_gender)
        has_explicit_set_voice = any(tc.name == "set_voice" for tc in result.tool_calls)
        if auto_voice and not has_explicit_set_voice:
            self.state.voice_gender = auto_voice
            self.state.prospect["voice_gender"] = auto_voice
            await self.bus.emit(
                "voice.switched",
                {
                    "gender": auto_voice,
                    "label": f"{auto_voice.title()} Voice",
                    "auto_detected": True,
                },
            )
        target_persona = self._voice_agent()
        for tc in result.tool_calls:
            if tc.name == "set_language" and tc.arguments.get("code"):
                target_lang = normalize_language_code(str(tc.arguments["code"])) or target_lang
            elif tc.name == "set_voice" and tc.arguments.get("gender"):
                target_voice = normalize_voice_gender(str(tc.arguments["gender"]))
            elif tc.name == "transfer_to_ava":
                target_persona = "ava"
            elif tc.name == "transfer_to_metamate":
                target_persona = "metamate"
        if self._native_voice_missing(target_lang):
            await self._maybe_warn_tts_unavailable(target_lang)

        spoken_via_plan = False
        plan_audio_b64: str | None = None
        plan_audio_mime = ""
        plan_turn_entry: dict[str, Any] = {}

        async def _speak_plan_narration(narration_text: str) -> None:
            nonlocal spoken_via_plan, plan_audio_b64, plan_audio_mime, plan_turn_entry
            clean_narr = self._clean_agent_reply(narration_text.strip(), tool_outputs=[])
            if not clean_narr or spoken_via_plan:
                return
            spoken_via_plan = True
            if self.enable_tts_audio:
                plan_audio_b64, plan_audio_mime = await synthesize_speech_b64(
                    clean_narr,
                    language=target_lang,
                    persona=target_persona,
                    voice_gender=target_voice,
                    config=self.config,
                )
                if plan_audio_b64:
                    self.latest_audio_b64 = plan_audio_b64
                    self.latest_audio_mime = plan_audio_mime
                    self.latest_audio_audience = "all"
            plan_latency = round((time.perf_counter() - t0) * 1000.0, 2)
            plan_turn_entry = self.state.add_transcript_turn(
                speaker="Ava" if target_persona == "ava" else "MetaMate",
                role=target_persona,
                text=clean_narr,
                lang=target_lang,
                latency_ms=plan_latency,
                extra_secrets=secrets_list,
            )
            await self.bus.emit("orb.state", {"state": "speaking", "agent": target_persona})
            self._track_spoken(plan_turn_entry)
            await self.bus.emit(
                "transcript.turn",
                {**plan_turn_entry, "audio_b64": plan_audio_b64, "audio_mime": plan_audio_mime},
            )

        # Avoid running both show_feature and freeform_action simultaneously on the same browser page.
        has_show_feature = any(tc.name == "show_feature" for tc in result.tool_calls)
        if has_show_feature and any(tc.name == "freeform_action" for tc in result.tool_calls):
            result.tool_calls = [tc for tc in result.tool_calls if tc.name != "freeform_action"]

        has_freeform = any(tc.name == "freeform_action" for tc in result.tool_calls)
        has_multi_step_skill = any(
            tc.name == "show_feature"
            and len(
                self.executor.feature_steps_for(
                    find_feature(
                        self.product_map,
                        str((tc.arguments or {}).get("feature_id", "")),
                    )
                    or {},
                    tc.arguments or {},
                )
            )
            > 1
            for tc in result.tool_calls
        )

        step_spoken_texts: list[str] = []
        last_step_turn: dict[str, Any] = {}
        last_step_audio_b64: str | None = None
        last_step_audio_mime = ""
        # Step lines being synthesized, by text: a walkthrough asks for the next line early.
        step_clips: dict[str, asyncio.Task[tuple[str | None, str]]] = {}

        def _step_clip(clean_step: str) -> asyncio.Task[tuple[str | None, str]]:
            task = step_clips.get(clean_step)
            if task is None:
                task = asyncio.create_task(
                    synthesize_speech_b64(
                        clean_step,
                        language=target_lang,
                        persona=target_persona,
                        voice_gender=target_voice,
                        config=self.config,
                    )
                )
                step_clips[clean_step] = task
            return task

        def _prefetch_step(step_text: str) -> None:
            if not self.enable_tts_audio or self._turn_seq != my_turn:
                return
            clean_step = self._clean_agent_reply(step_text.strip(), tool_outputs=[])
            if clean_step:
                _step_clip(clean_step)

        async def _speak_step(step_text: str) -> float:
            nonlocal last_step_turn, last_step_audio_b64, last_step_audio_mime
            if self._turn_seq != my_turn:
                return 0.0
            clean_step = self._clean_agent_reply(step_text.strip(), tool_outputs=[])
            if not clean_step:
                return 0.0
            s_audio: str | None = None
            s_mime = ""
            if self.enable_tts_audio:
                s_audio, s_mime = await _step_clip(clean_step)
                if s_audio:
                    self.latest_audio_b64 = s_audio
                    self.latest_audio_mime = s_mime
                    self.latest_audio_audience = "all"
                    last_step_audio_b64 = s_audio
                    last_step_audio_mime = s_mime
            if self._turn_seq != my_turn:
                return 0.0
            step_latency = (
                round((time.perf_counter() - t0) * 1000.0, 2) if not step_spoken_texts else None
            )
            last_step_turn = self.state.add_transcript_turn(
                speaker="Ava" if target_persona == "ava" else "MetaMate",
                role=target_persona,
                text=clean_step,
                lang=target_lang,
                latency_ms=step_latency,
                extra_secrets=secrets_list,
            )
            step_spoken_texts.append(clean_step)
            self._track_spoken(last_step_turn, turn_feature_id)
            await self.bus.emit("orb.state", {"state": "speaking", "agent": target_persona})
            await self.bus.emit(
                "transcript.turn",
                {
                    **last_step_turn,
                    "audio_b64": s_audio,
                    "audio_mime": s_mime,
                    "step_sync": True,
                },
            )
            if not self.enable_tts_audio:
                return 0.0
            played = audio_duration_seconds(s_audio, s_mime)
            if played:
                # The clip's real length plus a moment for the browser to start it, so the
                # next step waits for this line instead of a word-count guess.
                return round(played + 0.2, 2)
            words = max(1, len(clean_step.split()))
            return round(max(1.8, min(4.6, words * 0.37)), 2)

        async def _run_tts() -> _Speech:
            if not predicted_text or has_freeform or has_multi_step_skill:
                return _Speech()
            return await self._synthesize_first(
                predicted_text,
                language=target_lang,
                persona=target_persona,
                voice_gender=target_voice,
            )

        async def _run_tools() -> list[dict[str, Any] | BaseException]:
            if not result.tool_calls:
                return []
            self.executor.set_narration_hook(_speak_plan_narration)
            self.executor.set_step_hooks(
                on_step_speak=_StepVoice(_speak_step, _prefetch_step),
                is_cancelled=lambda: self._turn_seq != my_turn,
            )
            try:
                # Open any page first, then scroll it: "go to leads and scroll down".
                calls = result.tool_calls
                first = sorted(
                    (i for i, tc in enumerate(calls) if tc.name != "scroll_page"),
                    key=lambda i: calls[i].name != "close_dialog",
                )
                later = [i for i, tc in enumerate(calls) if tc.name == "scroll_page"]
                outs: list[dict[str, Any] | BaseException] = [{} for _ in calls]
                firsts = await asyncio.gather(
                    *(self.executor.execute(calls[i].name, calls[i].arguments) for i in first),
                    return_exceptions=True,
                )
                for i, out in zip(first, firsts, strict=True):
                    outs[i] = out
                for i in later:
                    if self._turn_seq != my_turn:
                        outs[i] = {"ok": True, "success": False, "stopped": True}
                        continue
                    try:
                        outs[i] = await self.executor.execute(calls[i].name, calls[i].arguments)
                    except Exception as exc:
                        outs[i] = exc
                return outs
            finally:
                self.executor.set_narration_hook(None)
                self.executor.set_step_hooks(on_step_speak=None, is_cancelled=None)
                for pending in step_clips.values():
                    pending.cancel()

        ui_tool_names = {"show_feature", "show_roi", "scroll_page", "close_dialog"}
        # Tools whose result does not change what is said: speak first, run them after. If one
        # fails, the emitted_early branch below sends a corrected reply.
        speak_first_tools = ui_tool_names | {
            "update_prospect",
            "request_human",
            "transfer_to_ava",
            "secure_next_step",
            "set_language",
            "set_voice",
        }
        has_ui_tools = any(tc.name in ui_tool_names for tc in result.tool_calls)
        has_lookup = any(tc.name == "answer_from_knowledge" for tc in result.tool_calls)
        early_voice = bool(
            predicted_text
            and result.tool_calls
            and all(tc.name in speak_first_tools for tc in result.tool_calls)
            and (has_ui_tools or result.text.strip())
            and not has_freeform
            and not has_multi_step_skill
            and not has_lookup
            and not self._is_deferred_text(predicted_text)
        )

        emitted_early = False
        reply_text = result.text or ""
        turn_entry: dict[str, Any] = {}
        active_speaker = "Ava" if target_persona == "ava" else "MetaMate"

        if early_voice:
            # Synthesize and start voice playback FIRST, then immediately walk UI steps in sync.
            speech = await _run_tts()
            if self._turn_seq != my_turn:
                speech.cancel()
                return {"reply": "", "cancelled": True}
            audio_b64, audio_mime = speech.audio_b64, speech.audio_mime
            voice_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            reply_text = predicted_text
            turn_entry = self.state.add_transcript_turn(
                speaker=active_speaker,
                role=target_persona,
                text=reply_text,
                lang=target_lang,
                latency_ms=voice_latency_ms,
                extra_secrets=secrets_list,
            )
            self._track_spoken(turn_entry, turn_feature_id)
            await self.bus.emit("orb.state", {"state": "speaking", "agent": target_persona})
            await self.bus.emit(
                "transcript.turn",
                {**turn_entry, "audio_b64": audio_b64, "audio_mime": audio_mime},
            )
            self._stream_rest(speech, turn_entry)
            emitted_early = True
            exec_results = await _run_tools()
        else:
            speech, exec_results = await asyncio.gather(_run_tts(), _run_tools())
            audio_b64, audio_mime = speech.audio_b64, speech.audio_mime

        if self._turn_seq != my_turn:
            return {"reply": "", "cancelled": True}

        tool_outputs: list[dict[str, Any]] = []
        if result.tool_calls:
            for tc, out in zip(result.tool_calls, exec_results, strict=True):
                payload = out if isinstance(out, dict) else {"error": str(out)}
                tool_outputs.append({"tool": tc.name, "args": tc.arguments, "result": payload})

        total_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        self.state.record_usage(
            provider=result.provider,
            model=result.model,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            estimated_cost_usd=result.estimated_cost_usd,
            fallback_from=result.fallback_from,
            rate_limited=result.rate_limited,
        )

        if step_spoken_texts and last_step_turn:
            reply_text = " ".join(step_spoken_texts)
            turn_entry = {**last_step_turn, "text": reply_text}
            audio_b64 = last_step_audio_b64
            audio_mime = last_step_audio_mime
            await self.bus.emit("orb.state", {"state": "idle", "agent": self.state.active_agent})
        elif spoken_via_plan and plan_turn_entry:
            reply_text = str(plan_turn_entry.get("text", ""))
            turn_entry = plan_turn_entry
            audio_b64 = plan_audio_b64
            audio_mime = plan_audio_mime
        elif emitted_early:
            providers = self.llm.config.available_llm_providers()
            already_refused = any(
                w in reply_text.lower()
                for w in ("cannot", "can't", "blocked", "restricted", "not able")
            )
            failed_outputs = [
                o
                for o in tool_outputs
                if isinstance(o.get("result"), dict)
                and (o["result"].get("success") is False or o["result"].get("blocked"))
            ]
            scroll_misses = [
                str(o["result"].get("message") or "")
                for o in failed_outputs
                if o["tool"] == "scroll_page" and not o["result"].get("stopped")
            ]
            if scroll_misses and len(scroll_misses) == len(failed_outputs):
                # "Scrolling down" was already said: correct it with what really happened.
                corr_text = await self._localize(" ".join(m for m in scroll_misses if m))
                if corr_text:
                    corr_turn = self.state.add_transcript_turn(
                        speaker=active_speaker,
                        role=target_persona,
                        text=corr_text,
                        lang=target_lang,
                        latency_ms=total_latency_ms,
                        extra_secrets=secrets_list,
                    )
                    await self._emit_spoken_turn(corr_turn)
                    reply_text = f"{reply_text} {corr_text}".strip()
                    turn_entry = {**corr_turn, "text": reply_text}
            elif failed_outputs and providers and providers[0] != "mock" and not already_refused:
                corr_text = await self._synthesize_grounded_reply(
                    user_text=text,
                    initial_text=reply_text,
                    tool_outputs=failed_outputs,
                    language=target_lang,
                )
                if corr_text and corr_text != reply_text:
                    corr_turn = self.state.add_transcript_turn(
                        speaker=active_speaker,
                        role=target_persona,
                        text=corr_text,
                        lang=target_lang,
                        latency_ms=total_latency_ms,
                        extra_secrets=secrets_list,
                    )
                    await self._emit_spoken_turn(corr_turn, feature_id=turn_feature_id)
                    reply_text = corr_text
                    turn_entry = corr_turn
        else:
            reply_text = result.text or self._fallback_reply_from_tools(tool_outputs)
            if tool_outputs and self._should_synthesize_tool_reply(result.text, tool_outputs):
                reply_text = await self._synthesize_grounded_reply(
                    user_text=text,
                    initial_text=result.text,
                    tool_outputs=tool_outputs,
                    language=target_lang,
                )
            reply_text = self._clean_agent_reply(reply_text, tool_outputs=tool_outputs)
            # Re-synthesize when the text changed, or when nothing was spoken: a walkthrough or
            # browser action that was expected to speak did not run (no browser, failed skill).
            if reply_text != predicted_text or not speech.audio_b64:
                speech.cancel()
                speech = await self._synthesize_first(
                    reply_text,
                    language=self.state.language,
                    persona=self._voice_agent(),
                    voice_gender=normalize_voice_gender(self.state.voice_gender),
                )
                audio_b64, audio_mime = speech.audio_b64, speech.audio_mime
            if self._turn_seq != my_turn:
                speech.cancel()
                return {"reply": "", "cancelled": True}

            active_speaker = "Ava" if self.state.active_agent == "ava" else "MetaMate"
            turn_entry = self.state.add_transcript_turn(
                speaker=active_speaker,
                role=self._voice_agent(),
                text=reply_text,
                lang=self.state.language,
                latency_ms=total_latency_ms,
                extra_secrets=secrets_list,
            )
            self._track_spoken(turn_entry, turn_feature_id)

            await self.bus.emit(
                "orb.state", {"state": "speaking", "agent": self.state.active_agent}
            )
            await self.bus.emit(
                "transcript.turn",
                {**turn_entry, "audio_b64": audio_b64, "audio_mime": audio_mime},
            )
            self._stream_rest(speech, turn_entry)

        # The walkthrough or plan narration spoke instead of the predicted reply: drop its clips.
        speech.cancel()

        trace_model = result.model
        if has_freeform and self.config.claude_smart_model and "anthropic" in result.provider:
            trace_model = f"{result.model} -> {self.config.claude_smart_model}"
        await self.bus.emit(
            "brain.trace",
            {
                "intent_score": self.state.intent_score,
                "provider": result.provider,
                "model": trace_model,
                "fallback_from": result.fallback_from,
                "latency_ms": total_latency_ms,
                "tools": tool_outputs,
                "current_page": self.state.current_page,
                "active_agent": self.state.active_agent,
                "language": self.state.language,
            },
        )

        # Schedule Coach asynchronously so voice response returns immediately
        if record_prospect_turn:
            task = asyncio.create_task(
                self.coach.analyze_turn(
                    prospect_text=text,
                    state=self.state,
                    bus=self.bus,
                    product_map=self.product_map,
                )
            )
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)

        return {
            "reply": turn_entry["text"],
            "speaker": active_speaker,
            "agent": self.state.active_agent,
            "language": self.state.language,
            "latency_ms": total_latency_ms,
            "provider": result.provider,
            "model": result.model,
            "fallback_from": result.fallback_from,
            "tools": tool_outputs,
            "intent_score": self.state.intent_score,
            "audio_b64": audio_b64,
            "audio_mime": audio_mime,
            "spoken_in_sync": bool(step_spoken_texts) and self.enable_tts_audio,
        }

    async def handle_remote_click(self, x: int, y: int) -> dict[str, Any]:
        """Execute a prospect's interactive canvas click in Playwright with guardrails and brief co-narration."""
        self.cancel_active_turn()
        if self._tour_state == "running":
            self._tour_hold_until = time.monotonic() + _TOUR_DIRECTED_HOLD_SEC
        if self.browser is None:
            return {"ok": False, "blocked": False, "error": "Shared browser is not active"}

        click_res = await self.browser.remote_click_at(x, y)
        if click_res.get("blocked"):
            reason = str(click_res.get("reason") or "Restricted action blocked by guardrail")
            await self.bus.emit(
                "guardrail.blocked",
                {"action": "remote_click", "reason": reason, "label": click_res.get("label", "")},
            )
            if self.state.active_agent != "human":
                msg = (
                    f"Guardrail blocked {click_res.get('label') or 'that action'} — "
                    "destructive and billing controls stay disabled during live demos."
                )
                turn = self.state.add_transcript_turn(
                    speaker="Ava" if self.state.active_agent == "ava" else "MetaMate",
                    role=self.state.active_agent,
                    text=msg,
                    lang=self.state.language,
                )
                await self._emit_spoken_turn(turn)
            return click_res

        if click_res.get("current_page"):
            self.state.current_page = str(click_res["current_page"])
        label = str(click_res.get("label") or "").strip()
        if click_res.get("page_changed") or click_res.get("interactive"):
            await self.bus.emit(
                "skill.executed",
                {
                    "feature_id": "remote_click",
                    "name": label or self.state.current_page,
                    "page": self.state.current_page,
                    "verified": True,
                },
            )
            if self.state.active_agent != "human" and (click_res.get("page_changed") or label):
                if click_res.get("page_changed"):
                    note = (
                        f"You opened {self.state.current_page} — feel free to click around or ask "
                        "me to walk through any section here."
                    )
                else:
                    note = f"You clicked {label} — go ahead and try it out or ask me if you have a question."
                turn = self.state.add_transcript_turn(
                    speaker="Ava" if self.state.active_agent == "ava" else "MetaMate",
                    role=self.state.active_agent,
                    text=note,
                    lang=self.state.language,
                )
                await self._emit_spoken_turn(turn)
        return click_res

    async def handle_human_command(
        self, command: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Handle live commands sent from the Team Console while a human teammate speaks."""
        data = payload or {}
        if command == "show_feature":
            return await self.executor.execute(
                "show_feature", {"feature_id": str(data.get("feature_id", "view_leads"))}
            )
        if command == "show_roi":
            return await self.executor.execute(
                "show_roi",
                {
                    "team_size": int(
                        data.get("team_size") or self.state.prospect.get("team_size") or 10
                    ),
                    "hours_saved_per_week": float(data.get("hours_saved_per_week") or 4.0),
                },
            )
        if command == "transfer_to_metamate":
            return await self.executor.execute("transfer_to_metamate", {})
        if command == "transfer_to_ava":
            return await self.executor.execute("transfer_to_ava", {})
        if command == "interpreter_toggle":
            enabled = bool(data.get("enabled", not self.state.interpreter_mode))
            self.state.interpreter_mode = enabled
            await self.bus.emit(
                "interpreter.toggled",
                {
                    "enabled": enabled,
                    "prospect_lang": self.state.language,
                    "team_lang": self.state.team_language,
                },
            )
            return {"ok": True, "interpreter_mode": enabled}
        if command == "say":
            msg = str(data.get("text", "")).strip()
            if msg:
                turn = self.state.add_transcript_turn(
                    speaker="Ava" if self.state.active_agent == "ava" else "MetaMate",
                    role=self._voice_agent(),
                    text=msg,
                )
                await self._emit_spoken_turn(turn)
                return {"ok": True, "turn": turn}
        return {"ok": False, "error": f"Unknown command: {command}"}

    def _native_voice_missing(self, lang: str) -> bool:
        """Yoruba, Hausa and Igbo replies have no voice without Spitch: captions only."""
        return (
            lang in {"yo", "ha", "ig"} and not self.config.spitch_api_key.get_secret_value().strip()
        )

    async def _maybe_warn_tts_unavailable(self, lang: str) -> bool:
        """Emit a single warning per unavailable language so captions-only mode stays explicit."""
        if not (
            self.enable_tts_audio
            and self.config.mock_mode != "on"
            and lang in _INTERPRETER_NO_TTS_LANGS
        ):
            return False
        if lang not in self._tts_unavailable_warned:
            self._tts_unavailable_warned.add(lang)
            await self.bus.emit(
                "interpreter.tts_unavailable",
                {
                    "language": lang,
                    "label": LANGUAGE_LABELS.get(lang, lang),
                    "badge": "beta / captions only",
                    "reason": "Native voice synthesis unavailable; delivering translated captions only.",
                },
            )
        return True

    def _member_role_for(self, speaker: str, default_role: str = "Sales") -> str:
        clean_name = speaker.strip().lower()
        for p in self.state.participants:
            if p.get("role") == "team" and str(p.get("name", "")).strip().lower() == clean_name:
                raw_role = str(p.get("persona_role") or "").strip()
                if raw_role and raw_role.lower() != "specialist":
                    return raw_role.replace("_", " ").title()
        owner_role = str((self.state.owner or {}).get("role") or "").strip()
        if owner_role:
            return owner_role.replace("_", " ").title()
        return default_role

    async def announce_human_joined(self, member_name: str, member_role: str) -> dict[str, Any]:
        """Deliver a concise warm intro (and start Interpreter Mode if prospect speaks non-English)."""
        self.stop_tour()
        company = self.state.prospect.get("company") or "our prospect"
        features = ", ".join(self.state.features_shown) or "product discovery"
        self.state.active_agent = "human"
        await self.bus.emit("agent.switched", {"agent": "human", "person": member_name})

        prospect_lang = self.state.language
        if prospect_lang not in _ENGLISH_CODES:
            self.state.interpreter_mode = True
            role_label = (
                member_role.replace("_", " ").title()
                if member_role and member_role.lower() != "specialist"
                else self._member_role_for(member_name, "Sales")
            )
            await self.bus.emit(
                "interpreter.started",
                {
                    "prospect_lang": prospect_lang,
                    "team_lang": self.state.team_language,
                    "member_name": member_name,
                    "member_role": role_label,
                },
            )
            english_intro = (
                f"{member_name} from {role_label} has joined. I'll translate between you."
            )
            prospect_intro = _interpreter_intro_text(member_name, role_label, prospect_lang)
            voice_gender = normalize_voice_gender(self.state.voice_gender)
            speech = await self._synthesize_first(
                prospect_intro,
                language=prospect_lang,
                persona="metamate",
                voice_gender=voice_gender,
                audience="prospect",
                allow_english_fallback=False,
            )
            tts_unavail = (
                await self._maybe_warn_tts_unavailable(prospect_lang)
                if not speech.audio_b64
                else False
            )
            prospect_turn = self.state.add_transcript_turn(
                speaker="MetaMate",
                role="metamate",
                text=prospect_intro,
                lang=prospect_lang,
                audience="prospect",
                original_text=english_intro,
                source_lang=self.state.team_language,
                source_speaker=member_name,
                source_role=role_label,
                tts_unavailable=tts_unavail,
            )
            await self.bus.emit("orb.state", {"state": "speaking", "agent": "human"})
            await self.bus.emit(
                "transcript.turn",
                {
                    **prospect_turn,
                    "audio_b64": speech.audio_b64,
                    "audio_mime": speech.audio_mime,
                },
            )
            self._stream_rest(speech, prospect_turn, audience="prospect")

            lang_label = LANGUAGE_LABELS.get(prospect_lang, prospect_lang)
            team_note = (
                f"{member_name} ({role_label}) joined — Live Interpreter active "
                f"({lang_label} ↔ English)."
            )
            team_turn = self.state.add_transcript_turn(
                speaker="MetaMate (interpreter)",
                role="metamate",
                text=team_note,
                lang=self.state.team_language,
                audience="team",
            )
            await self.bus.emit(
                "transcript.turn",
                {**team_turn, "audio_b64": None, "audio_mime": ""},
            )
            return {
                "intro": prospect_intro,
                "turn": prospect_turn,
                "team_turn": team_turn,
                "interpreter_mode": True,
            }

        self.state.interpreter_mode = False
        role_label = (
            member_role.replace("_", " ").title()
            if member_role and member_role.lower() != "specialist"
            else self._member_role_for(member_name, "Sales")
        )
        # Spoken to everyone, so only what the prospect saw, by name; the intent score and
        # other internal notes go to the team alone.
        seen = [
            str((find_feature(self.product_map, fid) or {}).get("name") or "").strip()
            for fid in self.state.features_shown
        ]
        seen = [name for name in seen if name][:3]
        prospect_name = str(self.state.prospect.get("name") or "").strip()
        who = prospect_name if prospect_name and prospect_name != "Lagos Prospect" else "we"
        intro = f"{member_name} from {role_label} has joined us. " + (
            f"{member_name}, {who} have been looking at {', '.join(seen)}. Over to you."
            if seen and who == "we"
            else f"{member_name}, {who} has been looking at {', '.join(seen)}. Over to you."
            if seen
            else f"{member_name}, over to you."
        )
        turn = self.state.add_transcript_turn(speaker="MetaMate", role="metamate", text=intro)
        await self._emit_spoken_turn(turn)
        briefing_turn = self.state.add_transcript_turn(
            speaker="MetaMate (briefing)",
            role="metamate",
            text=(
                f"Briefing for {member_name}: {company}, intent score {self.state.intent_score}/100, "
                f"features shown: {features}."
            ),
            audience="team",
        )
        await self.bus.emit(
            "transcript.turn", {**briefing_turn, "audio_b64": None, "audio_mime": ""}
        )
        return {"intro": intro, "turn": turn, "interpreter_mode": False}

    async def _interpret_turn(
        self,
        text: str,
        role_norm: str,
        speaker: str,
        *,
        run_coach: bool = True,
    ) -> dict[str, Any]:
        """Translate strictly between non-English prospect and English teammate without crosstalk."""
        t0 = time.perf_counter()
        secrets_list = [self.config.demo_pass.get_secret_value()]
        src = self.state.language if role_norm == "prospect" else self.state.team_language
        tgt = self.state.team_language if role_norm == "prospect" else self.state.language
        audience = "team" if role_norm == "prospect" else "prospect"
        source_role = self._member_role_for(speaker, "Sales") if role_norm == "team" else "Prospect"

        if role_norm == "team" and _COMMITMENT_RE.search(text):
            masked_commit = mask_pii(text.strip(), extra_secrets=secrets_list)
            self.state.human_commitments.append(
                {
                    "ts": datetime.now(UTC).isoformat(),
                    "text": masked_commit,
                    "person": speaker,
                }
            )
            await self.bus.emit(
                "human.commitment",
                {"text": masked_commit, "person": speaker},
            )

        clean_src = mask_pii(text.strip(), extra_secrets=secrets_list)
        src_label = LANGUAGE_LABELS.get(src, src)
        tgt_label = LANGUAGE_LABELS.get(tgt, tgt)
        sys_prompt = (
            f"You are a professional interpreter. Translate the text from {src_label} ({src}) "
            f"to {tgt_label} ({tgt}).\n"
            "Output ONLY the translation. Translate exactly: never add, remove, soften, "
            "answer, or comment. Keep product names, numbers, currency (₦) and button labels "
            "unchanged. Keep Yoruba/Igbo/Hausa diacritics."
        )

        translated = ""
        provider_used = "mock"
        model_used = "mock"
        try:
            res = await self.llm.complete_turn(
                system_prompt=sys_prompt,
                messages=[{"role": "user", "content": clean_src}],
                tools=None,
                tier="fast",
                mock_context={
                    "mode": "interpreter",
                    "src": src,
                    "tgt": tgt,
                    "user_text": clean_src,
                },
            )
            provider_used = res.provider
            model_used = res.model
            self.state.record_usage(
                provider=res.provider,
                model=res.model,
                prompt_tokens=res.prompt_tokens,
                completion_tokens=res.completion_tokens,
                estimated_cost_usd=res.estimated_cost_usd,
                fallback_from=res.fallback_from,
                rate_limited=res.rate_limited,
            )
            translated = mask_pii(
                _clean_translation_output(res.text or ""),
                extra_secrets=secrets_list,
            )
        except Exception as exc:
            logger.warning("Interpreter translation failed (%s)", type(exc).__name__)
            translated = ""

        if not translated:
            translated = f"{clean_src} [translation unavailable]"

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        audio_b64: str | None = None
        audio_mime = ""
        tts_unavail = False

        if role_norm == "prospect" and self.enable_tts_audio and translated != clean_src:
            # The teammate hears the customer's words in English, spoken by MetaMate.
            audio_b64, audio_mime = await synthesize_speech_b64(
                translated,
                language=tgt,
                persona="metamate",
                voice_gender=normalize_voice_gender(self.state.voice_gender),
                config=self.config,
            )
            if audio_b64:
                self.latest_audio_b64 = audio_b64
                self.latest_audio_mime = audio_mime
                self.latest_audio_audience = "team"
        if role_norm == "team":
            if self.enable_tts_audio:
                audio_b64, audio_mime = await synthesize_speech_b64(
                    translated,
                    language=tgt,
                    persona="metamate",
                    voice_gender=normalize_voice_gender(self.state.voice_gender),
                    config=self.config,
                    allow_english_fallback=False,
                )
            if audio_b64:
                self.latest_audio_b64 = audio_b64
                self.latest_audio_mime = audio_mime
                self.latest_audio_audience = "prospect"
            else:
                tts_unavail = await self._maybe_warn_tts_unavailable(tgt)

        trans_turn = self.state.add_transcript_turn(
            speaker="MetaMate (interpreter)",
            role="interpreter",
            text=translated,
            lang=tgt,
            latency_ms=latency_ms,
            audience=audience,
            original_text=clean_src,
            source_lang=src,
            source_speaker=speaker,
            source_role=source_role,
            tts_unavailable=tts_unavail,
            record_usage_latency=False,
            extra_secrets=secrets_list,
        )

        if audio_b64:
            await self.bus.emit("orb.state", {"state": "speaking", "agent": self.state.active_agent})
        else:
            await self.bus.emit("orb.state", {"state": "idle", "agent": self.state.active_agent})

        await self.bus.emit(
            "transcript.turn",
            {
                **trans_turn,
                "audio_b64": audio_b64,
                "audio_mime": audio_mime if audio_b64 else "",
            },
        )
        await self.bus.emit(
            "interpreter.turn",
            {
                "from": role_norm,
                "to": audience,
                "src": src,
                "tgt": tgt,
                "original": clean_src,
                "translated": translated,
                "latency_ms": latency_ms,
                "speaker": speaker,
                "source_role": source_role,
                "tts_unavailable": tts_unavail,
            },
        )

        if role_norm == "prospect" and run_coach:
            coach_input = translated.removeprefix("[EN] ").strip() or text
            task = asyncio.create_task(
                self.coach.analyze_turn(
                    prospect_text=coach_input,
                    state=self.state,
                    bus=self.bus,
                    product_map=self.product_map,
                )
            )
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)

        return {
            "reply": translated,
            "interpreter": True,
            "quiet_mode": False,
            "speaker": "MetaMate (interpreter)",
            "role": "interpreter",
            "audience": audience,
            "src": src,
            "tgt": tgt,
            "original": clean_src,
            "translated": translated,
            "agent": self.state.active_agent,
            "language": self.state.language,
            "latency_ms": latency_ms,
            "provider": provider_used,
            "model": model_used,
            "tools": [],
            "intent_score": self.state.intent_score,
            "audio_b64": audio_b64,
            "audio_mime": audio_mime,
            "tts_unavailable": tts_unavail,
        }

    async def _synthesize_first(
        self,
        text: str,
        *,
        language: str,
        persona: str,
        voice_gender: str | None = None,
        audience: str = "all",
        allow_english_fallback: bool = False,
    ) -> _Speech:
        """Start synthesizing every sentence at once and wait only for the first one.

        Deepgram returns a clip only when it is complete, so one long reply took 4-5 s before
        any sound. One sentence takes ~1.3 s, and the others finish while it plays.
        """
        speech = _Speech()
        if not (self.enable_tts_audio and text.strip()):
            return speech
        resolved_gender = normalize_voice_gender(
            voice_gender if voice_gender is not None else self.state.voice_gender
        )
        chunks = split_for_speech(text)
        tasks = [
            asyncio.create_task(
                synthesize_speech_b64(
                    chunk,
                    language=language,
                    persona=persona,
                    voice_gender=resolved_gender,
                    config=self.config,
                    allow_english_fallback=allow_english_fallback,
                )
            )
            for chunk in chunks
        ]
        speech.rest = list(zip(chunks[1:], tasks[1:], strict=True))
        try:
            speech.audio_b64, speech.audio_mime = await tasks[0]
        except Exception as exc:
            logger.warning("TTS failed for first sentence (%s)", type(exc).__name__)
        if not speech.audio_b64:
            # Without the first clip the browser speaks the whole text itself; the other clips
            # would repeat part of it.
            speech.cancel()
            return speech
        self.latest_audio_b64 = speech.audio_b64
        self.latest_audio_mime = speech.audio_mime
        self.latest_audio_audience = audience
        return speech

    def _stream_rest(
        self, speech: _Speech, turn_entry: dict[str, Any], *, audience: str | None = None
    ) -> None:
        """Send the remaining sentence clips, in order, as voice.chunk events for the browser queue."""
        if not speech.rest:
            return
        rest, speech.rest = speech.rest, []
        my_turn = self._turn_seq
        turn_key = f"{turn_entry.get('ts', '')}:{turn_entry.get('text', '')}"
        role = str(turn_entry.get("role") or self.state.active_agent)
        chunk_audience = str(audience or turn_entry.get("audience") or "all")

        async def _send() -> None:
            for seq, (chunk_text, task) in enumerate(rest, start=1):
                if self._turn_seq != my_turn:
                    for _, pending in rest[seq - 1 :]:
                        pending.cancel()
                    return
                try:
                    audio_b64, audio_mime = await task
                except Exception as exc:
                    logger.warning("TTS failed for sentence %d (%s)", seq + 1, type(exc).__name__)
                    audio_b64, audio_mime = None, ""
                if self._turn_seq != my_turn:
                    continue
                await self.bus.emit(
                    "voice.chunk",
                    {
                        "turn_key": turn_key,
                        "seq": seq,
                        "role": role,
                        "audience": chunk_audience,
                        "text": chunk_text,
                        "audio_b64": audio_b64,
                        "audio_mime": audio_mime,
                    },
                )

        task = asyncio.create_task(_send())
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

    async def _emit_spoken_turn(
        self,
        turn_entry: dict[str, Any],
        *,
        audience: str | None = None,
        allow_english_fallback: bool = False,
        feature_id: str | None = None,
        track: bool = True,
    ) -> tuple[str | None, str]:
        """Synthesize voice for a spoken turn and broadcast transcript + orb state."""
        turn_audience = str(audience or turn_entry.get("audience") or "all")
        if track and turn_audience != "team":
            self._track_spoken(turn_entry, feature_id)
        speech = await self._synthesize_first(
            str(turn_entry.get("text", "")),
            language=str(turn_entry.get("lang") or self.state.language),
            persona=str(turn_entry.get("role") or self._voice_agent()),
            voice_gender=normalize_voice_gender(self.state.voice_gender),
            audience=turn_audience,
            allow_english_fallback=allow_english_fallback,
        )
        await self.bus.emit("orb.state", {"state": "speaking", "agent": self.state.active_agent})
        await self.bus.emit(
            "transcript.turn",
            {
                **turn_entry,
                "audience": turn_audience,
                "audio_b64": speech.audio_b64,
                "audio_mime": speech.audio_mime,
            },
        )
        self._stream_rest(speech, turn_entry, audience=turn_audience)
        return speech.audio_b64, speech.audio_mime

    def _maybe_fast_nav_result(self, text: str) -> LLMResult | None:
        """Ultra-low-latency direct routing for short explicit "go to" and "scroll" commands.

        Going somewhere is acknowledged in a few words, with no explanation: the prospect asks
        for that separately ("explain this section").
        """
        if (
            self.state.language not in {"en-NG", "en-IN", "en"}
            or self.state.active_agent != "metamate"
            or not text.isascii()
        ):
            return None
        lower = text.lower().strip()
        words = lower.split()
        if not words or len(words) > 10 or "?" in lower:
            return None
        blocked_words = {
            "how", "why", "what", "explain", "describe", "tell", "mean", "about",
            "price", "pricing", "discount", "delete", "remove", "human",
            "add", "create", "click", "export", "filter", "search", "advance", "fill",
            "press", "download", "roi", "yoruba", "pidgin", "hausa", "igbo", "hindi",
            "abeg", "wetin", "sannu", "biko", "kedu", "namaste", "bawo",
        }  # fmt: skip
        token_words = set(re.findall(r"[a-z]+", lower))
        if (token_words & blocked_words) or "how far" in lower:
            return None

        calls: list[ToolCallRequest] = []
        acks: list[str] = []
        nav_text = lower
        scroll = parse_scroll_request(lower)
        if scroll is not None:
            direction, section, (a, b) = scroll
            nav_text = f"{lower[:a]} {lower[b:]}"  # "go to leads and scroll down" -> "go to leads"
        elif len(words) > 7 and not _CLOSE_REQUEST.search(lower):
            return None

        close_match = _CLOSE_REQUEST.search(nav_text)
        if close_match:
            calls.append(ToolCallRequest(id="fast-close-1", name="close_dialog", arguments={}))
            acks.append("Sure, closed.")
            # "close the leads page, take me to the dashboard": navigate by what follows "close".
            nav_text = f"{nav_text[: close_match.start()]} {nav_text[close_match.end():]}"
        feat_id, name = self._fast_nav_target(nav_text)
        if feat_id:
            calls.append(
                ToolCallRequest(
                    id="fast-nav-1", name="show_feature", arguments={"feature_id": feat_id}
                )
            )
            acks.append(f"Here's {name}.")
        if scroll is not None:
            calls.append(
                ToolCallRequest(
                    id="fast-scroll-1",
                    name="scroll_page",
                    arguments={"direction": direction, "section": section},
                )
            )
            ack = self._scroll_ack(direction, section)
            acks.append(ack if not acks else ack.removeprefix("Sure, ").capitalize())
        if not calls:
            return None
        return LLMResult(
            text=" ".join(acks),
            tool_calls=calls,
            provider="fast-nav",
            model="direct-skill",
            latency_ms=1.0,
        )

    def _fast_nav_target(self, lower: str) -> tuple[str, str]:
        """(feature id, name) of the view a short command names, or ("", "")."""
        target_map: tuple[tuple[tuple[str, ...], str], ...] = (
            (("reports", "report", "analytics", "forecast"), "revenue_reports"),
            (("leads", "lead", "prospects"), "view_leads"),
            (("deals", "deal", "pipeline", "kanban"), "deals_pipeline"),
            (("dashboard", "overview", "home"), "dashboard_overview"),
            (("settings", "setting", "configuration", "preferences"), "workspace_settings"),
        )
        for keywords, feat_id in target_map:
            if any(re.search(rf"\b{k}\b", lower) for k in keywords):
                feat = find_feature(self.product_map, feat_id)
                if feat:
                    return feat_id, str(feat.get("name") or feat_id)
        # Any discovered page/feature (or self-demo section) when demonstrating another site
        if self.product_map.get("mode") in ("external", "self"):
            for feat in self.product_map.get("features", []) or []:
                f_id = str(feat.get("id", ""))
                f_name = str(feat.get("name", "")).lower()
                f_page = str(feat.get("page", "")).strip("/").lower()
                if f_id and (
                    (f_page and len(f_page) > 2 and f_page in lower)
                    or (f_name and len(f_name) > 2 and f_name in lower)
                ):
                    return f_id, str(feat.get("name") or f_page or "that section")
        return "", ""

    def _predict_reply_from_calls(self, tool_calls: list[Any]) -> str:
        if not tool_calls:
            return ""
        first = tool_calls[0]
        name_of = getattr(first, "name", "")
        args = getattr(first, "arguments", {}) or {}
        if name_of == "show_feature":
            feat = find_feature(self.product_map, str(args.get("feature_id") or ""))
            if feat:
                # Going to a page is just that: a short acknowledgement, no explanation.
                return f"Here's {str(feat.get('name', 'that view')).strip()}."
        if name_of == "scroll_page":
            return self._scroll_ack(str(args.get("direction") or "down"), str(args.get("section") or ""))
        if name_of == "close_dialog":
            if len(tool_calls) > 1:
                nxt = tool_calls[1]
                if getattr(nxt, "name", "") == "show_feature":
                    feat = find_feature(
                        self.product_map, str((getattr(nxt, "arguments", {}) or {}).get("feature_id") or "")
                    )
                    if feat:
                        return f"Sure, closing that. Here's {str(feat.get('name', 'that view')).strip()}."
            return "Sure, closed."
        return ""

    @staticmethod
    def _scroll_ack(direction: str, section: str) -> str:
        if section.strip():
            return f"Sure, going to {section.strip()}."
        return {
            "up": "Sure, scrolling up.",
            "top": "Sure, back to the top.",
            "bottom": "Sure, heading to the bottom.",
        }.get(direction, "Sure, scrolling down.")

    @staticmethod
    def _is_meta_commentary(text: str) -> bool:
        """Detect internal third-person LLM reasoning/language analysis that should never be spoken."""
        lower = text.lower().strip()
        if not lower:
            return False
        if re.match(
            r"^(?:the\s+(?:user|prospect|caller|speaker)\b|it\s+(?:looks|seems)\s+like\s+the\s+user)",
            lower,
        ):
            return True
        return bool(
            re.search(
                r"\b(?:"
                r"the\s+user\s+is|the\s+prospect\s+is|"
                r"user\s+is\s+speaking|prospect\s+is\s+speaking|"
                r"speaking\s+(?:tamil|hindi|yoruba|hausa|igbo|pidgin)\s*\(?mixed|"
                r"mixed\s+with\s+english|"
                r"likely\s+asking|seems\s+to\s+be\s+asking|appears\s+to\s+be\s+asking|"
                r"audio\s+transcription\s+(?:is|looks)|"
                r"garbled\s+(?:speech|audio|transcript)"
                r")\b",
                lower,
            )
        )

    def _clean_agent_reply(self, text: str, *, tool_outputs: list[dict[str, Any]]) -> str:
        """Strip third-person meta-commentary so captions always contain crisp direct speech."""
        cleaned = (text or "").strip()
        if not cleaned or self._is_meta_commentary(cleaned):
            if tool_outputs:
                return self._fallback_reply_from_tools(tool_outputs)
            product = str(self.product_map.get("product") or "the product")
            return (
                "Sorry, I didn't quite catch that — could you say that again, "
                f"or tell me which part of {product} you'd like to explore?"
            )
        return cleaned

    @staticmethod
    def _is_deferred_text(text: str) -> bool:
        lower = text.lower().strip()
        if ConversationSession._is_meta_commentary(lower):
            return True
        return any(
            p in lower
            for p in (
                "let me check",
                "first, let me",
                "i haven't",
                "let me find out",
                "checking now",
                "one moment",
                "the prospect is",
                "the user is",
                "i'll check",
                "i will check",
                "for that view",
            )
        )

    def _should_synthesize_tool_reply(
        self, initial_text: str, tool_outputs: list[dict[str, Any]]
    ) -> bool:
        """Detect when tool output needs to be spoken explicitly instead of a generic placeholder."""
        providers = self.llm.config.available_llm_providers()
        if not providers or providers[0] == "mock":
            return False
        lower = initial_text.lower().strip()
        if not lower:
            return True
        deferred = self._is_deferred_text(lower)
        ran_lookup = any(
            o["tool"]
            in {"answer_from_knowledge", "explore_website", "check_availability", "schedule_call"}
            for o in tool_outputs
        )
        ran_dynamic_ui = any(o["tool"] == "freeform_action" for o in tool_outputs)
        failed_action = any(
            isinstance(o.get("result"), dict) and o["result"].get("success") is False
            for o in tool_outputs
        )
        return failed_action or deferred or ran_lookup or (ran_dynamic_ui and not lower)

    async def _synthesize_grounded_reply(
        self,
        *,
        user_text: str,
        initial_text: str,
        tool_outputs: list[dict[str, Any]],
        language: str,
    ) -> str:
        """Turn actual tool execution & knowledge outputs into a direct 1-2 sentence reply."""
        compact = [
            {
                "tool": o["tool"],
                "success": o["result"].get("success") if isinstance(o["result"], dict) else None,
                "blocked": o["result"].get("blocked") if isinstance(o["result"], dict) else None,
                "found": o["result"].get("found") if isinstance(o["result"], dict) else None,
                "answer": o["result"].get("answer") if isinstance(o["result"], dict) else None,
                "message": o["result"].get("message") if isinstance(o["result"], dict) else None,
                "page": o["result"].get("current_page") if isinstance(o["result"], dict) else None,
            }
            for o in tool_outputs
        ]
        synth_prompt = (
            f"Reply directly to the user ('you') in 1-2 short spoken sentences in language '{language}'. "
            "Never refer to the user in third person ('The prospect'). Use ONLY the verified tool "
            "results below to report the exact facts, numbers, and outcome cleanly. If a result has "
            "found=false or no answer covers what was asked, say plainly that you don't know and "
            "offer to bring in a teammate; never add facts that are not in the results."
        )
        try:
            synth = await self.llm.complete_turn(
                system_prompt=synth_prompt,
                messages=[
                    {
                        "role": "user",
                        "content": (
                            f"Prospect asked: {user_text}\n"
                            f"Verified tool outputs: {json.dumps(compact, ensure_ascii=False)}"
                        ),
                    }
                ],
                tools=None,
                tier="fast",  # Haiku: ~0.9 s vs ~2.3 s on Sonnet, and it only rephrases tool results
            )
            if synth.text.strip():
                return self._clean_agent_reply(synth.text.strip(), tool_outputs=tool_outputs)
        except Exception:
            pass
        return self._clean_agent_reply(
            initial_text or self._fallback_reply_from_tools(tool_outputs),
            tool_outputs=tool_outputs,
        )

    def _fallback_reply_from_tools(self, tool_outputs: list[dict[str, Any]]) -> str:
        product = str(self.product_map.get("product") or "Orbit CRM")
        if not tool_outputs:
            return f"Tell me what you'd like to see in {product} and I'll walk you through it."
        answers = [
            str(o["result"]["answer"])
            for o in tool_outputs
            if isinstance(o.get("result"), dict) and o["result"].get("answer")
        ]
        if answers:
            return " ".join(answers)
        first = tool_outputs[0]
        tool_name = str(first.get("tool", ""))
        args = first.get("args", {}) or {}
        res = first.get("result", {})
        if res.get("blocked"):
            return str(
                res.get("message") or "That action is restricted by MetaMate safety guardrails."
            )
        if tool_name == "show_feature":
            feat = find_feature(self.product_map, str(args.get("feature_id") or ""))
            if feat:
                return f"Here's {str(feat.get('name', 'that view')).strip()}."
        if tool_name == "close_dialog":
            return str(res.get("message") or "Closed.")
        if tool_name == "scroll_page":
            if res.get("success") is False and res.get("message"):
                return str(res["message"])
            return self._scroll_ack(str(args.get("direction") or "down"), str(args.get("section") or ""))
        if tool_name == "freeform_action":
            if res.get("message"):
                return str(res["message"])
            return "I've updated the screen for you. Let me know what you'd like to explore next."
        if res.get("message"):
            return str(res["message"])
        return "Done — what would you like me to explain or walk through next?"

    def _system_prompt(self, *, is_ava: bool) -> str:
        """The fixed rules and product knowledge: identical every turn, so prompt-cached."""
        builder = ava_prompt_parts if is_ava else metamate_prompt_parts
        rules, _ = builder(self.product_map)
        return rules

    async def _warm_llm(self) -> None:
        """Open the model connection and write the prompt cache before the prospect's first turn."""
        providers = self.llm.config.available_llm_providers()
        if not providers or providers[0] == "mock":
            return
        try:
            await self.llm.complete_turn(
                system_prompt=self._system_prompt(is_ava=False),
                messages=[{"role": "user", "content": "Connection check. Reply with OK only."}],
                tools=openai_tool_definitions(include_transfer_to_ava=True, tour_controls=False),
                tool_schemas=TOOL_SCHEMAS,
                tier="fast",
                max_tokens=16,
            )
        except Exception as exc:
            logger.debug("LLM warm-up skipped (%s)", type(exc).__name__)

    def stop_tour(self) -> None:
        if self._tour_state in ("running", "paused"):
            self._tour_state = "stopped"
        if self._tour_task is not None:
            self._tour_task.cancel()
            self._tour_task = None

    def _start_tour(self, *, restart: bool = False) -> bool:
        """Start the guided tour; ``restart`` begins again after one that finished or stopped."""
        if self._tour_task is not None and not self._tour_task.done():
            self.state.on_request_only = False
            self._tour_state = "running"
            return True
        if self.product_map.get("blocked_by_bot") or not self._tour_features():
            return False  # nothing the browser can show
        if self._tour_state in ("done", "stopped") and not restart:
            return False
        if self._tour_state in ("done", "stopped", "idle"):
            self._tour_done_ids = set()
            self._tour_current = ""
        self.state.on_request_only = False
        self._tour_state = "running"
        self._tour_hold_until = 0.0
        self._tour_task = asyncio.create_task(self._run_tour())
        self._background_tasks.add(self._tour_task)
        self._tour_task.add_done_callback(self._background_tasks.discard)
        return True

    def _tour_features(self) -> list[dict[str, Any]]:
        """The product's views in map order: safe features that open one page.

        A crawled website page (``walk``) also scrolls through its sections; multi-step
        workflows that click or type are left for the prospect to ask for.
        """
        return [
            f
            for f in self.product_map.get("features") or []
            if f.get("safe") and (len(f.get("steps") or []) == 1 or f.get("walk")) and f.get("tour", True)
        ]

    def _next_tour_feature(self) -> dict[str, Any] | None:
        for feature in self._tour_features():
            if str(feature.get("id", "")) not in self._tour_done_ids:
                return feature
        return None

    def _tour_status_note(self) -> str:
        """One line for the model so it knows whether a tour is under way."""
        if self.state.on_request_only:
            return (
                "Guided tour: held, on every page. Opening a page: acknowledge it in a few words. "
                "A question: answer it directly. Explaining a page: call show_feature with walk "
                "true for that page only. Never continue, bridge back to or offer the tour; call "
                "start_guided_tour only to resume it when asked (from_start true for the "
                "beginning)."
            )
        if self._tour_state in ("running", "paused"):
            feat = find_feature(self.product_map, self._tour_current) if self._tour_current else None
            where = f" (on {feat.get('name')})" if feat else ""
            if self._tour_state == "paused":
                return (
                    f"Guided tour: paused{where}; it resumes after this request or when the "
                    f"user says continue. {_TOUR_TOOLS_HINT}"
                )
            return (
                f"Guided tour: in progress{where}; it resumes by itself after this request. "
                f"Do not re-show pages the tour will cover. {_TOUR_TOOLS_HINT}"
            )
        if self._tour_state == "done":
            return (
                "Guided tour: finished. Call start_guided_tour with from_start true only if "
                "the user asks to see the whole tour again, without asking whether to begin."
            )
        if (
            self.state.active_agent != "metamate"
            or self.product_map.get("blocked_by_bot")
            or not self._tour_features()
        ):
            return ""  # no tour this agent can start
        return (
            "Guided tour: not started. Call start_guided_tour when the user agrees to the "
            "walkthrough or asks for a full demo."
        )

    def _tour_should_stop(self) -> bool:
        return (
            self._tour_state not in ("running", "paused")
            or self.state.active_agent != "metamate"
            or bool(self.state.handoffs)
            or self.state.next_step is not None
        )

    async def _wait_until_quiet(self) -> bool:
        """Wait until the tour may speak: not paused, no turn running, nobody talking."""
        while not self._tour_should_stop():
            now = time.monotonic()
            if (
                self._tour_state == "running"
                and self._turns_running == 0
                and now >= self._quiet_after
                and now >= self._tour_hold_until
            ):
                return True
            await asyncio.sleep(0.25)
        return False

    async def _localize(self, line: str) -> str:
        """The same words in the prospect's language; product names stay in English."""
        providers = self.llm.config.available_llm_providers()
        if self.state.language in _ENGLISH_CODES or not providers or providers[0] == "mock":
            return line
        try:
            out = await self.llm.complete_turn(
                system_prompt=(
                    f"Translate the text into the language with code {self.state.language} for "
                    "speaking aloud. Keep product, page and button names in English. Add nothing. "
                    "Output only the translation."
                ),
                messages=[{"role": "user", "content": line}],
                tools=None,
                tier="fast",
            )
            return out.text.strip() or line
        except Exception as exc:
            logger.warning("Tour translation failed (%s)", type(exc).__name__)
            return line

    async def _tour_line(
        self, feature: dict[str, Any], *, first: bool, last: bool, resuming: bool = False
    ) -> str:
        name = str(feature.get("name", "this view")).strip()
        description = str(feature.get("description", "")).strip().rstrip(".")
        benefit = str(feature.get("benefit", "")).strip()
        lead = f"Back to {name}" if resuming else (f"Let me start with {name}" if first else f"Next up, {name}")
        line = f"{lead}. {description}. {benefit}".strip()
        if last:
            line += (
                f" {_TOUR_CLOSING}"
            )
        return await self._localize(line)

    async def _run_tour(self) -> None:
        """Walk through the product's views one by one, picking up where any interruption left off.

        A view counts as toured only once its line was heard in full: if the prospect cuts in
        (a question, "go to leads", "scroll down"), the tour waits for that to be handled and
        then returns to the view it was on.
        """
        closing_pending = False
        try:
            while True:
                feature = self._next_tour_feature()
                if feature is None:
                    # The last line may still be cut off; then that view is walked again.
                    if time.monotonic() < self._tour_line_ends_at and not self._tour_should_stop():
                        await asyncio.sleep(0.25)
                        continue
                    break
                if not await self._wait_until_quiet():
                    return
                feature = self._next_tour_feature()
                if feature is None:
                    continue
                feat_id = str(feature.get("id", ""))
                resuming = feat_id == self._tour_current
                remaining = [
                    f
                    for f in self._tour_features()
                    if str(f.get("id", "")) not in self._tour_done_ids and f.get("id") != feat_id
                ]
                line = await self._tour_line(
                    feature,
                    first=not self._tour_done_ids and not resuming,
                    last=not remaining,
                    resuming=resuming,
                )
                if not await self._wait_until_quiet():
                    return
                upcoming = self._next_tour_feature()
                if upcoming is None or str(upcoming.get("id", "")) != feat_id:
                    continue  # the plan changed while the line was being prepared
                self._tour_current = feat_id
                # A page walk speaks its own section lines instead of this one, closing line included.
                closing_pending = bool(feature.get("walk")) and not remaining
                started = time.monotonic()
                out = await self.handle_prospect_message(
                    line,
                    record_prospect_turn=False,
                    scripted=LLMResult(
                        text=line,
                        tool_calls=[
                            ToolCallRequest(
                                id=f"tour-{feat_id}",
                                name="show_feature",
                                arguments={"feature_id": feat_id, "walk": True},
                            )
                        ],
                        provider="guided-tour",
                        model="product-map",
                        latency_ms=0.0,
                    ),
                )
                if out.get("cancelled"):
                    continue  # cut off before it was spoken: this view comes again
                self._tour_done_ids.add(feat_id)
                # Roughly when the prospect has heard the whole line (voice starts ~1 s later).
                # A step-synced walkthrough returns only after its lines have played.
                self._tour_line_ends_at = (
                    0.0
                    if out.get("spoken_in_sync")
                    else started + 1.0 + speech_seconds(str(out.get("reply") or line))
                )
            if closing_pending and await self._wait_until_quiet():
                closing = await self._localize(_TOUR_CLOSING)
                await self.handle_prospect_message(
                    closing,
                    record_prospect_turn=False,
                    scripted=LLMResult(
                        text=closing, provider="guided-tour", model="product-map", latency_ms=0.0
                    ),
                )
            if self._tour_state in ("running", "paused"):
                self._tour_state = "done"
        finally:
            if self._tour_task is asyncio.current_task():
                self._tour_task = None

    async def close(self) -> None:
        self.stop_tour()
        for task in list(self._background_tasks):
            task.cancel()
        if self.browser is not None:
            await self.browser.close()
