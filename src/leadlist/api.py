"""HTTP API. Contract: openapi.json is generated from these routes and checked into the repo (CI diff)."""

from __future__ import annotations

import hmac
import time
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel

from leadlist.models import RunConfig, RunState, RunStatus, SuppressionIn
from leadlist.pipeline import run_id_for
from leadlist.settings import Settings
from leadlist.store import ControlStore

REQUESTS = Histogram("http_request_duration_seconds", "HTTP latency", ["method", "route", "status"])
RUNS = Counter("runs_submitted_total", "Runs submitted", ["result"])


class Problem(BaseModel):
    type: str = "about:blank"
    title: str
    status: int
    detail: str | None = None


class Accepted(BaseModel):
    run_id: str
    state: RunState
    created: bool


def create_app(settings: Settings | None = None, enqueue=None) -> FastAPI:  # type: ignore[no-untyped-def]
    s = settings or Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    control = ControlStore(s.control_db)
    keys = s.keys()
    app = FastAPI(
        title="Lead List Builder API", version="1.0.0", responses={401: {"model": Problem}, 422: {"model": Problem}}
    )

    if enqueue is None:
        from leadlist.tasks import run_pipeline

        def enqueue(config_json: str) -> None:
            run_pipeline(config_json)

    def auth(x_api_key: Annotated[str | None, Header()] = None) -> None:
        if not x_api_key or not any(hmac.compare_digest(x_api_key, k) for k in keys):
            raise HTTPException(401, "Missing or unknown X-API-Key")

    @app.middleware("http")
    async def metrics(request: Request, call_next):  # type: ignore[no-untyped-def]
        t = time.perf_counter()
        response: Response = await call_next(request)
        route = request.scope.get("route")
        REQUESTS.labels(request.method, getattr(route, "path", "unmatched"), str(response.status_code)).observe(
            time.perf_counter() - t
        )
        return response

    @app.exception_handler(HTTPException)
    async def problem(_: Request, exc: HTTPException) -> JSONResponse:
        body = Problem(title=str(exc.detail), status=exc.status_code)
        return JSONResponse(body.model_dump(), status_code=exc.status_code, media_type="application/problem+json")

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        detail = "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())
        body = Problem(title="Invalid request", status=422, detail=detail)
        return JSONResponse(body.model_dump(), status_code=422, media_type="application/problem+json")

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics_endpoint() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.post("/v1/runs", status_code=202, dependencies=[Depends(auth)])
    def submit(config: RunConfig) -> Accepted:
        rid = run_id_for(config)
        created = control.create_run(rid, config.name, config.model_dump_json())
        status = control.get_run(rid)
        assert status is not None
        if created or status.state is RunState.FAILED:
            control.update_run(rid, state=RunState.QUEUED, error=None)
            enqueue(config.model_dump_json())
            RUNS.labels("queued").inc()
            return Accepted(run_id=rid, state=RunState.QUEUED, created=created)
        RUNS.labels("existing").inc()
        return Accepted(run_id=rid, state=status.state, created=False)

    @app.get("/v1/runs/{run_id}", dependencies=[Depends(auth)])
    def get_run(run_id: str) -> RunStatus:
        status = control.get_run(run_id)
        if not status:
            raise HTTPException(404, f"Run {run_id} not found")
        return status

    @app.get("/v1/runs/{run_id}/export", dependencies=[Depends(auth)], response_class=FileResponse)
    def export(run_id: str, format: Literal["xlsx", "csv"] = "xlsx") -> FileResponse:
        status = control.get_run(run_id)
        if not status:
            raise HTTPException(404, f"Run {run_id} not found")
        if status.state is not RunState.DONE:
            raise HTTPException(409, f"Run is {status.state.value}")
        path = Path(s.data_dir) / run_id / f"leads.{format}"
        if not path.exists():
            raise HTTPException(404, "Export file missing")
        return FileResponse(path, filename=f"leads-{run_id}.{format}")

    @app.post("/v1/suppressions", status_code=204, dependencies=[Depends(auth)])
    def suppress(item: SuppressionIn) -> Response:
        control.add_suppression(item.value, item.reason)
        return Response(status_code=204)

    return app
