"""Use cases written in the app (D-099): preview, save, list and retire. Administration only; none of this deploys."""

from typing import TYPE_CHECKING

from ..content.custom.service import CustomContentService
from ..spl.policy import parse_extra_safe
from .base import CAP_MANAGE_CONTENT, Request, Response

if TYPE_CHECKING:
    from .app import Context


def _service(ctx: "Context") -> CustomContentService:
    readiness = ctx.readiness_service()
    return CustomContentService(
        ctx.records(), ctx.sync_service(), ctx.audit, assess=readiness.assess_one,
        safe=parse_extra_safe(ctx.config.get("spl", "extra_safe_commands", "")),
        max_bytes=ctx.config.get_int("import", "max_bundle_mb", 50, 1, 500) * 1024 * 1024)


def get_custom(ctx: "Context", req: Request) -> Response:
    ctx.require(CAP_MANAGE_CONTENT)
    return Response(200, {"items": _service(ctx).list()})


def get_custom_one(ctx: "Context", req: Request) -> Response:
    ctx.require(CAP_MANAGE_CONTENT)
    return Response(200, _service(ctx).get(req.arg("id")))


def post_custom_preview(ctx: "Context", req: Request) -> Response:
    ctx.require(CAP_MANAGE_CONTENT)
    return Response(200, _service(ctx).preview(req.json()))


def post_custom_save(ctx: "Context", req: Request) -> Response:
    ctx.require(CAP_MANAGE_CONTENT)
    return Response(200, _service(ctx).save(ctx.user, req.json()))


def post_custom_retire(ctx: "Context", req: Request) -> Response:
    ctx.require(CAP_MANAGE_CONTENT)
    body = req.json()
    return Response(200, _service(ctx).retire(ctx.user, str((body or {}).get("id") or "")))
