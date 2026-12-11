"""Real-time Deepgram Nova-3 streaming STT WebSocket proxy with domain keyterm boosting."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect

from agent.speech.spitch_plugin import get_async_spitch_client
from app.runtime import CallRuntimeManager

router = APIRouter(tags=["stt"])
logger = logging.getLogger("metamate.stt")

BASE_KEYTERMS: tuple[str, ...] = (
    "MetaMate",
    "Orbit CRM",
    "Ava",
    "Leads",
    "Deals",
    "Reports",
    "Dashboard",
    "Pipeline",
    "Kanban",
    "Discovery",
    "Proposal",
    "Negotiation",
    "Closed Won",
    "Regional",
    "Breakdown",
    "Forecast",
    "Revenue",
    "Naira",
    "Export CSV",
    "Pricing",
    "Starter",
    "Growth",
    "Enterprise",
    "Discount",
    "Human",
    "Lagos",
    "Abuja",
    "Port Harcourt",
    "Kano",
    "Ikeja",
    "KongaPay",
    "Eko Logistics",
    "Eko Express",
    "Pidgin",
    "Yoruba",
)

_BRAND_FIXES: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"\b(?:metayb|meta\s*yb|meta\s+mate|meta\s+made|meeta\s*mate|meta\s+meet|beta\s+mate|meet\s+a\s+mate)\b",
            re.IGNORECASE,
        ),
        "MetaMate",
    ),
    (re.compile(r"\b(?:orbit|orbid|habit)\s+c\s*r\s*m\b", re.IGNORECASE), "Orbit CRM"),
    (re.compile(r"\blead\s+speech\b", re.IGNORECASE), "leads page"),
    (re.compile(r"\bdeal\s+speech\b", re.IGNORECASE), "deals page"),
    (re.compile(r"\breport\s+speech\b", re.IGNORECASE), "reports page"),
    (re.compile(r"\bnyra\b", re.IGNORECASE), "Naira"),
)


def normalize_stt_text(text: str) -> str:
    """Fix recurring ASR phonetic slips for product names and navigation words."""
    cleaned = text.strip()
    if not cleaned:
        return ""
    for pattern, repl in _BRAND_FIXES:
        cleaned = pattern.sub(repl, cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def deepgram_language_for_code(code: str) -> str:
    """Map MetaMate language code to Deepgram Nova-3 live streaming language code."""
    if code == "hi":
        return "hi"
    # Nova-3 "multi" transcribes English and Hindi in one stream (code-switching included), so a
    # customer who switches to Hindi mid-call is understood, and so is Nigerian English / Pidgin.
    if code in {"en-IN", "en-NG", "pcm"}:
        return "multi"
    return "en"


def build_deepgram_listen_url(
    language: str,
    product_map: dict[str, Any] | None = None,
    *,
    encoding: str = "linear16",
    sample_rate: int = 16000,
) -> str:
    """Construct Deepgram Nova-3 live listen WebSocket URL with domain keyterms."""
    dg_lang = deepgram_language_for_code(language)
    terms: list[str] = list(BASE_KEYTERMS)
    if product_map:
        prod_name = str(product_map.get("product") or "").strip()
        if prod_name and prod_name not in terms:
            terms.append(prod_name)
        for feat in product_map.get("features", [])[:15]:
            name = str(feat.get("name") or "").strip()
            if name and len(name) <= 32 and name not in terms:
                terms.append(name)

    params: list[tuple[str, str]] = [
        ("model", "nova-3"),
        ("language", dg_lang),
        ("smart_format", "true"),
        ("punctuate", "true"),
        ("interim_results", "true"),
        ("endpointing", "780"),
        ("utterance_end_ms", "1400"),
        ("vad_events", "true"),
    ]
    if encoding == "linear16":
        params.extend(
            [
                ("encoding", "linear16"),
                ("sample_rate", str(sample_rate)),
                ("channels", "1"),
            ]
        )
    for term in terms[:50]:
        params.append(("keyterm", term))
    return f"wss://api.deepgram.com/v1/listen?{urlencode(params)}"


@router.post("/api/stt/transcribe")
async def transcribe_regional_audio(request: Request, lang: str = "yo") -> dict[str, Any]:
    """Transcribe browser mic audio clips for Yoruba, Hausa, and Igbo via AsyncSpitch."""
    from agent.config import get_agent_config

    cfg = get_agent_config()
    spitch_key = cfg.spitch_api_key.get_secret_value().strip()
    if lang not in {"yo", "ha", "ig"}:
        raise HTTPException(status_code=400, detail="Only yo, ha, ig use chunked Spitch STT")
    if not spitch_key or cfg.mock_mode == "on":
        return {"text": "", "engine": "unavailable", "language": lang}

    audio_bytes = await request.body()
    if len(audio_bytes) < 512:
        return {"text": "", "engine": "spitch", "language": lang}

    mime = (request.headers.get("content-type") or "audio/webm").split(";")[0].strip()
    ext = "ogg" if "ogg" in mime else "webm"
    client = get_async_spitch_client(spitch_key)
    res = await client.speech.transcribe(
        content=(f"speech.{ext}", audio_bytes, mime),
        language=lang,
    )
    text = normalize_stt_text(str(getattr(res, "text", "") or "").strip())
    return {"text": text, "engine": "spitch", "language": lang}


@router.websocket("/ws/stt")
async def stt_websocket(
    websocket: WebSocket,
    lang: str = "en-IN",
    encoding: str = "linear16",
    sample_rate: int = 16000,
) -> None:
    """Stream browser mic audio bytes securely through FastAPI to Deepgram Nova-3."""
    rt: CallRuntimeManager = websocket.app.state.runtime
    await websocket.accept()

    dg_key = rt.agent_config.deepgram_api_key.get_secret_value().strip()
    if not dg_key or rt.settings.mock_mode == "on":
        await websocket.send_json({"type": "unavailable", "reason": "Deepgram STT unavailable"})
        await websocket.close()
        return

    try:
        _, product_map, _, _ = await rt.load_setup_context()
    except Exception:
        product_map = {}

    dg_url = build_deepgram_listen_url(
        lang,
        product_map,
        encoding=encoding,
        sample_rate=sample_rate,
    )
    try:
        import websockets
    except ImportError:
        await websocket.send_json({"type": "unavailable", "reason": "websockets package missing"})
        await websocket.close()
        return

    ready_sent = False
    try:
        async with websockets.connect(
            dg_url,
            additional_headers={"Authorization": f"Token {dg_key}"},
            open_timeout=8.0,
        ) as dg_ws:
            await websocket.send_json(
                {
                    "type": "ready",
                    "engine": "deepgram-nova-3",
                    "language": deepgram_language_for_code(lang),
                }
            )
            ready_sent = True

            async def _client_to_deepgram() -> None:
                while True:
                    msg = await websocket.receive()
                    if msg.get("type") == "websocket.disconnect":
                        break
                    chunk = msg.get("bytes")
                    if chunk:
                        await dg_ws.send(chunk)
                    elif msg.get("text"):
                        await dg_ws.send(msg["text"])
                with contextlib.suppress(Exception):
                    await dg_ws.send(json.dumps({"type": "CloseStream"}))

            async def _keepalive_deepgram() -> None:
                while True:
                    await asyncio.sleep(4.0)
                    await dg_ws.send(json.dumps({"type": "KeepAlive"}))

            async def _deepgram_to_client() -> None:
                async for raw in dg_ws:
                    if not isinstance(raw, str):
                        continue
                    data = json.loads(raw)
                    msg_type = data.get("type", "")
                    if msg_type == "UtteranceEnd":
                        await websocket.send_json({"type": "utterance_end"})
                        continue
                    if msg_type == "Results":
                        alts = (data.get("channel") or {}).get("alternatives") or []
                        conf = float(alts[0].get("confidence", 1.0) or 1.0) if alts else 1.0
                        is_final = bool(data.get("is_final", False))
                        if is_final and conf < 0.48:
                            continue
                        transcript = normalize_stt_text(
                            str(alts[0].get("transcript", "")) if alts else ""
                        )
                        if not transcript:
                            continue
                        await websocket.send_json(
                            {
                                "type": "transcript",
                                "text": transcript,
                                "confidence": round(conf, 3),
                                "is_final": is_final,
                                "speech_final": bool(data.get("speech_final", False)),
                            }
                        )

            t1 = asyncio.create_task(_client_to_deepgram())
            t2 = asyncio.create_task(_deepgram_to_client())
            t3 = asyncio.create_task(_keepalive_deepgram())
            done, pending = await asyncio.wait({t1, t2, t3}, return_when=asyncio.FIRST_COMPLETED)
            for p in pending:
                p.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            for d in done:
                with contextlib.suppress(Exception):
                    d.result()
    except WebSocketDisconnect:
        return
    except Exception as exc:
        logger.warning("Deepgram STT stream closed (%s)", type(exc).__name__)
        if not ready_sent:
            # Never connected: the browser falls back to its own recognizer.
            with contextlib.suppress(Exception):
                await websocket.send_json({"type": "unavailable", "reason": type(exc).__name__})
    # The Deepgram side ended (idle drop, network blip): close so the browser reconnects at once.
    with contextlib.suppress(Exception):
        await websocket.close(code=1011)
