"""Thin FastAPI adapter over the shared framework-free router (local dev only)."""

from __future__ import annotations

import os
import uuid
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from app.config import load_settings
from app.models import json_dumps
from app.router import dispatch
from app.service import BlanketService
from app.store.local_store import LocalStore
from seed_data import get_seed_bundles, get_seed_shelters


def create_app() -> FastAPI:
    os.environ.setdefault("USE_LOCAL_STORE", "true")
    settings = load_settings()

    if settings.use_local_store:
        store = LocalStore()
        store.seed(get_seed_bundles(), get_seed_shelters(), reset=True)
    else:
        from app.store.dynamo_store import DynamoStore

        store = DynamoStore(settings)

    service = BlanketService(store=store, settings=settings)

    api = FastAPI(title="Blanket Run API (Local Adapter)", version="1.0.0")
    origins = [o.strip() for o in settings.allowed_origins.split(",") if o.strip()] or ["*"]
    api.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-Id"],
    )

    @api.api_route("/{full_path:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"])
    async def proxy(request: Request, full_path: str) -> Response:
        req_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        raw_body = (await request.body()).decode("utf-8")
        query = dict(request.query_params)
        headers = dict(request.headers)
        status_code, payload = dispatch(
            service=service,
            method=request.method,
            path="/" + full_path,
            query=query,
            raw_body=raw_body,
            headers=headers,
            request_id=req_id,
        )
        if status_code == 204:
            return Response(status_code=204, headers={"X-Request-Id": req_id})
        return Response(
            content=json_dumps(payload),
            status_code=status_code,
            media_type="application/json",
            headers={"X-Request-Id": req_id},
        )

    api.state.service = service
    return api


app = create_app()
