"""Setup, product map editor, credentials management, routing rules, and Scout live crawler."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from sqlmodel import col, delete, desc, select

from agent.crawler.build_map import (
    build_product_map_from_crawl,
    enrich_product_map_descriptions,
)
from agent.crawler.crawl import crawl_product
from app.auth import require_admin
from app.models import Product, ProductMap, RoutingRule, TeamMember
from app.runtime import CallRuntimeManager
from app.seed import ORBIT_PRODUCT_MAP

router = APIRouter(tags=["setup"], dependencies=[Depends(require_admin)])


class UpdateProductMapRequest(BaseModel):
    map_json: dict[str, Any]


class UpdateCredentialsRequest(BaseModel):
    url: str
    demo_user: str = ""
    demo_pass: str = ""


class RoutingRuleInput(BaseModel):
    topic: str
    role: str
    team_member_id: str | None = None
    priority: int = 1


class UpdateRoutingRequest(BaseModel):
    rules: list[RoutingRuleInput]


class CrawlRequest(BaseModel):
    url: str
    product_name: str = "Orbit CRM"
    demo_user: str = ""
    demo_pass: str = ""


class TeamMemberInput(BaseModel):
    id: str | None = None
    name: str
    role: str = "sales"
    email: str = ""
    calendar_id: str = ""
    slack_handle: str = ""
    is_available: bool = True
    timezone: str = ""
    work_days: str = "mon,tue,wed,thu,fri"
    work_start: str = "09:00"
    work_end: str = "18:00"


_DAY_KEYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _clean_roster(item: TeamMemberInput) -> tuple[str, str, str, str]:
    """Validate roster fields; bad values raise 422 instead of silently breaking scheduling."""
    tz = item.timezone.strip()
    if tz:
        try:
            ZoneInfo(tz)
        except Exception as exc:
            raise HTTPException(
                status_code=422, detail=f"{item.name}: unknown timezone '{tz}'"
            ) from exc
    days = [d.strip().lower()[:3] for d in item.work_days.split(",") if d.strip()]
    if not days or any(d not in _DAY_KEYS for d in days):
        raise HTTPException(status_code=422, detail=f"{item.name}: work days must be mon..sun")
    start, end = item.work_start.strip(), item.work_end.strip()
    if not _HHMM.match(start) or not _HHMM.match(end) or start >= end:
        raise HTTPException(
            status_code=422, detail=f"{item.name}: working hours must be HH:MM with start < end"
        )
    ordered = ",".join(d for d in _DAY_KEYS if d in days)
    return tz, ordered, start, end


class UpdateTeamRequest(BaseModel):
    members: list[TeamMemberInput]


def _rt(request: Request) -> CallRuntimeManager:
    return request.app.state.runtime  # type: ignore[no-any-return]


@router.get("/api/setup")
async def get_setup(request: Request) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        product = (await db_sess.execute(select(Product).limit(1))).scalar_one_or_none()
        pmap = (
            await db_sess.execute(
                select(ProductMap)
                .where(col(ProductMap.is_active).is_(True))
                .order_by(desc(col(ProductMap.version)))
                .limit(1)
            )
        ).scalar_one_or_none()
        members = (await db_sess.execute(select(TeamMember))).scalars().all()
        rules = (await db_sess.execute(select(RoutingRule))).scalars().all()

    return {
        "product": {
            "id": product.id if product else None,
            "name": product.name if product else "Orbit CRM",
            "url": product.url if product else rt.settings.demo_app_url,
            "demo_user": product.demo_user if product else rt.settings.demo_user,
            "demo_pass_masked": "••••••••••••" if (product and product.has_credentials) else "",
        },
        "product_map": pmap.map_json if pmap else ORBIT_PRODUCT_MAP,
        "version": pmap.version if pmap else 1,
        "team_members": [
            {
                "id": m.id,
                "name": m.name,
                "role": m.role,
                "email": m.email,
                "calendar_id": m.calendar_id,
                "slack_handle": m.slack_handle,
                "is_available": m.is_available,
                "timezone": m.timezone,
                "work_days": m.work_days,
                "work_start": m.work_start,
                "work_end": m.work_end,
            }
            for m in members
        ],
        "routing_rules": [
            {
                "id": r.id,
                "topic": r.topic,
                "role": r.role,
                "team_member_id": r.team_member_id,
                "priority": r.priority,
            }
            for r in rules
        ],
        "integrations": {
            "mock_mode": rt.settings.mock_mode,
            "mocked": rt.settings.mocked_services(),
            "google_calendar_configured": bool(
                rt.settings.google_calendar_api_key.get_secret_value().strip()
            ),
        },
    }


@router.put("/api/setup/product-map")
async def update_product_map(body: UpdateProductMapRequest, request: Request) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        product = (await db_sess.execute(select(Product).limit(1))).scalar_one_or_none()
        if product is None:
            raise HTTPException(status_code=404, detail="Product not found")
        current = (
            await db_sess.execute(
                select(ProductMap)
                .where(
                    col(ProductMap.product_id) == product.id,
                    col(ProductMap.is_active).is_(True),
                )
                .order_by(desc(col(ProductMap.version)))
                .limit(1)
            )
        ).scalar_one_or_none()
        next_ver = (current.version + 1) if current else 1
        if current:
            current.is_active = False
        new_map = ProductMap(
            product_id=product.id,
            version=next_ver,
            is_active=True,
            map_json=body.map_json,
        )
        db_sess.add(new_map)
        await db_sess.commit()
    rt.invalidate_setup_cache()

    return {"ok": True, "version": next_ver, "product_map": body.map_json}


@router.put("/api/setup/credentials")
async def update_credentials(body: UpdateCredentialsRequest, request: Request) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        product = (await db_sess.execute(select(Product).limit(1))).scalar_one_or_none()
        if product is None:
            product = Product(name="Orbit CRM", url=body.url, demo_user=body.demo_user)
            db_sess.add(product)
        product.url = body.url
        product.demo_user = body.demo_user
        if body.demo_pass:
            product.has_credentials = True
        product.updated_at = datetime.now(UTC)
        await db_sess.commit()
    rt.invalidate_setup_cache()
    return {
        "ok": True,
        "url": body.url,
        "demo_user": body.demo_user,
        "demo_pass_masked": "••••••••••••",
    }


@router.put("/api/setup/team")
async def update_team_members(body: UpdateTeamRequest, request: Request) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        existing_rows = (await db_sess.execute(select(TeamMember))).scalars().all()
        existing_by_id = {m.id: m for m in existing_rows}
        kept_ids: set[str] = set()
        updated_members: list[TeamMember] = []

        for item in body.members:
            clean_name = item.name.strip()
            if not clean_name:
                continue
            clean_email = (
                item.email.strip() or f"{clean_name.lower().replace(' ', '.')}@orbitcrm.test"
            )
            clean_cal = item.calendar_id.strip() or clean_email
            clean_slack = item.slack_handle.strip() or f"@{clean_name.lower().replace(' ', '.')}"
            tz, work_days, work_start, work_end = _clean_roster(item)
            if item.id and item.id in existing_by_id:
                row = existing_by_id[item.id]
                row.name = clean_name
                row.role = item.role.strip() or "sales"
                row.email = clean_email
                row.calendar_id = clean_cal
                row.slack_handle = clean_slack
                row.is_available = item.is_available
                row.timezone, row.work_days = tz, work_days
                row.work_start, row.work_end = work_start, work_end
                kept_ids.add(row.id)
                updated_members.append(row)
            else:
                new_row = TeamMember(
                    name=clean_name,
                    role=item.role.strip() or "sales",
                    email=clean_email,
                    calendar_id=clean_cal,
                    slack_handle=clean_slack,
                    is_available=item.is_available,
                    timezone=tz,
                    work_days=work_days,
                    work_start=work_start,
                    work_end=work_end,
                )
                db_sess.add(new_row)
                await db_sess.flush()
                kept_ids.add(new_row.id)
                updated_members.append(new_row)

        # Detach routing rules from deleted members and remove deleted members cleanly
        removed_ids = {m.id for m in existing_rows if m.id not in kept_ids}
        if removed_ids:
            rules = (await db_sess.execute(select(RoutingRule))).scalars().all()
            for r in rules:
                if r.team_member_id in removed_ids:
                    r.team_member_id = None
            await db_sess.execute(delete(TeamMember).where(col(TeamMember.id).in_(removed_ids)))
        await db_sess.commit()

    rt.invalidate_setup_cache()
    _, _, fresh_members, fresh_rules = await rt.load_setup_context(force_refresh=True)
    # Sync live sessions immediately so changes apply mid-call without restart
    for sess in rt.sessions.values():
        sess.executor.team_members = fresh_members
        sess.executor.routing_rules = fresh_rules

    return {"ok": True, "team_members": fresh_members}


@router.post("/api/setup/restore-orbit")
async def restore_orbit_map(request: Request) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        product = (await db_sess.execute(select(Product).limit(1))).scalar_one_or_none()
        if product is not None:
            product.name = "Orbit CRM"
            product.url = rt.settings.demo_app_url
            product.updated_at = datetime.now(UTC)
            current = (
                await db_sess.execute(
                    select(ProductMap)
                    .where(
                        col(ProductMap.product_id) == product.id,
                        col(ProductMap.is_active).is_(True),
                    )
                    .order_by(desc(col(ProductMap.version)))
                    .limit(1)
                )
            ).scalar_one_or_none()
            next_ver = (current.version + 1) if current else 1
            if current:
                current.is_active = False
            db_sess.add(
                ProductMap(
                    product_id=product.id,
                    version=next_ver,
                    is_active=True,
                    map_json=ORBIT_PRODUCT_MAP,
                )
            )
            await db_sess.commit()
    rt.invalidate_setup_cache()
    return {"ok": True, "product_map": ORBIT_PRODUCT_MAP}


@router.put("/api/setup/routing")
async def update_routing(body: UpdateRoutingRequest, request: Request) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        existing = (await db_sess.execute(select(RoutingRule))).scalars().all()
        for row in existing:
            await db_sess.delete(row)
        for item in body.rules:
            db_sess.add(
                RoutingRule(
                    topic=item.topic,
                    role=item.role,
                    team_member_id=item.team_member_id,
                    priority=item.priority,
                )
            )
        await db_sess.commit()
    rt.invalidate_setup_cache()
    return {"ok": True, "count": len(body.rules)}


@router.post("/api/setup/crawl")
async def run_crawl(body: CrawlRequest, request: Request) -> dict[str, Any]:
    rt = _rt(request)
    is_orbit = urlparse(body.url).netloc == urlparse(rt.settings.demo_app_url).netloc
    demo_user = body.demo_user or (rt.settings.demo_user if is_orbit else "")
    demo_pass = body.demo_pass or (rt.settings.demo_pass.get_secret_value() if is_orbit else "")

    crawl_data = await crawl_product(
        body.url,
        demo_user=demo_user,
        demo_pass=demo_pass,
        max_pages=10,
    )
    _, current_map, _, _ = await rt.load_setup_context()
    base_tpl = current_map if is_orbit else None
    curated_ids = (
        {str(f.get("id", "")) for f in current_map.get("features", []) if f.get("id")}
        if is_orbit
        else set()
    )
    inferred_name = (
        body.product_name
        if (is_orbit or (body.product_name and body.product_name != "Orbit CRM"))
        else (urlparse(body.url).netloc.replace("www.", "") or "External Product")
    )
    new_map_json = build_product_map_from_crawl(
        crawl_data,
        product_name=inferred_name,
        base_template=base_tpl,
    )
    new_map_json = await enrich_product_map_descriptions(
        new_map_json, llm_router=rt.llm_router, curated_ids=curated_ids
    )

    async with rt.db.session() as db_sess:
        product = (await db_sess.execute(select(Product).limit(1))).scalar_one_or_none()
        if product is not None:
            product.url = body.url
            product.name = inferred_name
            current = (
                await db_sess.execute(
                    select(ProductMap)
                    .where(
                        col(ProductMap.product_id) == product.id,
                        col(ProductMap.is_active).is_(True),
                    )
                    .order_by(desc(col(ProductMap.version)))
                    .limit(1)
                )
            ).scalar_one_or_none()
            next_ver = (current.version + 1) if current else 1
            if current:
                current.is_active = False
            db_sess.add(
                ProductMap(
                    product_id=product.id,
                    version=next_ver,
                    is_active=True,
                    map_json=new_map_json,
                )
            )
            await db_sess.commit()
    rt.invalidate_setup_cache()

    return {
        "ok": True,
        "pages_count": len(new_map_json.get("pages", [])),
        "features_count": len(new_map_json.get("features", [])),
        "product_map": new_map_json,
    }


@router.websocket("/ws/setup/crawl")
async def crawl_websocket(websocket: WebSocket) -> None:
    """Stream live discovered pages/features while Scout crawls a product URL."""
    rt: CallRuntimeManager = websocket.app.state.runtime
    await websocket.accept()
    try:
        req = await websocket.receive_json()
        url = str(req.get("url") or rt.settings.demo_app_url)
        product_name = str(req.get("product_name") or "Orbit CRM")
        is_orbit = urlparse(url).netloc == urlparse(rt.settings.demo_app_url).netloc
        demo_user = str(req.get("demo_user") or (rt.settings.demo_user if is_orbit else ""))
        demo_pass = str(
            req.get("demo_pass") or (rt.settings.demo_pass.get_secret_value() if is_orbit else "")
        )

        async def _on_progress(evt: dict[str, Any]) -> None:
            await websocket.send_json({"type": "crawl.progress", **evt})

        crawl_data = await crawl_product(
            url,
            demo_user=demo_user,
            demo_pass=demo_pass,
            max_pages=10,
            on_progress=_on_progress,
        )
        _, current_map, _, _ = await rt.load_setup_context()
        base_tpl = current_map if is_orbit else None
        curated_ids = (
            {str(f.get("id", "")) for f in current_map.get("features", []) if f.get("id")}
            if is_orbit
            else set()
        )
        inferred_name = (
            product_name
            if (is_orbit or (product_name and product_name != "Orbit CRM"))
            else (urlparse(url).netloc.replace("www.", "") or "External Product")
        )
        built = build_product_map_from_crawl(
            crawl_data, product_name=inferred_name, base_template=base_tpl
        )
        built = await enrich_product_map_descriptions(
            built, llm_router=rt.llm_router, curated_ids=curated_ids
        )

        async with rt.db.session() as db_sess:
            product = (await db_sess.execute(select(Product).limit(1))).scalar_one_or_none()
            if product is not None:
                product.url = url
                product.name = inferred_name
                current = (
                    await db_sess.execute(
                        select(ProductMap)
                        .where(
                            col(ProductMap.product_id) == product.id,
                            col(ProductMap.is_active).is_(True),
                        )
                        .order_by(desc(col(ProductMap.version)))
                        .limit(1)
                    )
                ).scalar_one_or_none()
                if current:
                    current.is_active = False
                db_sess.add(
                    ProductMap(
                        product_id=product.id,
                        version=(current.version + 1) if current else 1,
                        is_active=True,
                        map_json=built,
                    )
                )
                await db_sess.commit()
        rt.invalidate_setup_cache()

        await websocket.send_json(
            {
                "type": "crawl.complete",
                "pages_count": len(built.get("pages", [])),
                "features_count": len(built.get("features", [])),
                "product_map": built,
            }
        )
    except WebSocketDisconnect:
        return
    except Exception as exc:
        await websocket.send_json({"type": "crawl.error", "error": str(exc)})
