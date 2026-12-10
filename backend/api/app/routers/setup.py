"""Setup, product map editor, credentials management, routing rules, and Scout live crawler."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from sqlmodel import col, desc, select

from agent.crawler.build_map import (
    build_product_map_from_crawl,
    enrich_product_map_descriptions,
)
from agent.crawler.crawl import crawl_product
from app.models import Product, ProductMap, RoutingRule, TeamMember
from app.runtime import CallRuntimeManager
from app.seed import ORBIT_PRODUCT_MAP

router = APIRouter(tags=["setup"])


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
                "slack_handle": m.slack_handle,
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
            "google_calendar_configured": bool(rt.settings.google_calendar_ids.strip()),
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
    demo_user = body.demo_user or rt.settings.demo_user
    demo_pass = body.demo_pass or rt.settings.demo_pass.get_secret_value()

    crawl_data = await crawl_product(
        body.url,
        demo_user=demo_user,
        demo_pass=demo_pass,
        max_pages=10,
    )
    _, current_map, _, _ = await rt.load_setup_context()
    curated_ids = {str(f.get("id", "")) for f in current_map.get("features", []) if f.get("id")}
    new_map_json = build_product_map_from_crawl(
        crawl_data,
        product_name=body.product_name,
        base_template=current_map,
    )
    new_map_json = await enrich_product_map_descriptions(
        new_map_json, llm_router=rt.llm_router, curated_ids=curated_ids
    )

    async with rt.db.session() as db_sess:
        product = (await db_sess.execute(select(Product).limit(1))).scalar_one_or_none()
        if product is not None:
            product.url = body.url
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
        demo_user = str(req.get("demo_user") or rt.settings.demo_user)
        demo_pass = str(req.get("demo_pass") or rt.settings.demo_pass.get_secret_value())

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
        curated_ids = {str(f.get("id", "")) for f in current_map.get("features", []) if f.get("id")}
        built = build_product_map_from_crawl(
            crawl_data, product_name=product_name, base_template=current_map
        )
        built = await enrich_product_map_descriptions(
            built, llm_router=rt.llm_router, curated_ids=curated_ids
        )

        async with rt.db.session() as db_sess:
            product = (await db_sess.execute(select(Product).limit(1))).scalar_one_or_none()
            if product is not None:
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
