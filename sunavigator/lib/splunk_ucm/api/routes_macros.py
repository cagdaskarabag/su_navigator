"""Search macro routes (D-092): preview, create and remove macros for missing macro requirements."""

from typing import TYPE_CHECKING

from ..errors import PermissionDenied
from .base import CAP_ADMIN, Request, Response

if TYPE_CHECKING:
    from .app import Context

NEXT_STEP = "Run discovery in Data Inventory so readiness sees the macro."


def _service(ctx: "Context", creating: bool = False):
    ctx.require(CAP_ADMIN)
    svc = ctx.macro_service()
    if creating and not svc.enabled:
        raise PermissionDenied("creating macros is switched off ([macros] create_enabled in ucm.conf)")
    return svc


def get_macros(ctx: "Context", req: Request) -> Response:
    svc = _service(ctx)
    return Response(200, {"status": svc.status(True), "macros": svc.list()})


def post_macro_preview(ctx: "Context", req: Request) -> Response:
    return Response(200, _service(ctx, creating=True).preview(req.json()))


def post_macro_create(ctx: "Context", req: Request) -> Response:
    return Response(200, {"macro": _service(ctx, creating=True).create(ctx.user, req.json()), "next": NEXT_STEP})


def post_macro_remove(ctx: "Context", req: Request) -> Response:
    body = req.json()
    return Response(200, _service(ctx).remove(ctx.user, str((body or {}).get("name") or "")))
