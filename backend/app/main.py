"""FastAPI entrypoint for the Security-Hardened Campus Lost & Found Platform."""

from __future__ import annotations

import logging
import shutil
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import (
    CAMPUS_LOCATIONS,
    CORS_ORIGINS,
    DATA_DIR,
    REDACTED_DIR,
    VALID_CATEGORIES,
)
from app.routers import found, lost, reception, stats, verify
from app.seed import seed_database

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Remove any legacy public /uploads directory so unredacted photos never sit in static folders
    legacy_uploads = DATA_DIR / "uploads"
    if legacy_uploads.exists():
        shutil.rmtree(legacy_uploads, ignore_errors=True)
    seed_database(force=False)
    yield


app = FastAPI(
    title="CampusFind AI — Hardened Campus Lost & Found Platform",
    description="Security-hardened multi-agent Lost & Found platform powered by FastAPI, LangGraph, OpenCLIP, and Gemini 2.5 Flash.",
    version="2.0.0",
    lifespan=lifespan,
)

# Strict CORS allowlist (never '*')
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-Reception-Token"],
)

# ONLY blurred/redacted previews are mounted publicly.
# Private unredacted photos live in PRIVATE_ORIGINALS_DIR and require authenticated Reception access.
app.mount("/redacted", StaticFiles(directory=str(REDACTED_DIR)), name="redacted")

app.include_router(found.router)
app.include_router(lost.router)
app.include_router(verify.router)
app.include_router(reception.router)
app.include_router(stats.router)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "categories": VALID_CATEGORIES,
        "locations": CAMPUS_LOCATIONS,
    }
