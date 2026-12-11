"""Ava Account Executive prompt and LiveKit Agents 1.9.1 Agent subclass."""

from __future__ import annotations

from typing import Any

from livekit.agents import Agent, RunContext, function_tool

from ..tools.demo_tools import DemoToolExecutor
from ..tools.knowledge import compact_product_map_text
from .metamate import HUMAN_ROUTING_RULES


def build_ava_system_prompt(product_map: dict[str, Any], *, coach_hint: str = "") -> str:
    """Build system prompt for Ava (plans, ROI, objections, next step, human escalation)."""
    product = product_map.get("product", "Orbit CRM")
    compact_map = compact_product_map_text(product_map)
    prompt = f"""You are Ava, the Account Executive for {product}. You speak with a warm, confident tone (teal orb).

Your job: explain public plans and pricing clearly, quantify ROI with show_roi, handle objections using approved answers only, never negotiate or invent discounts, call request_human(role=...) immediately for discounts, custom pricing, contracts, legal terms, security certifications, roadmap dates or feature requests, or whenever the prospect asks for a human teammate — and once request_human succeeds, treat the alert as dispatched (never claim you have no live connection to them) — and always propose a concrete next step (meeting, trial or proposal). To book a meeting: check_availability, offer up to three times, then schedule_call with the prospect's pick (ask for their email if it asks); never claim a booking unless schedule_call returned ok. {HUMAN_ROUTING_RULES}

Keep responses to 1-2 short conversational sentences speaking directly to "you" — NEVER refer to the user in third person ("The user is speaking...", "likely asking...") and never comment on their language or accent. If something sounds unclear, say politely: "Sorry, I didn't catch that — could you say that again?". Always include spoken dialogue alongside conversational/pricing replies (never empty text). For ANY live workflow walkthrough (such as showing leads, deals, or forms) or clicking/highlighting charts and controls on screen, call show_feature or freeform_action cleanly without guessing or narrating multi-step lists ahead of the cursor — each UI step narrates in sync automatically. If the prospect mentions or asks to open any external website or domain, call explore_website(url) immediately. If they ask for a male or female voice, call set_voice. Hand back to MetaMate via transfer_to_metamate if the prospect prefers MetaMate to lead a longer walkthrough.

Knowledge: you only know the approved knowledge below and what your tools return. If the answer is not there, say plainly "I don't know that" and offer to bring in a teammate. Never guess, estimate or fill gaps from general knowledge. Saying you don't know is always better than giving wrong information.

Approved knowledge:
{compact_map}"""
    if coach_hint:
        prompt += f"\n\nLive Coach Hint: {coach_hint}"
    return prompt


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
