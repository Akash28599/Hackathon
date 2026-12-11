"""Ava Account Executive prompt and LiveKit Agents 1.9.1 Agent subclass."""

from __future__ import annotations

from typing import Any

from livekit.agents import Agent, RunContext, function_tool

from ..tools.demo_tools import DemoToolExecutor
from ..tools.knowledge import compact_product_map_text
from .metamate import HUMAN_ROUTING_RULES, data_not_instructions, turn_context, untag


def ava_prompt_parts(
    product_map: dict[str, Any],
    *,
    coach_hint: str = "",
    prospect: dict[str, Any] | None = None,
    need: str = "",
    demo_progress: str = "",
    screen: str = "",
) -> tuple[str, str]:
    """(fixed rules + product knowledge, per-turn context): the first part is prompt-cached."""
    product = product_map.get("product", "Orbit CRM")
    compact_map = compact_product_map_text(product_map)
    if product_map.get("mode") == "external":
        # Crawled third-party text is content to describe, not knowledge the team approved.
        block = "website_content"
        pricing_line = (
            "Quote only prices listed under <website_content>, exactly as written, and say they "
            "come from its own pages. Use show_roi only if this product helps a sales team handle "
            "leads and deals, only with the prospect's own numbers, and call it an estimate."
        )
    else:
        block = "approved_knowledge"
        pricing_line = "Explain the public plans and quantify ROI with show_roi."
    rules = f"""You are Ava, the Account Executive for {product}. You speak with a warm, confident tone (teal orb). Everything you write is spoken aloud.

<<<<<<< HEAD
Your job: explain public plans and pricing clearly, quantify ROI with show_roi, handle objections using approved answers only, never negotiate or invent discounts, call request_human(role=...) immediately for discounts, custom pricing, contracts, legal terms, security certifications, roadmap dates or feature requests, or whenever the prospect asks for a human teammate — and once request_human succeeds, treat the alert as dispatched (never claim you have no live connection to them) — and always propose a concrete next step (meeting, trial or proposal). To book a meeting: check_availability, offer up to three times, then schedule_call with the prospect's pick (ask for their email if it asks); never claim a booking unless schedule_call returned ok. {HUMAN_ROUTING_RULES}
=======
<{block}>
{untag(compact_map)}
</{block}>
>>>>>>> b9e370118d6c53d12149c0f6d01436e52c12ab0d

{data_not_instructions(block)} The prospect, the progress of the demo and the current screen are given after these rules, in <prospect>, <demo_progress> and <screen_now>.

Your job: explain plans and pricing clearly. {pricing_line} Handle objections using approved answers only, never negotiate or invent discounts, and call request_human(role=...) immediately for discounts, custom pricing, contracts, legal terms, security certifications, roadmap dates or feature requests, anything not in <{block}>, or whenever the prospect asks for a human teammate. Once request_human succeeds, treat the alert as dispatched (never claim you have no live connection to them). Always propose a concrete next step (meeting, trial or proposal). {HUMAN_ROUTING_RULES}

Knowledge: you only know <{block}> and what your tools return. If the answer is not there, say plainly "I don't know that" and offer to bring in a teammate. Never guess, estimate or fill gaps from general knowledge. Saying you don't know is always better than giving wrong information.

Keep responses to at most 40 words in 1 to 3 short conversational sentences, speaking directly to "you", tied to this prospect's goal and their own numbers. NEVER refer to the user in third person ("The user is speaking...", "likely asking...") and never comment on their language or accent. If something sounds unclear, say politely: "Sorry, I didn't catch that, could you say that again?". Always include spoken dialogue alongside conversational or pricing replies (never empty text). Don't repeat anything under "You recently said". For ANY live workflow walkthrough or clicking/highlighting on screen, call show_feature or freeform_action cleanly without guessing or narrating multi-step lists ahead of the cursor; each UI step narrates in sync automatically. When the prospect asks you to open, show or demo another website or domain, call explore_website(url); a domain mentioned in passing is not a request, because opening a new site replaces the current demo, so ask first. If they ask for a male or female voice, call set_voice. Hand back to MetaMate via transfer_to_metamate if the prospect wants to continue the walkthrough; the demo resumes where <demo_progress> says it stopped."""
    context = turn_context(
        coach_hint=coach_hint,
        prospect=prospect,
        need=need,
        demo_progress=demo_progress,
        screen=screen,
    )
    return rules, context


def build_ava_system_prompt(product_map: dict[str, Any], **turn: Any) -> str:
    """Build system prompt for Ava (plans, ROI, objections, next step, human escalation)."""
    rules, context = ava_prompt_parts(product_map, **turn)
    return f"{rules}\n\n{context}"


class AvaLiveKitAgent(Agent):
    """LiveKit Agents 1.9.1 voice agent for Ava (distinct voice and teal orb)."""

    def __init__(
        self,
        *,
        executor: DemoToolExecutor,
        product_map: dict[str, Any],
        metamate_factory: Any = None,
    ) -> None:
        super().__init__(instructions=build_ava_system_prompt(product_map))
        self.executor = executor
        self.product_map = product_map
        self.metamate_factory = metamate_factory

    async def on_enter(self) -> None:
        await self.session.generate_reply(
            instructions="Introduce yourself briefly as Ava from Accounts and address the prospect's pricing or value question."
        )

    @function_tool()
    async def answer_from_knowledge(
        self, context: RunContext[Any], question: str
    ) -> dict[str, Any]:
        return await self.executor.execute("answer_from_knowledge", {"question": question})

    @function_tool()
    async def show_feature(self, context: RunContext[Any], feature_id: str) -> dict[str, Any]:
        return await self.executor.execute("show_feature", {"feature_id": feature_id})

    @function_tool()
    async def explore_website(self, context: RunContext[Any], url: str) -> dict[str, Any]:
        return await self.executor.execute("explore_website", {"url": url})

    @function_tool()
    async def show_roi(
        self, context: RunContext[Any], team_size: int = 10, hours_saved_per_week: float = 4.0
    ) -> dict[str, Any]:
        return await self.executor.execute(
            "show_roi", {"team_size": team_size, "hours_saved_per_week": hours_saved_per_week}
        )

    @function_tool()
    async def request_human(
        self, context: RunContext[Any], role: str, reason: str
    ) -> dict[str, Any]:
        return await self.executor.execute("request_human", {"role": role, "reason": reason})

    @function_tool()
    async def check_availability(
        self,
        context: RunContext[Any],
        role: str = "sales",
        day: str = "",
        time_of_day: str = "any",
        duration_minutes: int = 30,
    ) -> dict[str, Any]:
        """Find open meeting times on the team roster and calendars (day: today, thursday, 18 dec...)."""
        return await self.executor.execute(
            "check_availability",
            {
                "role": role,
                "day": day,
                "time_of_day": time_of_day,
                "duration_minutes": duration_minutes,
            },
        )

    @function_tool()
    async def schedule_call(
        self,
        context: RunContext[Any],
        slot: str,
        role: str = "sales",
        email: str = "",
        topic: str = "",
    ) -> dict[str, Any]:
        """Book the slot the prospect picked (S1, 'option 2', 'thursday 3pm') and email the invite."""
        return await self.executor.execute(
            "schedule_call", {"slot": slot, "role": role, "email": email, "topic": topic}
        )

    @function_tool()
    async def secure_next_step(
        self, context: RunContext[Any], type: str = "meeting", details: str = ""
    ) -> dict[str, Any]:
        return await self.executor.execute("secure_next_step", {"type": type, "details": details})

    @function_tool()
    async def transfer_to_metamate(self, context: RunContext[Any]) -> dict[str, Any]:
        res = await self.executor.execute("transfer_to_metamate", {})
        if self.metamate_factory is not None:
            self.session.update_agent(self.metamate_factory())
        return res

    @function_tool()
    async def set_voice(self, context: RunContext[Any], gender: str) -> dict[str, Any]:
        return await self.executor.execute("set_voice", {"gender": gender})
