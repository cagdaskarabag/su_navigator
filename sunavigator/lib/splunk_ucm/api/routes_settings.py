"""App Administration: read and change ``ucm.conf`` settings (D-102). ``ucm_admin`` only."""

from typing import TYPE_CHECKING

from ..appsettings.service import SettingsService
from .base import CAP_ADMIN, Request, Response

if TYPE_CHECKING:
    from .app import Context


def _service(ctx: "Context") -> SettingsService:
    return SettingsService(ctx.user_transport, ctx.audit)


def get_settings(ctx: "Context", req: Request) -> Response:
    ctx.require(CAP_ADMIN)
    return Response(200, _service(ctx).describe())


def _change(ctx: "Context", req: Request, reset: bool) -> Response:
    ctx.require(CAP_ADMIN)
    body = req.json()
    return Response(200, _service(ctx).change(
        ctx.user, body.get("id"), body.get("value"), body.get("expected"), body.get("reason") or "",
        body.get("confirm") or "", reset=reset))


def post_settings_set(ctx: "Context", req: Request) -> Response:
    return _change(ctx, req, False)


def post_settings_reset(ctx: "Context", req: Request) -> Response:
    return _change(ctx, req, True)
