from fastapi import APIRouter, Depends

from app.core.deps import require
from app.core.route_audit import route_access_table, routes_without_access
from app.main import create_app


def test_every_route_declares_an_access_level() -> None:
    assert routes_without_access(create_app()) == []


def test_unmarked_route_is_reported() -> None:
    app = create_app()
    extra = APIRouter()

    @extra.get("/api/v1/leaky")
    def leaky() -> dict[str, str]:
        return {}

    @extra.get("/api/v1/guarded", dependencies=[Depends(require("reports.view"))])
    def guarded() -> dict[str, str]:
        return {}

    app.include_router(extra)
    assert routes_without_access(app) == ["GET /api/v1/leaky"]


def test_write_routes_use_permissions() -> None:
    table = {(m, p): a for m, p, a in route_access_table(create_app())}
    assert table[("POST", "/api/v1/branches")] == "permission:branches.manage"
    assert table[("POST", "/api/v1/roles")] == "permission:roles.manage"
    assert table[("GET", "/api/v1/audit-log")] == "permission:audit.view"
