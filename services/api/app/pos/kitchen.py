"""Kitchen screen (M10.2, PRD 13.8, 18.2 path 6). Lists what the tables sent, moves it through
«بدأ التحضير» → «جاهز» → «قُدّم», and tells open kitchen screens about every change at once over
a stream (Server-Sent Events) fed by Redis pub/sub. The screen also refreshes on a timer, so
nothing is lost if the stream drops. The stream holds no database connection."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import text

from app.core.deps import TenantContext, member, require
from app.pos.tickets import _ticket, ticket_payload

router = APIRouter(prefix="/api/v1", tags=["kitchen"])

Kitchen = Annotated[TenantContext, Depends(require("kds.view"))]
Member = Annotated[TenantContext, Depends(member())]

HEARTBEAT_S = 15.0
# Which items each step moves, and where to.
STEPS: dict[str, tuple[tuple[str, ...], str]] = {
    "start": (("new",), "preparing"),
    "ready": (("new", "preparing"), "ready"),
    "served": (("new", "preparing", "ready"), "served"),
}


def channel(tenant_id: uuid.UUID) -> str:
    return f"t/{tenant_id}/kitchen"


async def _publish(request: Request, tenant_id: uuid.UUID) -> None:
    redis = getattr(request.app.state, "redis", None)
    if redis is None:
        return
    try:
        await redis.publish(channel(tenant_id), "changed")
    except Exception:  # noqa: BLE001 - a lost signal must never fail the order itself
        return


def notify_kitchen(tasks: BackgroundTasks, request: Request, tenant_id: uuid.UUID) -> None:
    """Tell open kitchen screens to refresh. Best effort: the timer covers a missed signal.
    Sent as a background task, i.e. after the response, so after the transaction committed:
    a screen that refreshes on the signal must find the change (M10 end run)."""
    tasks.add_task(_publish, request, tenant_id)


@router.get("/kitchen")
async def kitchen_board(ctx: Kitchen) -> dict[str, Any]:
    rows = await ctx.db.execute(
        text(
            "select distinct t.id, t.created_at from tickets t join ticket_items i "
            "on i.ticket_id = t.id where t.status = 'open' and i.kitchen_status <> 'served' "
            "order by t.created_at, t.id"
        )
    )
    items = []
    for r in rows:
        ticket = await ticket_payload(ctx.db, r.id)
        ticket["items"] = [i for i in ticket["items"] if i["kitchen_status"] != "served"]
        items.append(ticket)
    return {"items": items}


@router.post("/kitchen/tickets/{ticket_id}/{step}")
async def kitchen_step(
    ticket_id: uuid.UUID,
    step: Literal["start", "ready", "served"],
    ctx: Kitchen,
    request: Request,
    tasks: BackgroundTasks,
) -> dict[str, Any]:
    await _ticket(ctx.db, ticket_id, lock=True)  # 404 for another shop's ticket (RLS)
    sources, target = STEPS[step]
    await ctx.db.execute(
        text(
            "update ticket_items set kitchen_status=:to where ticket_id=:t "
            "and kitchen_status = any(:from)"
        ),
        {"to": target, "t": ticket_id, "from": list(sources)},
    )
    notify_kitchen(tasks, request, ctx.principal.tenant_id)
    return await ticket_payload(ctx.db, ticket_id)


def _event_stream(request: Request, tenant_id: uuid.UUID, once: bool) -> StreamingResponse:
    redis = getattr(request.app.state, "redis", None)

    async def events() -> AsyncIterator[str]:
        if once:
            yield ": connected\n\n"
            return
        pubsub = redis.pubsub() if redis is not None else None
        try:
            # Listen first, then say «connected»: the screen refreshes on it, so a change in
            # between can no longer slip past (M10.4: the order missed the kitchen for 15 s).
            if pubsub is not None:
                await pubsub.subscribe(channel(tenant_id))
            yield ": connected\n\n"
            while not await request.is_disconnected():
                message = None
                if pubsub is not None:
                    message = await pubsub.get_message(
                        ignore_subscribe_messages=True, timeout=HEARTBEAT_S
                    )
                else:
                    await asyncio.sleep(HEARTBEAT_S)
                yield "data: changed\n\n" if message else ": ping\n\n"
        finally:
            if pubsub is not None:
                await pubsub.aclose()

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/kitchen/stream")
async def kitchen_stream(ctx: Kitchen, request: Request, once: bool = False) -> StreamingResponse:
    return _event_stream(request, ctx.principal.tenant_id, once)


# ---------------------------------------------------------- order status (M10.3)


@router.get("/orders/status")
async def order_status(ctx: Member) -> dict[str, list[int]]:
    """For the customers' screen: numbers only, no names or amounts."""
    rows = await ctx.db.execute(
        text(
            "select t.number, bool_and(i.kitchen_status = 'ready') as ready "
            "from tickets t join ticket_items i on i.ticket_id = t.id "
            "where t.status = 'open' and i.kitchen_status <> 'served' "
            "group by t.id, t.number order by t.number"
        )
    )
    preparing: list[int] = []
    ready: list[int] = []
    for r in rows:
        (ready if r.ready else preparing).append(int(r.number))
    return {"preparing": preparing, "ready": ready}


@router.get("/orders/status/stream")
async def order_status_stream(
    ctx: Member, request: Request, once: bool = False
) -> StreamingResponse:
    return _event_stream(request, ctx.principal.tenant_id, once)
