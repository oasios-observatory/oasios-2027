"""Local REST API router (FastAPI when available, stdlib WSGI fallback otherwise)."""

from __future__ import annotations

import json
from typing import Any, Callable, Optional
from urllib.parse import parse_qs

from api.security import (
    ApiAuthError,
    ApiForbiddenError,
    ApiRateLimitError,
    ApiSecurity,
)
from api.service import OASIOSApiService
from database.database import Database
from database.repositories.review_repository import ReviewValidationError


def _q_bool(params: dict[str, list[str]], key: str, default: bool) -> bool:
    vals = params.get(key)
    if not vals:
        return default
    return str(vals[0]).strip().lower() in ("1", "true", "yes")


def _q_int(params: dict[str, list[str]], key: str, default: int) -> int:
    vals = params.get(key)
    if not vals:
        return default
    try:
        return int(vals[0])
    except ValueError:
        return default


def _q_str(params: dict[str, list[str]], key: str) -> Optional[str]:
    vals = params.get(key)
    if not vals or not str(vals[0]).strip():
        return None
    return str(vals[0]).strip()


def dispatch_request(
    *,
    service: OASIOSApiService,
    security: ApiSecurity,
    method: str,
    path: str,
    query_string: str = "",
    headers: Optional[dict[str, str]] = None,
    body_bytes: bytes = b"",
) -> tuple[int, str, bytes]:
    """Dispatch an HTTP request and return (status_code, content_type, body_bytes)."""
    norm_headers = {k.lower(): v for k, v in (headers or {}).items()}
    params = parse_qs(query_string or "", keep_blank_values=False)

    try:
        role, token_fp = security.authenticate(
            authorization=norm_headers.get("authorization"),
            x_api_key=norm_headers.get("x-api-key"),
        )
    except ApiAuthError as exc:
        return (
            401,
            "application/json",
            json.dumps({"detail": str(exc)}).encode("utf-8"),
        )
    except ApiRateLimitError as exc:
        return (
            429,
            "application/json",
            json.dumps({"detail": str(exc)}).encode("utf-8"),
        )

    status_code = 200
    ctype = "application/json"
    out_bytes = b""

    try:
        clean_path = path.rstrip("/") or "/"
        upper_m = method.upper()

        parts = [p for p in clean_path.split("/") if p]
        resource_id = (
            parts[3]
            if len(parts) == 4 and parts[0] == "api" and parts[1] == "v1"
            else None
        )
        base_resource = (
            f"/api/v1/{parts[2]}"
            if len(parts) >= 3 and parts[0] == "api" and parts[1] == "v1"
            else clean_path
        )

        if upper_m == "GET" and clean_path == "/api/v1/health":
            out_bytes = json.dumps(service.health(), default=str).encode("utf-8")

        elif (
            upper_m == "GET"
            and base_resource == "/api/v1/scenarios"
            and len(parts) in (3, 4)
        ):
            payload = service.get_scenarios(
                item_id=resource_id or _q_str(params, "id"),
                generation_method=_q_str(params, "generation_method"),
                status=_q_str(params, "status"),
                include_rejected=_q_bool(params, "include_rejected", False),
                snapshot_id=_q_str(params, "snapshot_id"),
                limit=_q_int(params, "limit", 50),
                offset=_q_int(params, "offset", 0),
            )
            out_bytes = json.dumps(payload, default=str).encode("utf-8")

        elif (
            upper_m == "GET"
            and base_resource == "/api/v1/signals"
            and len(parts) in (3, 4)
        ):
            payload = service.get_signals(
                item_id=resource_id or _q_str(params, "id"),
                source_name=_q_str(params, "source_name"),
                classification=_q_str(params, "classification"),
                reviewed_only=_q_bool(params, "reviewed_only", True),
                snapshot_id=_q_str(params, "snapshot_id"),
                limit=_q_int(params, "limit", 50),
                offset=_q_int(params, "offset", 0),
            )
            out_bytes = json.dumps(payload, default=str).encode("utf-8")

        elif (
            upper_m == "GET"
            and base_resource == "/api/v1/indicators"
            and len(parts) in (3, 4)
        ):
            payload = service.get_indicators(
                item_id=resource_id or _q_str(params, "id"),
                status=_q_str(params, "status"),
                adequacy_status=_q_str(params, "adequacy_status"),
                snapshot_id=_q_str(params, "snapshot_id"),
                limit=_q_int(params, "limit", 50),
                offset=_q_int(params, "offset", 0),
            )
            out_bytes = json.dumps(payload, default=str).encode("utf-8")

        elif (
            upper_m == "GET"
            and base_resource == "/api/v1/hypotheses"
            and len(parts) in (3, 4)
        ):
            payload = service.get_hypotheses(
                item_id=resource_id or _q_str(params, "id"),
                status=_q_str(params, "status"),
                include_rejected=_q_bool(params, "include_rejected", False),
                snapshot_id=_q_str(params, "snapshot_id"),
                limit=_q_int(params, "limit", 50),
                offset=_q_int(params, "offset", 0),
            )
            out_bytes = json.dumps(payload, default=str).encode("utf-8")

        elif (
            upper_m == "GET"
            and base_resource == "/api/v1/claims"
            and len(parts) in (3, 4)
        ):
            payload = service.get_claims(
                item_id=resource_id or _q_str(params, "id"),
                status=_q_str(params, "status") or "all",
                assessed_by=_q_str(params, "assessed_by"),
                snapshot_id=_q_str(params, "snapshot_id"),
                limit=_q_int(params, "limit", 50),
                offset=_q_int(params, "offset", 0),
            )
            out_bytes = json.dumps(payload, default=str).encode("utf-8")

        elif (
            upper_m == "GET"
            and base_resource == "/api/v1/signposts"
            and len(parts) in (3, 4)
        ):
            payload = service.get_signposts(
                item_id=resource_id or _q_str(params, "id"),
                status=_q_str(params, "status"),
                snapshot_id=_q_str(params, "snapshot_id"),
                limit=_q_int(params, "limit", 50),
                offset=_q_int(params, "offset", 0),
            )
            out_bytes = json.dumps(payload, default=str).encode("utf-8")

        elif upper_m == "GET" and clean_path == "/api/v1/snapshots":
            payload = service.get_snapshots(
                limit=_q_int(params, "limit", 50),
                offset=_q_int(params, "offset", 0),
            )
            out_bytes = json.dumps(payload, default=str).encode("utf-8")

        elif upper_m == "GET" and clean_path == "/api/v1/exports/scenarios.csv":
            ctype = "text/csv; charset=utf-8"
            out_bytes = service.export_scenarios_csv(
                include_rejected=_q_bool(params, "include_rejected", False)
            ).encode("utf-8")

        elif upper_m == "GET" and clean_path == "/api/v1/exports/signposts.csv":
            ctype = "text/csv; charset=utf-8"
            out_bytes = service.export_signposts_csv().encode("utf-8")

        elif upper_m == "GET" and clean_path == "/api/v1/exports/report.pdf":
            ctype = "application/pdf"
            out_bytes = service.export_pdf_bytes(
                reviewed_only=_q_bool(params, "reviewed_only", True)
            )

        elif upper_m == "GET" and clean_path == "/api/v1/review/queue":
            security.require_reviewer(role)
            payload = service.get_review_queue(
                item_type=_q_str(params, "item_type"),
                include_rejected=_q_bool(params, "include_rejected", False),
                limit=_q_int(params, "limit", 50),
                offset=_q_int(params, "offset", 0),
            )
            out_bytes = json.dumps(payload, default=str).encode("utf-8")

        elif upper_m == "POST" and clean_path.startswith("/api/v1/review/"):
            security.require_reviewer(role)
            parts = clean_path.split("/")
            # /api/v1/review/{item_type}/{item_id}
            if len(parts) != 6:
                status_code = 404
                out_bytes = json.dumps({"detail": "Review route not found."}).encode(
                    "utf-8"
                )
            else:
                item_type, item_id = parts[4], parts[5]
                body = json.loads(body_bytes.decode("utf-8") or "{}")
                payload = service.submit_review(
                    item_type=item_type,
                    item_id=item_id,
                    decision=str(body.get("decision") or ""),
                    reviewer=str(body.get("reviewer") or ""),
                    annotation=str(body.get("annotation") or ""),
                )
                out_bytes = json.dumps(payload, default=str).encode("utf-8")

        elif upper_m in ("POST", "PUT", "PATCH", "DELETE"):
            status_code = 405
            out_bytes = json.dumps(
                {
                    "detail": "Data endpoints are read-only; only review endpoints accept POST."
                }
            ).encode("utf-8")
        else:
            status_code = 404
            out_bytes = json.dumps({"detail": "Endpoint not found."}).encode("utf-8")

    except ApiForbiddenError as exc:
        status_code = 403
        out_bytes = json.dumps({"detail": str(exc)}).encode("utf-8")
    except (ReviewValidationError, json.JSONDecodeError, ValueError) as exc:
        status_code = 422
        out_bytes = json.dumps({"detail": str(exc)}).encode("utf-8")
    finally:
        security.log_request(
            method=method.upper(),
            path=path,
            role=role,
            token_fp=token_fp,
            status_code=status_code,
        )

    return (status_code, ctype, out_bytes)


class OASIOSWsgiApp:
    """Dependency-free WSGI application for local serving and testing."""

    def __init__(
        self,
        database: Database,
        *,
        rate_limit_per_min: Optional[int] = None,
    ) -> None:
        self.service = OASIOSApiService(database)
        self.security = ApiSecurity(rate_limit_per_min=rate_limit_per_min)

    def __call__(
        self, environ: dict[str, Any], start_response: Callable[..., Any]
    ) -> list[bytes]:
        method = str(environ.get("REQUEST_METHOD") or "GET")
        path = str(environ.get("PATH_INFO") or "/")
        qs = str(environ.get("QUERY_STRING") or "")
        headers: dict[str, str] = {}
        if "HTTP_AUTHORIZATION" in environ:
            headers["authorization"] = str(environ["HTTP_AUTHORIZATION"])
        if "HTTP_X_API_KEY" in environ:
            headers["x-api-key"] = str(environ["HTTP_X_API_KEY"])
        try:
            length = int(environ.get("CONTENT_LENGTH") or 0)
        except ValueError:
            length = 0
        body = (
            environ["wsgi.input"].read(length)
            if length > 0 and "wsgi.input" in environ
            else b""
        )

        code, ctype, payload = dispatch_request(
            service=self.service,
            security=self.security,
            method=method,
            path=path,
            query_string=qs,
            headers=headers,
            body_bytes=body,
        )
        reason = {
            200: "200 OK",
            401: "401 Unauthorized",
            403: "403 Forbidden",
            404: "404 Not Found",
            405: "405 Method Not Allowed",
            422: "422 Unprocessable Entity",
            429: "429 Too Many Requests",
        }.get(code, f"{code} Error")
        start_response(
            reason,
            [("Content-Type", ctype), ("Content-Length", str(len(payload)))],
        )
        return [payload]


def create_api_app(
    database: Database, *, rate_limit_per_min: Optional[int] = None
) -> Any:
    """Create a FastAPI ASGI app if FastAPI is installed, otherwise return OASIOSWsgiApp."""
    wsgi = OASIOSWsgiApp(database, rate_limit_per_min=rate_limit_per_min)
    try:
        from fastapi import FastAPI, Request, Response

        from core.version import APP_VERSION
    except ImportError:
        return wsgi

    app = FastAPI(
        title="OASIOS Observatory API",
        version=APP_VERSION,
        docs_url=None,
        redoc_url=None,
    )

    @app.api_route(
        "/api/v1/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"]
    )
    async def _proxy(request: Request, full_path: str) -> Response:
        body = await request.body()
        code, ctype, payload = dispatch_request(
            service=wsgi.service,
            security=wsgi.security,
            method=request.method,
            path=f"/api/v1/{full_path}",
            query_string=request.url.query,
            headers=dict(request.headers),
            body_bytes=body,
        )
        return Response(content=payload, status_code=code, media_type=ctype)

    return app


def serve_api(
    *,
    db_path: Optional[str] = None,
    host: str = "127.0.0.1",
    port: int = 8000,
) -> None:
    """Run the local OASIOS API server bound to 127.0.0.1 by default."""
    db = Database(db_path or "data/oasios.db")
    db.initialize()
    try:
        try:
            import uvicorn

            app = create_api_app(db)
            if not isinstance(app, OASIOSWsgiApp):
                print(
                    f"Serving OASIOS FastAPI on http://{host}:{port} (Ctrl+C to stop)"
                )
                uvicorn.run(app, host=host, port=int(port))
                return
        except ImportError:
            pass
        from wsgiref.simple_server import make_server

        wsgi = OASIOSWsgiApp(db)
        print(f"Serving OASIOS local API on http://{host}:{port} (Ctrl+C to stop)")
        with make_server(host, int(port), wsgi) as httpd:
            httpd.serve_forever()
    finally:
        db.close()
