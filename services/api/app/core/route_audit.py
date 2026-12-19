"""Find routes that do not declare an access level (PRD 8.4: can() on every route).

FastAPI >= 0.16x keeps included routers wrapped, so routes are enumerated through
fastapi.routing.iter_route_contexts (full paths, nested routers included)."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute, iter_route_contexts

VALID = {"public", "authenticated", "member", "permission", "platform_admin"}


def _walk(dep: Dependant) -> Iterator[Dependant]:
    yield dep
    for sub in dep.dependencies:
        yield from _walk(sub)


def _api_routes(app: FastAPI) -> Iterator[tuple[str, str, Dependant]]:
    for ctx in iter_route_contexts(app.routes):
        if isinstance(ctx.route, APIRoute):
            methods = ",".join(sorted(ctx.methods or ctx.route.methods or []))
            yield methods, ctx.path or ctx.route.path, ctx.route.dependant


def _levels(dep: Dependant) -> tuple[set[str], str]:
    levels: set[str] = set()
    perm = ""
    for d in _walk(dep):
        level = getattr(d.call, "riwaq_access", None)
        if level in VALID:
            levels.add(level)
        perm = getattr(d.call, "riwaq_permission", "") or perm
    return levels, perm


def routes_without_access(app: FastAPI) -> list[str]:
    return [f"{m} {p}" for m, p, dep in _api_routes(app) if not _levels(dep)[0]]


def route_access_table(app: FastAPI) -> list[tuple[str, str, str]]:
    rows = []
    for methods, path, dep in _api_routes(app):
        levels, perm = _levels(dep)
        rows.append((methods, path, "/".join(sorted(levels)) + (f":{perm}" if perm else "")))
    return rows
