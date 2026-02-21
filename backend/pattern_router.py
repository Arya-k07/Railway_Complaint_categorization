"""
Pattern Intelligence Router
============================
FastAPI APIRouter exposing the pattern-engine module as REST endpoints.

Mount this router in any FastAPI app with::

    from pattern_router import router as pattern_router
    app.include_router(pattern_router)

Endpoints
---------
GET  /pattern-analysis/health          — router health check
GET  /pattern-analysis/run             — run full pipeline, return all clusters
GET  /pattern-analysis/recurring       — recurring clusters only
GET  /pattern-analysis/emerging        — emerging clusters only
GET  /pattern-analysis/critical        — critical clusters only
GET  /pattern-analysis/summary         — aggregate counts + top cluster
POST /pattern-analysis/analyze         — analyze a user-supplied JSON payload
"""

import os
import sys
import logging
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

# ── Make sure the scripts package is importable ──────────────
_BASE = os.path.dirname(os.path.abspath(__file__))
if _BASE not in sys.path:
    sys.path.insert(0, _BASE)

from scripts.pattern_engine import (
    analyze_patterns,
    detect_recurring_patterns,
    detect_emerging_patterns,
    compute_risk_scores,
    build_pattern_summary,
    _normalise_df,
    RECURRING_ACTIVE_DAYS,
    RECURRING_MIN_COMPLAINTS,
    RECURRING_HIGH_SEV_COUNT,
    RECURRING_HIGH_SEV_MIN_DAYS,
    EMERGING_GROWTH_THRESHOLD,
    CRITICAL_RISK_THRESHOLD,
    W_SIZE, W_GROWTH, W_SEVERITY,
)

log = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────
# PATHS
# ──────────────────────────────────────────────────────────────
_DATA_OUT     = os.path.join(_BASE, "data", "output")
PROCESSED_CSV = os.path.join(_DATA_OUT, "backend_processed.csv")

# ──────────────────────────────────────────────────────────────
# ROUTER
# ──────────────────────────────────────────────────────────────
router = APIRouter(
    prefix="/pattern-analysis",
    tags=["Pattern Intelligence"],
)

# ──────────────────────────────────────────────────────────────
# PYDANTIC SCHEMAS
# ──────────────────────────────────────────────────────────────

class PatternClusterOut(BaseModel):
    """One row from the pattern-summary output."""
    cluster_id:              int
    dominant_category:       str
    total_complaints:        int
    active_days:             int
    high_severity_count:     Optional[int]   = None
    avg_severity:            float
    growth_rate:             float           # expressed as percentage (e.g. 52.2)
    risk_score:              float
    recurring_issue_flag:    bool
    emerging_pattern_flag:   bool
    critical_pattern_flag:   bool


class PatternResponse(BaseModel):
    total_clusters: int
    clusters:       List[PatternClusterOut]


class PatternSummaryOut(BaseModel):
    total_clusters:     int
    recurring_count:    int
    emerging_count:     int
    critical_count:     int
    top_risk_cluster:   Optional[PatternClusterOut]
    thresholds: Dict[str, Any]


class ComplaintRecord(BaseModel):
    """Single complaint record for the POST /analyze endpoint."""
    cluster_id:            int
    predicted_category:    str                = Field(default="Unknown")
    predicted_severity:    str                = Field(default="Low",
                                                      description="High | Medium | Low")
    created_at:            Optional[str]      = Field(default=None,
                                                      description="ISO datetime string")
    priority_flag:         Optional[str]      = None
    text:                  Optional[str]      = None


class AnalyzeRequest(BaseModel):
    complaints: List[ComplaintRecord] = Field(
        ...,
        min_length=1,
        description="List of complaint records to analyse.",
    )


# ──────────────────────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────────────────────
def _load_processed_csv() -> pd.DataFrame:
    """Load backend_processed.csv from disk; raise 503 on failure."""
    if not os.path.exists(PROCESSED_CSV):
        raise HTTPException(
            status_code=503,
            detail=f"Processed dataset not found: {PROCESSED_CSV}",
        )
    for enc in ("utf-8", "latin-1", "cp1252"):
        try:
            return pd.read_csv(PROCESSED_CSV, encoding=enc)
        except UnicodeDecodeError:
            continue
    raise HTTPException(status_code=500, detail="Cannot decode backend_processed.csv")


def _summary_to_clusters(summary: pd.DataFrame) -> List[PatternClusterOut]:
    """Convert a pattern-summary DataFrame to a list of Pydantic models."""
    clusters = []
    for _, row in summary.iterrows():
        clusters.append(PatternClusterOut(
            cluster_id           = int(row["cluster_id"]),
            dominant_category    = str(row.get("dominant_category", "Unknown")),
            total_complaints     = int(row.get("total_complaints", 0)),
            active_days          = int(row.get("active_days", 0)),
            high_severity_count  = int(row["high_severity_count"])
                                   if pd.notna(row.get("high_severity_count")) else None,
            avg_severity         = round(float(row.get("avg_severity", 1.0)), 3),
            growth_rate          = round(float(row.get("growth_rate", 0.0)) * 100, 2),
            risk_score           = round(float(row.get("risk_score", 0.0)), 4),
            recurring_issue_flag = bool(row.get("recurring_issue_flag", False)),
            emerging_pattern_flag= bool(row.get("emerging_pattern_flag", False)),
            critical_pattern_flag= bool(row.get("critical_pattern_flag", False)),
        ))
    return clusters


def _thresholds() -> Dict[str, Any]:
    return {
        "recurring": {
            "min_active_days":        RECURRING_ACTIVE_DAYS,
            "min_total_complaints":   RECURRING_MIN_COMPLAINTS,
            "high_severity_count":    RECURRING_HIGH_SEV_COUNT,
            "high_severity_min_days": RECURRING_HIGH_SEV_MIN_DAYS,
        },
        "emerging": {
            "growth_rate_threshold": f"> {EMERGING_GROWTH_THRESHOLD:.0%}",
        },
        "critical": {
            "risk_score_threshold": f"> {CRITICAL_RISK_THRESHOLD}",
        },
        "risk_weights": {
            "size":     W_SIZE,
            "growth":   W_GROWTH,
            "severity": W_SEVERITY,
        },
    }


# ──────────────────────────────────────────────────────────────
# ENDPOINTS
# ──────────────────────────────────────────────────────────────

# 1. Health
@router.get("/health", tags=["Pattern Intelligence"])
async def pattern_health():
    """Confirm the pattern-analysis router is reachable."""
    return {
        "status": "pattern-analysis router OK",
        "processed_csv_exists": os.path.exists(PROCESSED_CSV),
        "thresholds": _thresholds(),
    }


# 2. Run full pipeline (reads processed CSV from disk)
@router.get("/run", response_model=PatternResponse, tags=["Pattern Intelligence"])
async def run_pattern_analysis():
    """
    Run the full 4-step pattern-intelligence pipeline against the
    stored processed dataset and return all clusters ranked by risk score.

    Steps executed:
    1. Recurring pattern detection  (volume + duration + high-severity days)
    2. Emerging pattern detection   (3-day rolling growth rate)
    3. Risk score calculation       (composite weighted score)
    4. Pattern summary assembly     (dominant category, combined flags)
    """
    try:
        df      = _load_processed_csv()
        summary = analyze_patterns(df)
        clusters = _summary_to_clusters(summary)
        log.info(f"Pattern analysis complete: {len(clusters)} clusters")
        return PatternResponse(total_clusters=len(clusters), clusters=clusters)
    except HTTPException:
        raise
    except Exception as e:
        log.error(f"Pattern analysis error: {e}")
        raise HTTPException(status_code=500, detail=f"Pattern analysis failed: {str(e)}")


# 3. Recurring only
@router.get("/recurring", response_model=PatternResponse, tags=["Pattern Intelligence"])
async def get_recurring():
    """
    Return clusters flagged as **recurring**.

    A cluster is recurring when EITHER:
    - active_days ≥ 5  AND  total_complaints ≥ 50
    - high_severity_count ≥ 3  across ≥ 2 distinct dates
    """
    try:
        df      = _load_processed_csv()
        summary = analyze_patterns(df)
        filtered = summary[summary["recurring_issue_flag"] == True]
        clusters = _summary_to_clusters(filtered)
        return PatternResponse(total_clusters=len(clusters), clusters=clusters)
    except HTTPException:
        raise
    except Exception as e:
        log.error(f"Recurring patterns error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# 4. Emerging only
@router.get("/emerging", response_model=PatternResponse, tags=["Pattern Intelligence"])
async def get_emerging():
    """
    Return clusters flagged as **emerging** — peak 3-day rolling growth rate > 30%.

    These clusters represent rapidly escalating complaint areas that may
    indicate a new operational failure needing early intervention.
    """
    try:
        df      = _load_processed_csv()
        summary = analyze_patterns(df)
        filtered = summary[summary["emerging_pattern_flag"] == True].sort_values(
            "growth_rate", ascending=False
        )
        clusters = _summary_to_clusters(filtered)
        return PatternResponse(total_clusters=len(clusters), clusters=clusters)
    except HTTPException:
        raise
    except Exception as e:
        log.error(f"Emerging patterns error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# 5. Critical only
@router.get("/critical", response_model=PatternResponse, tags=["Pattern Intelligence"])
async def get_critical():
    """
    Return clusters flagged as **critical** — composite risk score > 0.60.

    Risk formula::

        risk = 0.5 × size_norm + 0.3 × growth_norm + 0.2 × severity_norm
    """
    try:
        df      = _load_processed_csv()
        summary = analyze_patterns(df)
        filtered = summary[summary["critical_pattern_flag"] == True]
        clusters = _summary_to_clusters(filtered)
        return PatternResponse(total_clusters=len(clusters), clusters=clusters)
    except HTTPException:
        raise
    except Exception as e:
        log.error(f"Critical patterns error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# 6. Aggregate summary
@router.get("/summary", response_model=PatternSummaryOut, tags=["Pattern Intelligence"])
async def get_pattern_summary():
    """
    Return a high-level summary of the pattern-intelligence report:

    - Count of recurring / emerging / critical clusters
    - The single highest-risk cluster
    - Active detection thresholds
    """
    try:
        df      = _load_processed_csv()
        summary = analyze_patterns(df)

        top_risk = None
        if not summary.empty:
            top_row  = summary.iloc[0]   # already sorted descending by risk_score
            top_risk = _summary_to_clusters(top_row.to_frame().T)[0]

        return PatternSummaryOut(
            total_clusters  = len(summary),
            recurring_count = int(summary["recurring_issue_flag"].sum()),
            emerging_count  = int(summary["emerging_pattern_flag"].sum()),
            critical_count  = int(summary["critical_pattern_flag"].sum()),
            top_risk_cluster= top_risk,
            thresholds      = _thresholds(),
        )
    except HTTPException:
        raise
    except Exception as e:
        log.error(f"Pattern summary error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# 7. Ad-hoc analysis on user-supplied data
@router.post("/analyze", response_model=PatternResponse, tags=["Pattern Intelligence"])
async def analyze_custom(request: AnalyzeRequest):
    """
    Run the full pattern-intelligence pipeline on a **user-supplied** list of
    complaint records — no CSV on disk required.

    Useful for:
    - Testing with a subset of complaints
    - Real-time analysis of incoming complaint batches
    - Frontend-driven drill-down on filtered data

    Each record must supply at minimum: ``cluster_id``, ``predicted_severity``.
    ``created_at`` is optional but enables emerging-trend detection.

    Returns all clusters ranked by risk score.
    """
    try:
        records = [r.dict() for r in request.complaints]
        df      = pd.DataFrame(records)
        summary = analyze_patterns(df)
        clusters = _summary_to_clusters(summary)
        log.info(
            f"Ad-hoc pattern analysis: {len(records)} complaints → "
            f"{len(clusters)} clusters"
        )
        return PatternResponse(total_clusters=len(clusters), clusters=clusters)
    except Exception as e:
        log.error(f"Ad-hoc analysis error: {e}")
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")
