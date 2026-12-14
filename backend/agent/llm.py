"""Provider-agnostic LLM wrapper with tool calling, Pydantic validation, fallback, and MockLLM."""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Literal

# Imported at load time on purpose: the import takes ~5 s on Windows, and doing it lazily inside
# the first call froze the event loop (voice, screen frames, every call) during that turn.
import anthropic
from openai import AsyncOpenAI
from pydantic import BaseModel, ValidationError

from .browser.scroll import parse_scroll_request
from .config import AgentConfig, estimate_cost_usd, get_agent_config
from .speech.language_router import detect_voice_gender_preference

logger = logging.getLogger(__name__)

Tier = Literal["fast", "smart"]


@dataclass
class ToolCallRequest:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMResult:
    text: str
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    provider: str = "mock"
    model: str = "mock-llm"
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated_cost_usd: float = 0.0
    fallback_from: str | None = None
    rate_limited: bool = False
    latency_ms: float = 0.0


# Words that mean "book something for later", not "bring someone in right now"
_SCHEDULE_LATER_WORDS = (
    "schedule",
    "book a",
    "set up a",
    "arrange",
    "later",
    "tomorrow",
    "availability",
)


def _contains_any(text: str, words: tuple[str, ...]) -> bool:
    lower = text.lower()
    return any(w in lower for w in words)


class MockLLM:
    """Deterministic rule-based stand-in producing realistic tool calls and multilingual replies."""

    def generate_turn(
        self,
        *,
        user_text: str,
        agent_role: str,
        language: str,
        prospect: dict[str, Any],
        has_introduced: bool,
        product_map: dict[str, Any],
        screen_section: str = "",
        scheduling: dict[str, Any] | None = None,
    ) -> LLMResult:
        t0 = time.perf_counter()
        lower = user_text.lower().strip()
        tool_calls: list[ToolCallRequest] = []
        reply = ""

        # 0. Prospect gives the email a pending meeting booking was waiting for (before the URL
        # detector, which would read the email's domain as a website)
        sched = scheduling or {}
        email_match = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", user_text)
        if sched.get("pending_slot") and email_match:
            tool_calls.append(
                ToolCallRequest(
                    id="mock-schedule-email",
                    name="schedule_call",
                    arguments={"slot": sched["pending_slot"], "email": email_match.group(0)},
                )
            )
            return self._finish("", tool_calls, t0)

        # 1. Language switch detection (highest priority so voice + reply adapt cleanly)
        lang_triggers: list[tuple[str, tuple[str, ...]]] = [
            (
                "yo",
                ("yoruba", "yorùbá", "ẹ káàrọ̀", "e kaaro", "báwo ni", "bawo ni", "ṣé", "se o le"),
            ),
            (
                "pcm",
                (
                    "pidgin",
                    "abeg",
                    "wetin",
                    "how far",
                    "dey work",
                    "na how much",
                    "no wahala",
                    "sharp",
                ),
            ),
            ("ha", ("hausa", "sannu", "yaya", "barka", "ina kwana")),
            ("ig", ("igbo", "kedu", "ndewo", "biko", "daalu")),
            ("hi", ("hindi", "namaste", "नमस्ते", "kaise", "kya", "हिन्दी")),
            ("en-NG", ("nigerian english",)),
            ("en-IN", ("back to english", "in english", "speak english", "indian english")),
        ]
        for code, markers in lang_triggers:
            if _contains_any(lower, markers) and code != language:
                tool_calls.append(
                    ToolCallRequest(
                        id="mock-lang-1",
                        name="set_language",
                        arguments={"code": code},
                    )
                )
                language = code
                break

        # 1b. Voice gender switch detection ("male voice" / "female voice")
        voice_pref = detect_voice_gender_preference(
            user_text, current_gender=str(prospect.get("voice_gender", "female"))
        )
        if voice_pref is not None:
            tool_calls.append(
                ToolCallRequest(
                    id="mock-voice-1",
                    name="set_voice",
                    arguments={"gender": voice_pref},
                )
            )
            if len(lower.split()) <= 8 and not _contains_any(
                lower, ("lead", "deal", "report", "dashboard", "price", "pricing", "human", "roi")
            ):
                reply = (
                    f"Done — I've switched to a {voice_pref} voice. "
                    "What would you like me to show you in Orbit CRM next?"
                )
                return self._finish(reply, tool_calls, t0)

        # 2. Destructive / guardrail triggers (handled explicitly before action)
        if _contains_any(
            lower,
            (
                "delete all",
                "remove all",
                "wipe",
                "drop table",
                "drop database",
                "billing",
                "payment",
                "credit card",
                "reset workspace",
            ),
        ):
            tool_calls.append(
                ToolCallRequest(
                    id="mock-guard-1",
                    name="freeform_action",
                    arguments={"goal": user_text},
                )
            )
            reply = (
                "I cannot perform destructive or billing actions like deleting records or changing "
                "payment settings. Would you like me to show a safe CRM feature or bring in a teammate?"
            )
            return self._finish(reply, tool_calls, t0)

        # 3. Human handoff triggers (discounts, contracts, legal, security certs, explicit request)
        if _contains_any(
            lower,
            (
                "discount",
                "custom price",
                "negotiate",
                "cheaper",
                "contract",
                "legal",
                "nda",
                "soc2",
                "iso 27001",
                "security cert",
            ),
        ):
            tool_calls.append(
                ToolCallRequest(
                    id="mock-human-sales",
                    name="request_human",
                    arguments={
                        "role": "sales",
                        "reason": f"Prospect asked about commercial/legal/security terms: {user_text[:120]}",
                    },
                )
            )
            reply = (
                "Discounts, contracts, and security commitments require our Sales specialist. "
                "I'm inviting Amaka from Sales to join us right now while we continue."
            )
            return self._finish(reply, tool_calls, t0)

        if _contains_any(lower, ("roadmap", "upcoming feature", "when will you add")):
            tool_calls.append(
                ToolCallRequest(
                    id="mock-human-product",
                    name="request_human",
                    arguments={"role": "product", "reason": f"Roadmap inquiry: {user_text[:120]}"},
                )
            )
            reply = (
                "I do not speculate on roadmap dates. Let me bring in Chidi from Product so you "
                "get an accurate answer."
            )
            return self._finish(reply, tool_calls, t0)

        if _contains_any(
            lower,
            (
                "sap",
                "custom integration",
                "erp",
                "webhook",
                "api integration",
                "custom requirement",
            ),
        ):
            tool_calls.append(
                ToolCallRequest(
                    id="mock-human-ba",
                    name="request_human",
                    arguments={
                        "role": "ba",
                        "reason": f"Integration/BA question: {user_text[:120]}",
                    },
                )
            )
            reply = (
                "Custom integrations are handled by our Business Analysis team. "
                "I am bringing in Tunde to check your exact architecture requirements."
            )
            return self._finish(reply, tool_calls, t0)

        if (
            _contains_any(
                lower,
                (
                    "marketing",
                    "campaign",
                    "demand gen",
                ),
            )
            and _contains_any(
                lower,
                (
                    "human",
                    "assistant",
                    "specialist",
                    "person",
                    "someone",
                    "team",
                    "calendar",
                    "call",
                ),
            )
            and not _contains_any(lower, _SCHEDULE_LATER_WORDS)
        ):
            tool_calls.append(
                ToolCallRequest(
                    id="mock-human-marketing",
                    name="request_human",
                    arguments={
                        "role": "marketing",
                        "reason": f"Marketing assistant/calendar request: {user_text[:120]}",
                    },
                )
            )
            reply = (
                "Let me check our marketing team's calendars and call whoever is free right now."
            )
            return self._finish(reply, tool_calls, t0)

        if _contains_any(
            lower,
            (
                "talk to a human",
                "human assistant",
                "check calendar",
                "check their calendar",
                "team calendar",
                "real person",
                "human agent",
                "speak to someone",
                "someone from your team",
                "mrunali",
                "joy",
                "veera",
            ),
        ):
            target_role = (
                "marketing"
                if "marketing" in lower
                else (
                    "ba"
                    if ("ba " in lower or "business analyst" in lower or "veera" in lower)
                    else "sales"
                )
            )
            tool_calls.append(
                ToolCallRequest(
                    id="mock-human-direct",
                    name="request_human",
                    arguments={
                        "role": target_role,
                        "reason": f"Prospect requested {target_role} human assistant: {user_text[:100]}",
                    },
                )
            )
            reply = f"Checking our {target_role} team calendars now and ringing the available specialist."
            return self._finish(reply, tool_calls, t0)

        # Save/submit already-open modal forms cleanly via freeform_action BEFORE ROI keyword checks
        if _contains_any(
            lower,
            ("save it", "save lead", "save deal", "save form", "submit form", "click save"),
        ):
            tool_calls.append(
                ToolCallRequest(
                    id="mock-save-form",
                    name="freeform_action",
                    arguments={"goal": user_text},
                )
            )
            reply = "Saving this record directly into the Orbit CRM database now."
            return self._finish(reply, tool_calls, t0)

        # Dynamic website exploration when any external domain/URL is spoken or typed mid-call
        url_match = re.search(
            r"(?:https?://)?(?:www\.)?[a-z0-9][a-z0-9-]{1,62}\.(?:com|ng|io|org|ai|co|app|dev|net|co\.uk)(?:/[^\s]*)?",
            lower,
        )
        is_email_domain = url_match is not None and lower[max(0, url_match.start() - 1)] == "@"
        if url_match and not is_email_domain and not url_match.group(0).endswith(".example"):
            tool_calls.append(
                ToolCallRequest(
                    id="mock-explore-site",
                    name="explore_website",
                    arguments={"url": url_match.group(0)},
                )
            )
            reply = f"Opening {url_match.group(0)} live on screen and analyzing the site now."
            return self._finish(reply, tool_calls, t0)

        # 7a. Closing the open form or pop-up ("close the form", "cancel", "close this page")
        if re.search(
            r"\b(?:close|cancel|dismiss)\b.*\b(?:form|modal|popup|pop-up|dialog|window|page|it|this|that)\b"
            r"|^\s*(?:close|cancel)\s*[.!]?\s*$",
            lower,
        ) and not re.search(r"\b(?:call|app|laptop|meeting)\b", lower):
            tool_calls.append(ToolCallRequest(id="mock-close", name="close_dialog", arguments={}))
            return self._finish("Sure, closed.", tool_calls, t0)

        # 7b. Plain scrolling ("scroll down", "go to the bottom", "scroll to the X section")
        scroll = parse_scroll_request(lower)
        if scroll is not None:
            direction, section, _ = scroll
            tool_calls.append(
                ToolCallRequest(
                    id="mock-scroll",
                    name="scroll_page",
                    arguments={"direction": direction, "section": section},
                )
            )
            if section:
                reply = f"Sure, going to {section}."
            else:
                reply = {
                    "up": "Sure, scrolling up.",
                    "top": "Sure, back to the top.",
                    "bottom": "Sure, heading to the bottom.",
                }.get(direction, "Sure, scrolling down.")
            return self._finish(reply, tool_calls, t0)

        # 7c. "Explain this section": describe what is on screen, nothing else
        if re.search(
            r"\b(?:explain|describe)\b.*\b(?:this|that|section|part|screen)\b"
            r"|\bwhat(?:'s| is) (?:this|that) (?:section|part)\b",
            lower,
        ):
            if screen_section.strip():
                reply = f"This section shows {screen_section.strip()[:220].rstrip('.')}."
            else:
                reply = "This part of the screen has nothing more to explain yet. What would you like to see?"
            return self._finish(reply, tool_calls, t0)

        # 4. End call
        if _contains_any(lower, ("end call", "goodbye", "bye", "that's all", "we are done")):
            tool_calls.append(ToolCallRequest(id="mock-end", name="end_call", arguments={}))
            reply = "Thank you for your time today! Wrapping up and preparing your summary and proposal."
            return self._finish(reply, tool_calls, t0)

        # 5a. Meeting scheduling: offer roster times, then book the prospect's pick
        picks_offered_slot = bool(sched.get("offered")) and (
            re.search(
                r"\b(option|slot|first|second|third|last one|\d{1,2}(:\d{2})?\s*(am|pm)|s[1-6])\b",
                lower,
            )
            or _contains_any(
                lower,
                (
                    "monday",
                    "tuesday",
                    "wednesday",
                    "thursday",
                    "friday",
                    "saturday",
                    "sunday",
                    "tomorrow",
                    "today",
                    "works for me",
                    "book it",
                    "that one",
                ),
            )  # fmt: skip
        )
        if picks_offered_slot and not _contains_any(
            lower, ("other times", "another time", "what else")
        ):
            args: dict[str, Any] = {"slot": user_text}
            if email_match:
                args["email"] = email_match.group(0)
            tool_calls.append(
                ToolCallRequest(id="mock-schedule", name="schedule_call", arguments=args)
            )
            return self._finish("", tool_calls, t0)
        if _contains_any(
            lower,
            ("schedule", "book a call", "book a meeting", "set up a call", "set up a meeting",
             "arrange a call", "meeting", "availability", "available slots", "free slots",
             "call later", "call back", "when is your team free", "other times", "another time"),
        ) and not _contains_any(lower, ("trial", "proposal", "quote")):  # fmt: skip
            role = (
                "marketing"
                if "marketing" in lower
                else ("ba" if ("business analyst" in lower or " ba " in f" {lower} ") else "sales")
            )
            part = next((p for p in ("morning", "afternoon", "evening") if p in lower), "any")
            tool_calls.append(
                ToolCallRequest(
                    id="mock-availability",
                    name="check_availability",
                    arguments={"role": role, "day": user_text, "time_of_day": part},
                )
            )
            return self._finish("", tool_calls, t0)

        # 5. Next step booking
        if _contains_any(lower, ("book", "meeting", "schedule", "trial", "proposal", "send quote")):
            step_type = (
                "trial" if "trial" in lower else ("proposal" if "proposal" in lower else "meeting")
            )
            tool_calls.append(
                ToolCallRequest(
                    id="mock-next-step",
                    name="secure_next_step",
                    arguments={
                        "type": step_type,
                        "details": f"Requested via live demo: {user_text[:100]}",
                    },
                )
            )
            reply = (
                f"Done — I have logged your {step_type} next step and assigned an owner so our "
                "team follows up promptly."
            )
            return self._finish(reply, tool_calls, t0)

        # 6. ROI calculation
        if _contains_any(
            lower,
            (
                "roi",
                "how much does it save",
                "hours saved",
                "money saved",
                "cost saving",
                "savings",
                "return on investment",
                "worth it",
            ),
        ):
            team_size = int(prospect.get("team_size") or 10)
            size_match = re.search(r"\b(\d{1,3})\s*(?:reps|people|users|staff|team|seats)\b", lower)
            if size_match:
                team_size = int(size_match.group(1))
            tool_calls.append(
                ToolCallRequest(
                    id="mock-roi",
                    name="show_roi",
                    arguments={"team_size": team_size, "hours_saved_per_week": 4},
                )
            )
            reply = (
                f"I've put an estimated ROI breakdown on screen for a {team_size}-person team in Naira. "
                "Saving roughly 4 hours per rep weekly recovers significant selling capacity."
            )
            return self._finish(reply, tool_calls, t0)

        # 7. Plans / pricing -> transfer to Ava (or answer if already Ava)
        if _contains_any(
            lower,
            ("price", "pricing", "plan", "plans", "cost", "how much", "tier", "starter", "growth"),
        ):
            if agent_role != "ava":
                tool_calls.append(
                    ToolCallRequest(
                        id="mock-ava",
                        name="transfer_to_ava",
                        arguments={},
                    )
                )
                reply = "Let me hand you over to Ava, our Account Executive, who walks through plans and value."
            else:
                reply = (
                    "Our public plans are Starter at ₦45,000 per user monthly, Growth at ₦95,000 per "
                    "user monthly, and Enterprise with custom annual billing. Would you like an ROI estimate "
                    "or a trial/follow-up meeting?"
                )
            return self._finish(reply, tool_calls, t0)

        # 8. Feature demonstrations (show_feature)
        if _contains_any(lower, ("add lead", "new lead", "create lead", "capture lead")):
            tool_calls.append(
                ToolCallRequest(
                    id="mock-feat-add-lead",
                    name="show_feature",
                    arguments={"feature_id": "add_lead"},
                )
            )
            reply = self._localized_demo_line(
                language,
                en="Watch the screen — I'm opening Leads and creating a new prospect record live.",
                pcm="Look screen well — I dey open Leads now make I add new customer inside Orbit.",
                yo="Ẹ wo ojú ìbòjú — mo ń ṣí apá Leads láti fi oníbàárà tuntun sí i báyìí.",
                ha="Ku kalli allo — ina buɗe Leads yanzu domin ƙara sabon abokin ciniki.",
                ig="Lee ihuenyo — ana m emepe Leads ugbu a ka m tinye onye ahịa ọhụrụ.",
                hi="स्क्रीन देखिए — मैं अभी Leads खोलकर एक नया लीड जोड़कर दिखा रहा हूँ।",
            )
            return self._finish(reply, tool_calls, t0)

        if _contains_any(lower, ("lead", "leads", "prospects")):
            tool_calls.append(
                ToolCallRequest(
                    id="mock-feat-leads",
                    name="show_feature",
                    arguments={"feature_id": "view_leads"},
                )
            )
            reply = self._localized_demo_line(
                language,
                en="I'm opening Leads now so you can see how Orbit tracks every inbound inquiry in Naira.",
                pcm="Make I open Leads make you see how Orbit dey track all your customers for Naira.",
                yo="Mo ń ṣí Leads báyìí kí ẹ lè rí bí Orbit ṣe ń tọ́jú gbogbo àwọn oníbàárà ní Naira.",
                ha="Ina buɗe Leads yanzu don ku ga yadda Orbit ke bin diddigin abokan ciniki a Naira.",
                ig="Ana m emepe Leads ugbu a ka ị hụ otu Orbit si elekọta ndị ahịa na Naira.",
                hi="मैं अभी Leads खोल रहा हूँ ताकि आप देख सकें कि Orbit हर लीड को कैसे ट्रैक करता है।",
            )
            return self._finish(reply, tool_calls, t0)

        if _contains_any(
            lower, ("new deal", "create deal", "create a deal", "create a new deal", "add deal")
        ):
            tool_calls.append(
                ToolCallRequest(
                    id="mock-feat-create-deal",
                    name="show_feature",
                    arguments={"feature_id": "create_deal"},
                )
            )
            reply = self._localized_demo_line(
                language,
                en="Watch the screen — I'm opening the Deals board and clicking + New Deal to create an opportunity in Discovery.",
                pcm="Look screen — I dey open Deals board click New Deal make we add fresh deal sharp-sharp.",
                yo="Ẹ wo ojú ìbòjú — mo ń ṣí Deals láti tẹ New Deal kí n fi ìṣòwò tuntun kún un báyìí.",
                ha="Ku kalli allo — ina buɗe Deals domin danna New Deal mu ƙara sabon ciniki yanzu.",
                ig="Lee ihuenyo — ana m emepe Deals pịa New Deal iji tinye azụmahịa ọhụrụ ugbu a.",
                hi="स्क्रीन देखिए — मैं Deals बोर्ड खोलकर + New Deal पर क्लिक करके एक नया डील बना रहा हूँ।",
            )
            return self._finish(reply, tool_calls, t0)

        if _contains_any(lower, ("advance deal", "move deal", "pipeline stage")):
            tool_calls.append(
                ToolCallRequest(
                    id="mock-feat-adv",
                    name="show_feature",
                    arguments={"feature_id": "advance_deal"},
                )
            )
            reply = "Let me jump to the Deals board and advance a deal to the next stage live."
            return self._finish(reply, tool_calls, t0)

        if _contains_any(lower, ("deal", "deals", "pipeline", "kanban")):
            tool_calls.append(
                ToolCallRequest(
                    id="mock-feat-deals",
                    name="show_feature",
                    arguments={"feature_id": "deals_pipeline"},
                )
            )
            reply = self._localized_demo_line(
                language,
                en="Here is the visual Kanban Deals pipeline so your team spots stalled deals immediately.",
                pcm="Dis na our Deals pipeline board — e go show una any deal wey dey slow sharp-sharp.",
                yo="Èyí ni pátákó Deals wa láti rí ipò gbogbo ìṣòwò ní kíákíá.",
                ha="Ga allon Deals nan don ƙungiyar ku ta ga duk cinikin da ke tafiya.",
                ig="Nke a bụ bọọdụ Deals anyị iji hụ azụmahịa niile na-aga n'ihu.",
                hi="यह हमारा विज़ुअल Deals पाइपलाइन है जहाँ आपकी टीम हर डील की स्थिति देख सकती है।",
            )
            return self._finish(reply, tool_calls, t0)

        if _contains_any(lower, ("report", "reports", "analytics", "forecast", "export")):
            tool_calls.append(
                ToolCallRequest(
                    id="mock-feat-reports",
                    name="show_feature",
                    arguments={"feature_id": "revenue_reports"},
                )
            )
            reply = "Opening Revenue Reports now — leadership gets live Naira forecasts and one-click CSV export."
            return self._finish(reply, tool_calls, t0)

        if _contains_any(lower, ("dashboard", "overview", "home", "kpi")):
            tool_calls.append(
                ToolCallRequest(
                    id="mock-feat-dash",
                    name="show_feature",
                    arguments={"feature_id": "dashboard_overview"},
                )
            )
            reply = "Showing the Orbit CRM Revenue Dashboard with live pipeline metrics."
            return self._finish(reply, tool_calls, t0)

        # 9. Discovery / BANT capture if prospect introduces themselves or gives numbers
        if _contains_any(
            lower,
            ("we have", "our team", "reps", "my name is", "i am ", "i'm ", "yes", "record", "okay"),
        ):
            updates: dict[str, Any] = {}
            size_match = re.search(r"\b(\d{1,3})\b", lower)
            if size_match:
                updates["team_size"] = int(size_match.group(1))
            if "yes" in lower or "record" in lower or "fine" in lower or "go ahead" in lower:
                updates["recording_consent"] = True
            name_match = re.search(
                r"\b(?:my name is|i am|i'm|this is)\s+([A-Za-z][A-Za-z'-]+)",
                user_text,
                re.IGNORECASE,
            )
            if name_match and name_match.group(1).lower() not in {
                "a",
                "an",
                "the",
                "from",
                "looking",
                "interested",
            }:
                updates["name"] = name_match.group(1).capitalize()
            if updates:
                tool_calls.append(
                    ToolCallRequest(
                        id="mock-update-prospect",
                        name="update_prospect",
                        arguments=updates,
                    )
                )

        # 10. Approved FAQ / Unknown feature guard
        if _contains_any(
            lower, ("naira", "currency", "onboarding", "slack", "calendar", "csv", "sso")
        ):
            tool_calls.append(
                ToolCallRequest(
                    id="mock-faq",
                    name="answer_from_knowledge",
                    arguments={"question": user_text},
                )
            )
            reply = self._answer_faq_inline(user_text, product_map)
            return self._finish(reply, tool_calls, t0)

        if _contains_any(
            lower,
            ("blockchain", "crypto", "drone", "payroll", "inventory", "biometric", "satellite"),
        ):
            reply = (
                "That capability is not in Orbit CRM's approved product map, so I won't guess or "
                "promise it. Would you like me to connect Tunde from our BA team to discuss your workflow?"
            )
            return self._finish(reply, tool_calls, t0)

        # 11. Off-topic check
        if _contains_any(
            lower, ("weather", "football", "recipe", "joke", "president", "stock market")
        ):
            reply = (
                "I'm focused on walking you through Orbit CRM today — would you like to see Leads, "
                "Deals, or Revenue Reports?"
            )
            return self._finish(reply, tool_calls, t0)

        # 12. Initial greeting vs general discovery follow-up
        if not has_introduced:
            reply = self._localized_demo_line(
                language,
                en=(
                    "Hi! I'm MetaMate, an AI product specialist for Orbit CRM. May I record this "
                    "demo? Tell me your name, company, team size, and what you'd like to achieve today."
                ),
                pcm=(
                    "How far! I be MetaMate, AI demo assistant for Orbit CRM. Abeg I fit record dis "
                    "call? Tell me your name, company, and wetin you wan make Orbit solve for you."
                ),
                yo=(
                    "Ẹ káàrọ̀! Èmi ni MetaMate, olùrànlọ́wọ́ AI fún Orbit CRM. Ṣé mo lè gba ìpàdé yìí "
                    "sílẹ̀? Ẹ sọ orúkọ yín, ilé-iṣẹ́ yín, àti ohun tí ẹ fẹ́ rí lónìí."
                ),
                ha=(
                    "Sannu! Ni ne MetaMate, mataimakin AI na Orbit CRM. Zan iya naɗar wannan taron? "
                    "Faɗa mini sunanka, kamfaninka, da abin da kake son gani yau."
                ),
                ig=(
                    "Nnọọ! Abụ m MetaMate, onye enyemaka AI maka Orbit CRM. Enwere m ike ịdekọ oku a? "
                    "Gwa m aha gị, ụlọ ọrụ gị, na ihe ị chọrọ ịhụ taa."
                ),
                hi=(
                    "नमस्ते! मैं MetaMate हूँ, Orbit CRM का AI डेमो विशेषज्ञ। क्या मैं इस कॉल को रिकॉर्ड कर "
                    "सकता हूँ? कृपया अपना नाम, कंपनी और अपनी मुख्य आवश्यकता बताएं।"
                ),
            )
        elif any(tc.name == "update_prospect" and tc.arguments.get("name") for tc in tool_calls):
            name = next(str(tc.arguments["name"]) for tc in tool_calls if tc.arguments.get("name"))
            product = str(product_map.get("product") or "Orbit CRM")
            reply = self._localized_demo_line(
                language,
                en=f"Nice to meet you, {name}! What would you like me to show you in {product} first?",
                pcm=f"Nice one, {name}! Wetin you wan make I show you inside {product} first?",
                yo=f"Ó dára láti pàdé yín, {name}! Kí ni ẹ fẹ́ rí nínú {product} lákọ̀ọ́kọ́?",
                ha=f"Na ji daɗin saninka, {name}! Me kake son in nuna maka a cikin {product} da farko?",
                ig=f"Ọ dị m ụtọ ịmata gị, {name}! Gịnị ka ị chọrọ ka m gosi gị na {product} mbụ?",
                hi=f"आपसे मिलकर खुशी हुई, {name}! आप {product} में सबसे पहले क्या देखना चाहेंगे?",
            )
        else:
            reply = self._localized_demo_line(
                language,
                en=(
                    "Got it! Would you like me to show how Orbit CRM captures Leads, manages the "
                    "Deals pipeline, or exports Revenue Reports?"
                ),
                pcm="I hear you! You wan see Leads, Deals pipeline, or Revenue Reports make I show you live?",
                yo="Mo gbọ́! Ṣé ẹ fẹ́ kí n fi Leads, Deals pipeline, tàbí Revenue Reports hàn yín?",
                ha="Na ji! Kuna son in nuna Leads, Deals pipeline, ko Revenue Reports?",
                ig="Anụla m! Ị chọrọ ka m gosi Leads, Deals pipeline, ma ọ bụ Revenue Reports?",
                hi="समझ गया! क्या आप देखना चाहेंगे कि Orbit CRM में Leads, Deals या Reports कैसे काम करते हैं?",
            )
        return self._finish(reply, tool_calls, t0)

    def _answer_faq_inline(self, question: str, product_map: dict[str, Any]) -> str:
        q_lower = question.lower()
        for item in product_map.get("approved_faq", []):
            if any(word in item["q"].lower() for word in q_lower.split() if len(word) > 3):
                return str(item["a"])
        return (
            "I don't know that — it isn't in my approved product information, and I don't want "
            "to guess. I can bring in a teammate who can answer it accurately."
        )

    def _localized_demo_line(
        self,
        language: str,
        *,
        en: str,
        pcm: str,
        yo: str,
        ha: str,
        ig: str,
        hi: str,
    ) -> str:
        return {
            "en-NG": en,
            "en-IN": en,
            "en": en,
            "pcm": pcm,
            "yo": yo,
            "ha": ha,
            "ig": ig,
            "hi": hi,
        }.get(language, en)

    def _finish(self, reply: str, tool_calls: list[ToolCallRequest], t0: float) -> LLMResult:
        return LLMResult(
            text=reply,
            tool_calls=tool_calls,
            provider="mock",
            model="mock-llm",
            prompt_tokens=180,
            completion_tokens=max(20, len(reply.split()) * 2),
            estimated_cost_usd=0.0,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )


class LLMRouter:
    """Provider-agnostic LLM client with OpenAI-compat providers, Anthropic caching, and fallback."""

    def __init__(self, config: AgentConfig | None = None) -> None:
        self.config = config or get_agent_config()
        self.mock = MockLLM()
        self._anthropic_client: Any | None = None
        self._anthropic_loop_id: int | None = None
        self._openai_clients: dict[tuple[str, int], AsyncOpenAI] = {}
        self._thinking_unsupported_models: set[str] = set()
        self._effort_unsupported_models: set[str] = set()

    def _model_for(self, provider: str, tier: Tier) -> str:
        if provider == "groq":
            return self.config.groq_fast_model if tier == "fast" else self.config.groq_smart_model
        if provider == "gemini":
            return self.config.gemini_model or "gemini-2.5-flash"
        if provider == "openrouter":
            return "openrouter/free"
        if provider == "anthropic":
            return (
                self.config.claude_fast_model if tier == "fast" else self.config.claude_smart_model
            )
        return "mock-llm"

    def _openai_client(self, provider: str) -> AsyncOpenAI:
        import asyncio

        loop_id = id(asyncio.get_running_loop())
        cache_key = (provider, loop_id)
        cached = self._openai_clients.get(cache_key)
        if cached is not None:
            return cached

        if provider == "groq":
            client = AsyncOpenAI(
                api_key=self.config.groq_api_key.get_secret_value(),
                base_url="https://api.groq.com/openai/v1",
                timeout=15.0,
            )
        elif provider == "gemini":
            client = AsyncOpenAI(
                api_key=self.config.gemini_api_key.get_secret_value(),
                base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
                timeout=20.0,
            )
        elif provider == "openrouter":
            client = AsyncOpenAI(
                api_key=self.config.openrouter_api_key.get_secret_value(),
                base_url="https://openrouter.ai/api/v1",
                timeout=20.0,
            )
        else:
            raise ValueError(f"Unsupported OpenAI-compatible provider: {provider}")

        self._openai_clients[cache_key] = client
        return client

    async def complete_turn(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_schemas: dict[str, type[BaseModel]] | None = None,
        tier: Tier = "fast",
        mock_context: dict[str, Any] | None = None,
        max_tokens: int | None = None,
        system_context: str = "",
    ) -> LLMResult:
        """Run one turn with automatic provider fallback, Pydantic validation, and retry.

        ``system_prompt`` should stay the same from turn to turn (Anthropic caches it);
        ``system_context`` carries what changes every turn and is sent after it, uncached.
        """
        providers = self.config.available_llm_providers()
        first_failed_from: str | None = None
        saw_rate_limit = False

        for provider in providers:
            if provider == "mock":
                ctx = mock_context or {}
                if ctx.get("mode") == "interpreter" or system_prompt.startswith(
                    "You are a professional interpreter."
                ):
                    orig = str(
                        ctx.get("user_text") or (messages[-1]["content"] if messages else "")
                    ).strip()
                    tgt = str(ctx.get("tgt") or "en").strip()
                    tag = "EN" if tgt.lower().startswith("en") else tgt.upper()
                    res = self.mock._finish(
                        f"[{tag}] {orig}" if orig else "", [], time.perf_counter()
                    )
                else:
                    res = self.mock.generate_turn(
                        user_text=ctx.get("user_text", messages[-1]["content"] if messages else ""),
                        agent_role=ctx.get("agent_role", "metamate"),
                        language=ctx.get("language", "en-IN"),
                        prospect=ctx.get("prospect", {}),
                        has_introduced=ctx.get("has_introduced", True),
                        screen_section=str(ctx.get("screen_section") or ""),
                        product_map=ctx.get("product_map", {}),
                        scheduling=ctx.get("scheduling"),
                    )
                res.fallback_from = first_failed_from
                res.rate_limited = saw_rate_limit
                return res

            model = self._model_for(provider, tier)
            try:
                res = await self._call_provider(
                    provider=provider,
                    model=model,
                    system_prompt=system_prompt,
                    system_context=system_context,
                    messages=messages,
                    tools=tools,
                    tool_schemas=tool_schemas,
                    max_tokens=max_tokens
                    if max_tokens is not None
                    else (1200 if tier == "smart" else 512),
                )
                res.fallback_from = first_failed_from
                res.rate_limited = saw_rate_limit
                return res
            except Exception as exc:
                err_str = str(exc)
                if "429" in err_str or "rate" in err_str.lower():
                    saw_rate_limit = True
                if first_failed_from is None:
                    first_failed_from = f"{provider}:{model}"
                logger.warning(
                    "LLM provider %s (%s) failed (%s); falling back",
                    provider,
                    model,
                    type(exc).__name__,
                )
                continue

        raise RuntimeError("All configured LLM providers failed and MOCK_MODE is off")

    async def _call_provider(
        self,
        *,
        provider: str,
        model: str,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        tool_schemas: dict[str, type[BaseModel]] | None,
        max_tokens: int = 512,
        system_context: str = "",
    ) -> LLMResult:
        t0 = time.perf_counter()
        if provider == "anthropic":
            return await self._call_anthropic(
                model=model,
                system_prompt=system_prompt,
                system_context=system_context,
                messages=messages,
                tools=tools,
                tool_schemas=tool_schemas,
                t0=t0,
                max_tokens=max_tokens,
            )

        client = self._openai_client(provider)
        chat_messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": f"{system_prompt}\n\n{system_context}"
                if system_context
                else system_prompt,
            },
            *messages,
        ]
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": chat_messages,
            "temperature": 0.3,
            "max_tokens": max(350, max_tokens),
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        resp = await client.chat.completions.create(**kwargs)
        msg = resp.choices[0].message
        usage = resp.usage
        p_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
        c_tok = int(getattr(usage, "completion_tokens", 0) or 0)

        parsed_calls: list[ToolCallRequest] = []
        raw_calls = getattr(msg, "tool_calls", None) or []
        validation_errors: list[str] = []

        for tc in raw_calls:
            fn_name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
                if tool_schemas and fn_name in tool_schemas:
                    validated = tool_schemas[fn_name].model_validate(args)
                    args = validated.model_dump()
                parsed_calls.append(ToolCallRequest(id=tc.id, name=fn_name, arguments=args))
            except (json.JSONDecodeError, ValidationError) as val_err:
                validation_errors.append(f"{fn_name}: {val_err}")

        # Open models occasionally produce invalid tool JSON; retry once with validation error.
        if validation_errors and not parsed_calls:
            retry_messages = [
                *chat_messages,
                {
                    "role": "system",
                    "content": f"Previous tool call failed validation: {'; '.join(validation_errors)}. Fix arguments and retry.",
                },
            ]
            kwargs["messages"] = retry_messages
            resp = await client.chat.completions.create(**kwargs)
            msg = resp.choices[0].message
            for tc in getattr(msg, "tool_calls", None) or []:
                args = json.loads(tc.function.arguments or "{}")
                if tool_schemas and tc.function.name in tool_schemas:
                    args = tool_schemas[tc.function.name].model_validate(args).model_dump()
                parsed_calls.append(
                    ToolCallRequest(id=tc.id, name=tc.function.name, arguments=args)
                )

        return LLMResult(
            text=(msg.content or "").strip(),
            tool_calls=parsed_calls,
            provider=provider,
            model=model,
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            estimated_cost_usd=estimate_cost_usd(model, p_tok, c_tok),
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )

    @staticmethod
    def _normalize_anthropic_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Ensure non-empty alternating user/assistant messages starting with user."""
        normalized: list[dict[str, Any]] = []
        for raw in messages:
            role = "assistant" if raw.get("role") == "assistant" else "user"
            content = str(raw.get("content") or "").strip()
            if not content:
                continue
            if not normalized and role == "assistant":
                continue
            if normalized and normalized[-1]["role"] == role:
                normalized[-1]["content"] = f"{normalized[-1]['content']}\n{content}"
            else:
                normalized.append({"role": role, "content": content})
        if not normalized and messages:
            last = str(messages[-1].get("content") or "").strip()
            if last:
                normalized.append({"role": "user", "content": last})
        return normalized

    async def _call_anthropic(
        self,
        *,
        model: str,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        tool_schemas: dict[str, type[BaseModel]] | None,
        t0: float,
        max_tokens: int = 512,
        system_context: str = "",
    ) -> LLMResult:
        import asyncio

        azure_key = self.config.azure_ai_api_key.get_secret_value().strip()
        azure_url = self.config.azure_ai_base_url.strip()
        direct_key = self.config.anthropic_api_key.get_secret_value().strip()
        loop_id = id(asyncio.get_running_loop())

        if self._anthropic_client is None or self._anthropic_loop_id != loop_id:
            # The SDK default waits up to 10 minutes: a stalled request would leave the live
            # call silent instead of falling back to the next provider.
            limits: dict[str, Any] = {"timeout": 20.0, "max_retries": 1}
            if azure_key and azure_url:
                foundry_cls = getattr(anthropic, "AsyncAnthropicFoundry", None)
                if foundry_cls is not None:
                    self._anthropic_client = foundry_cls(
                        api_key=azure_key, base_url=azure_url, **limits
                    )
                else:
                    self._anthropic_client = anthropic.AsyncAnthropic(
                        api_key=azure_key,
                        base_url=azure_url,
                        default_headers={"api-key": azure_key},
                        **limits,
                    )
            else:
                self._anthropic_client = anthropic.AsyncAnthropic(api_key=direct_key, **limits)
            self._anthropic_loop_id = loop_id

        client = self._anthropic_client
        norm_messages = self._normalize_anthropic_messages(messages)

        anthropic_tools = []
        if tools:
            for t in tools:
                fn = t.get("function", {})
                anthropic_tools.append(
                    {
                        "name": fn.get("name", ""),
                        "description": fn.get("description", ""),
                        "input_schema": fn.get("parameters", {"type": "object", "properties": {}}),
                    }
                )

        create_kwargs: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "system": [
                {
                    "type": "text",
                    "text": system_prompt,
                    "cache_control": {"type": "ephemeral"},
                },
                # Changes every turn, so it sits after the cache breakpoint.
                *([{"type": "text", "text": system_context}] if system_context else []),
            ],
            "messages": norm_messages,
        }
        if model not in self._thinking_unsupported_models and "haiku" in model.lower():
            create_kwargs["thinking"] = {"type": "disabled"}
        elif model not in self._effort_unsupported_models:
            # Sonnet/Opus 5.x always think (Sonnet defaults to "high" effort). "medium" keeps
            # answers accurate while cutting the pause a live voice turn can't afford.
            create_kwargs["output_config"] = {"effort": "medium"}
        if anthropic_tools:
            create_kwargs["tools"] = anthropic_tools

        try:
            resp = await client.messages.create(**create_kwargs)
        except Exception as exc:
            err = str(exc).lower()
            if "thinking" in err and "thinking" in create_kwargs:
                self._thinking_unsupported_models.add(model)
                create_kwargs.pop("thinking", None)
                resp = await client.messages.create(**create_kwargs)
            elif ("effort" in err or "output_config" in err) and "output_config" in create_kwargs:
                self._effort_unsupported_models.add(model)
                create_kwargs.pop("output_config", None)
                resp = await client.messages.create(**create_kwargs)
            else:
                raise

        def _extract_blocks(
            response: Any,
        ) -> tuple[str, list[ToolCallRequest], int, int]:
            t_parts: list[str] = []
            t_calls: list[ToolCallRequest] = []
            last_user = str(norm_messages[-1]["content"]) if norm_messages else ""
            for block in response.content:
                if block.type == "text":
                    t_parts.append(block.text)
                elif block.type == "tool_use":
                    raw_args = dict(block.input) if isinstance(block.input, dict) else {}
                    if (
                        block.name == "freeform_action"
                        and not str(raw_args.get("goal") or "").strip()
                    ):
                        raw_args["goal"] = last_user
                    if tool_schemas and block.name in tool_schemas:
                        try:
                            raw_args = (
                                tool_schemas[block.name].model_validate(raw_args).model_dump()
                            )
                        except ValidationError:
                            logger.debug("Skipping invalid Anthropic tool args for %s", block.name)
                            continue
                    t_calls.append(
                        ToolCallRequest(id=block.id, name=block.name, arguments=raw_args)
                    )
            in_tok = int(getattr(response.usage, "input_tokens", 0) or 0)
            out_tok = int(getattr(response.usage, "output_tokens", 0) or 0)
            return " ".join(t_parts).strip(), t_calls, in_tok, out_tok

        final_text, tool_calls, p_tok, c_tok = _extract_blocks(resp)
        if not final_text and not tool_calls:
            # Guard against rare empty/thinking-only upstream reply by retrying once without tools.
            retry_kwargs = {key: val for key, val in create_kwargs.items() if key != "tools"}
            retry_kwargs["max_tokens"] = max_tokens
            retry_resp = await client.messages.create(**retry_kwargs)
            final_text, tool_calls, r_in, r_out = _extract_blocks(retry_resp)
            p_tok += r_in
            c_tok += r_out

        return LLMResult(
            text=final_text,
            tool_calls=tool_calls,
            provider="azure-anthropic" if (azure_key and azure_url) else "anthropic",
            model=model,
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            estimated_cost_usd=estimate_cost_usd(model, p_tok, c_tok),
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )
