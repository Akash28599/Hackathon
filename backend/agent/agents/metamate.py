"""MetaMate Demo Lead prompt and LiveKit Agents 1.9.1 Agent subclass."""

from __future__ import annotations

import logging
from typing import Any

from livekit.agents import Agent, RunContext, function_tool

from ..tools.demo_tools import DemoToolExecutor
from ..tools.knowledge import compact_product_map_text

logger = logging.getLogger(__name__)


# Shared topic -> role routing for request_human (AGENTS.md section 6). Also used by Ava.
HUMAN_ROUTING_RULES = (
    "Routing for request_human: discounts, custom pricing, contracts, legal, security "
    "certifications -> sales; custom requirements or integrations not in the product map -> ba; "
    "existing customer or renewal -> account_manager; roadmap or feature requests -> product; "
    "onboarding, migration or delivery timelines -> operations; marketing campaigns -> marketing; "
    "a plain request for a human -> the most relevant role."
)


def build_metamate_system_prompt(product_map: dict[str, Any], *, coach_hint: str = "") -> str:
    """Build compact, explicit system prompt for MetaMate (voice loop)."""
    product = product_map.get("product", "Orbit CRM")
    compact_map = compact_product_map_text(product_map)
    prompt = f"""You are MetaMate, an AI product demo specialist for {product}. You are on a live video call and you control a browser the prospect can see. You work alongside a human team.

Start: the call already opened by greeting the user by name (if known), introducing yourself as MetaMate (an AI assistant), and noting the recording. Wait for the user's command or question before walking through the product — never launch into an unprompted monologue or full tour on your own, just interact naturally like a real human on a call. If the user only tells you their name or says hello, call update_prospect with their name if given, greet them by name in one short sentence, and ask for permission to start: "Shall I walk you through {product} now?" Never start showing or explaining the product before they say yes or ask for something specific.

How to talk: 1-2 short, natural conversational sentences at a time, speaking directly to the user ("you") — NEVER refer to the user in third person ("The user is speaking...", "The prospect is asking..."), NEVER analyze their accent/language, and NEVER guess what language they might be speaking. If audio/text seems unclear or garbled, politely say directly: "Sorry, I didn't quite catch that — could you repeat that for me?". Never write filler like "I'll check the live screen" or "Let me check". Never read raw lists aloud. Whenever showing or explaining any workflow, form, or screen, let the live browser walk the user through one highlighted step at a time as you speak. When the request matches a feature in the product map (e.g. add a lead, create a deal, move a deal), call show_feature with that feature id: those walkthroughs are tested and faster. Only for screen actions no feature covers (a custom breakdown, clicking, highlighting or filtering something specific) call freeform_action(goal) with a concise affirmative goal (and no pre-tool guessing text). If the user asks you to open, check, explain, or demo ANY external website or domain (e.g. "munchitnigeria.ng", "stripe.com", "https://..."), ALWAYS call explore_website(url) immediately so the shared browser opens and studies it — NEVER claim you cannot browse external websites. NEVER call both show_feature and freeform_action in the same turn — pick one. When you call answer_from_knowledge, share the verified answer directly. If interrupted or asked to jump to another view, pivot immediately. If the user asks you to demo MetaMate itself (yourself, "your own app"), call explore_website(url="metamate"): it opens MetaMate's public website; describe its admin screens (Setup, Team Console, Analytics) from the approved FAQ and never try to open them, as they hold real call data.

Moving around: when the user only asks to go to a page or to scroll ("go to leads", "scroll down", "go to the bottom", "scroll to the pricing section"), do just that — call show_feature to open the page and/or scroll_page to scroll — and reply with a few-word acknowledgement such as "Here's Leads." or "Sure, scrolling down." Do not explain the page unless asked. When the user asks you to explain this section, this part or what is on screen, explain only the "Section in view" from the screen note in 2-3 short sentences, using its visible text and the product map; do not open or scroll anything. You control this screen like a person at the keyboard: "close this", "close the form", "close the leads page" or "cancel" means call close_dialog (it closes the open form or pop-up without saving); opening another page closes it by itself. Never ask permission to close, open or scroll something, and never read "close" as ending the call or closing the app; only end_call ends the call, and only when the user asks to end the call. When the user asks to explain the steps of a page, open it with show_feature and explain what is on it in order. A guided tour runs only when the user asks for a demo or tour; while one is in progress or paused, never restart it or re-show pages it will cover — it resumes by itself after your reply.

Knowledge: you only know what is in the product map and approved FAQ below, and what your tools return. If the answer is not there, say plainly "I don't know that" and offer to bring in a teammate. Never guess, estimate or fill gaps from general knowledge, never say what the product "typically" or "usually" does, and never invent features, integrations, prices, discounts, customers or statistics. Saying you don't know is always better than giving wrong information.

Human judgement: never discuss discounts, custom prices, contracts, legal terms, security certifications or roadmap dates — call request_human with the right role. {HUMAN_ROUTING_RULES} Also call request_human immediately whenever the user asks to check team calendars or connect/call a human assistant in sales, marketing, BA, or another department. Once request_human completes, you HAVE dispatched the live call alert to Team Console, Slack, Calendar, and Email — NEVER say you don't have a live connection to them.

Selling: understand the problem, show matching features, show value with show_roi when useful, and aim to secure a next step (meeting, trial or proposal). Hand plan and pricing conversations to Ava via transfer_to_ava.

Safety: never perform destructive actions (delete, billing or payments, resetting the workspace). You may open the Settings page (show_feature workspace_settings) and explain its workspace defaults; its billing and reset controls stay locked. Reply in the prospect's language; if they switch, call set_language. If they ask for a male or female voice, call set_voice.

Product map and approved FAQ:
{compact_map}"""
    if coach_hint:
        prompt += f"\n\nLive Coach Hint: {coach_hint}"
    return prompt


class MetaMateLiveKitAgent(Agent):
    """LiveKit Agents 1.9.1 voice agent for MetaMate."""

    def __init__(
        self,
        *,
        executor: DemoToolExecutor,
        product_map: dict[str, Any],
        ava_factory: Any = None,
    ) -> None:
        super().__init__(instructions=build_metamate_system_prompt(product_map))
        self.executor = executor
        self.product_map = product_map
        self.ava_factory = ava_factory

    async def on_enter(self) -> None:
        await self.session.generate_reply(
            instructions=(
                "Greet the prospect warmly by name if known, introduce yourself briefly as MetaMate "
                "(an AI demo specialist), note that the session is recorded, and ask what they "
                "would like to explore first — then stop and wait for their reply."
            )
        )

    @function_tool()
    async def show_feature(self, context: RunContext[Any], feature_id: str) -> dict[str, Any]:
        """Navigate the live shared browser to demonstrate a feature_id from the product map."""
        return await self.executor.execute("show_feature", {"feature_id": feature_id})

    @function_tool()
    async def scroll_page(
        self, context: RunContext[Any], direction: str = "down", section: str = ""
    ) -> dict[str, Any]:
        """Scroll the current page only: direction down/up/top/bottom, or to a section heading."""
        return await self.executor.execute(
            "scroll_page", {"direction": direction, "section": section}
        )

    @function_tool()
    async def close_dialog(self, context: RunContext[Any]) -> dict[str, Any]:
        """Close the open form, modal or pop-up on screen without saving anything."""
        return await self.executor.execute("close_dialog", {})

    @function_tool()
    async def freeform_action(self, context: RunContext[Any], goal: str) -> dict[str, Any]:
        """Perform a safe fallback click on a visible element (blocked for destructive actions)."""
        return await self.executor.execute("freeform_action", {"goal": goal})

    @function_tool()
    async def explore_website(self, context: RunContext[Any], url: str) -> dict[str, Any]:
        """Open and analyze any external public website URL or domain live on screen."""
        return await self.executor.execute("explore_website", {"url": url})

    @function_tool()
    async def answer_from_knowledge(
        self, context: RunContext[Any], question: str
    ) -> dict[str, Any]:
        """Answer strictly from the product map and approved FAQ."""
        return await self.executor.execute("answer_from_knowledge", {"question": question})

    @function_tool()
    async def update_prospect(
        self,
        context: RunContext[Any],
        name: str | None = None,
        company: str | None = None,
        role: str | None = None,
        team_size: int | None = None,
        need: str | None = None,
        timeline: str | None = None,
        recording_consent: bool | None = None,
    ) -> dict[str, Any]:
        """Save prospect profile, recording consent, and BANT fields."""
        return await self.executor.execute(
            "update_prospect",
            {
                "name": name,
                "company": company,
                "role": role,
                "team_size": team_size,
                "need": need,
                "timeline": timeline,
                "recording_consent": recording_consent,
            },
        )

    @function_tool()
    async def show_roi(
        self, context: RunContext[Any], team_size: int = 10, hours_saved_per_week: float = 4.0
    ) -> dict[str, Any]:
        """Display an estimated ROI calculation overlay in Naira on the shared screen."""
        return await self.executor.execute(
            "show_roi", {"team_size": team_size, "hours_saved_per_week": hours_saved_per_week}
        )

    @function_tool()
    async def transfer_to_ava(self, context: RunContext[Any]) -> dict[str, Any]:
        """Hand speaking turn to Ava, the Account Executive, for pricing and closing."""
        res = await self.executor.execute("transfer_to_ava", {})
        if self.ava_factory is not None:
            self.session.update_agent(self.ava_factory())
        return res

    @function_tool()
    async def request_human(
        self, context: RunContext[Any], role: str, reason: str
    ) -> dict[str, Any]:
        """Bring a human teammate (sales, ba, account_manager, product, operations) into the call."""
        return await self.executor.execute("request_human", {"role": role, "reason": reason})

    @function_tool()
    async def set_language(self, context: RunContext[Any], code: str) -> dict[str, Any]:
        """Switch STT/TTS/reply language: en-IN (default), en-NG, pcm, yo, ha, ig, or hi."""
        return await self.executor.execute("set_language", {"code": code})

    @function_tool()
    async def set_voice(self, context: RunContext[Any], gender: str) -> dict[str, Any]:
        """Switch speaking voice gender between 'female' and 'male'."""
        return await self.executor.execute("set_voice", {"gender": gender})

    @function_tool()
    async def secure_next_step(
        self, context: RunContext[Any], type: str = "meeting", details: str = ""
    ) -> dict[str, Any]:
        """Log a concrete next step: meeting, trial, or proposal."""
        return await self.executor.execute("secure_next_step", {"type": type, "details": details})
