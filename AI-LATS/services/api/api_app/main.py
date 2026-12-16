"""AI-LATS FastAPI application entry point."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api_app.api.v1.router import api_v1_router
from api_app.middleware.request_id import RequestIdMiddleware


def create_app() -> FastAPI:
    app = FastAPI(
        title="AI-LATS Research Workstation API",
        version="0.2.0",
        description=(
            "Research prototype REST API for AI-Assisted Low-ADC Tumour Subregion "
            "Identification and Radiotherapy Dose Optimisation. Not for clinical use."
        ),
    )

    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "X-Request-ID",
            "X-AI-LATS-Notice",
            "X-Artifact-ID",
            "X-Artifact-SHA256",
            "Accept-Ranges",
            "Content-Range",
            "Content-Length",
        ],
    )

    app.include_router(api_v1_router)
    return app


app = create_app()
