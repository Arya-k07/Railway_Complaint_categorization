"""
Pattern Intelligence API
========================
Standalone FastAPI application for the Pattern Intelligence module.

Runs independently on port 8001 so it does not conflict with the main
Railway Complaint Intelligence API (port 8000).

Endpoints
---------
GET  /                                 — health check
GET  /pattern-analysis/health          — router health + active thresholds
GET  /pattern-analysis/run             — full pipeline, all clusters
GET  /pattern-analysis/recurring       — recurring clusters only
GET  /pattern-analysis/emerging        — emerging clusters only
GET  /pattern-analysis/critical        — critical clusters only
GET  /pattern-analysis/summary         — aggregate counts + top cluster
POST /pattern-analysis/analyze         — analyze a user-supplied payload

Usage
-----
    python pattern_api.py
    uvicorn pattern_api:app --host 0.0.0.0 --port 8001 --reload

Interactive docs
----------------
    http://localhost:8001/docs       (Swagger UI)
    http://localhost:8001/redoc      (ReDoc)
"""

import logging

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from pattern_router import router as pattern_router

# ──────────────────────────────────────────────────────────────
# LOGGING
# ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────
# APP
# ──────────────────────────────────────────────────────────────
app = FastAPI(
    title="Railway Pattern Intelligence API",
    description=(
        "Detects recurring, emerging, and critical complaint patterns "
        "from railway passenger data using a pandas-only pipeline.\n\n"
        "**Pattern types detected:**\n"
        "- **Recurring** — persistent high-volume clusters "
        "(active_days ≥ 5 AND complaints ≥ 50, OR repeated high-severity days)\n"
        "- **Emerging**  — clusters with 3-day rolling growth rate > 30%\n"
        "- **Critical**  — composite risk score > 0.60 "
        "(0.5×size + 0.3×growth + 0.2×severity)"
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS — allow all origins (React dev server on any port)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ──────────────────────────────────────────────────────────────
# INCLUDE ROUTER
# ──────────────────────────────────────────────────────────────
app.include_router(pattern_router)


# ──────────────────────────────────────────────────────────────
# ROOT HEALTH CHECK
# ──────────────────────────────────────────────────────────────
@app.get("/", tags=["Health"])
async def root():
    """Top-level health check."""
    return {
        "status": "Pattern Intelligence API running",
        "docs":   "http://localhost:8001/docs",
        "endpoints": [
            "GET  /pattern-analysis/health",
            "GET  /pattern-analysis/run",
            "GET  /pattern-analysis/recurring",
            "GET  /pattern-analysis/emerging",
            "GET  /pattern-analysis/critical",
            "GET  /pattern-analysis/summary",
            "POST /pattern-analysis/analyze",
        ],
    }


# ──────────────────────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    uvicorn.run(
        "pattern_api:app",
        host="0.0.0.0",
        port=8001,
        reload=True,
        log_level="info",
    )
