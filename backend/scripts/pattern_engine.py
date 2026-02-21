"""
Pattern Engine
==============
Standalone, reusable pattern-intelligence module for railway complaint data.
Callable from FastAPI endpoints or any Python script.

Detectors
---------
1. Recurring Pattern Detection
2. Emerging Pattern Detection
3. Risk Score Calculation
4. Pattern Summary (combined output)

Entry point
-----------
    analyze_patterns(df: pd.DataFrame) -> pd.DataFrame

Expected DataFrame columns
--------------------------
    text                  str
    clean_text            str   (optional)
    predicted_category    str
    predicted_severity    str   High | Medium | Low
    cluster_id            int   (or coercible to int)
    created_at            str / datetime
    priority_flag         str   (optional)

All functions are pure (no side-effects, no file I/O).
"""

from __future__ import annotations

import warnings
from typing import Optional

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

# ──────────────────────────────────────────────────────────────
# CONSTANTS
# ──────────────────────────────────────────────────────────────
SEVERITY_MAP: dict[str, int] = {"Low": 1, "Medium": 2, "High": 3}

# Recurring thresholds
RECURRING_ACTIVE_DAYS        = 5
RECURRING_MIN_COMPLAINTS     = 50
RECURRING_HIGH_SEV_COUNT     = 3
RECURRING_HIGH_SEV_MIN_DAYS  = 2

# Emerging threshold
EMERGING_GROWTH_THRESHOLD    = 0.30   # 30 %

# Critical threshold
CRITICAL_RISK_THRESHOLD      = 0.60

# Risk weights
W_SIZE     = 0.5
W_GROWTH   = 0.3
W_SEVERITY = 0.2


# ──────────────────────────────────────────────────────────────
# INTERNAL HELPERS
# ──────────────────────────────────────────────────────────────
def _safe_div(numerator: float, denominator: float, default: float = 0.0) -> float:
    """Return numerator / denominator, or *default* on zero / NaN."""
    try:
        if denominator == 0 or pd.isna(denominator):
            return default
        return float(numerator) / float(denominator)
    except Exception:
        return default


def _minmax_norm(series: pd.Series) -> pd.Series:
    """
    Min-max normalise *series* to [0, 1].
    Returns an all-zero Series when min == max (no variance).
    """
    lo, hi = series.min(), series.max()
    if pd.isna(lo) or pd.isna(hi) or hi == lo:
        return pd.Series(0.0, index=series.index)
    return (series - lo) / (hi - lo)


def _normalise_df(df: pd.DataFrame) -> pd.DataFrame:
    """
    Validate and normalise the input DataFrame.

    - Coerce *created_at* to datetime (NaT on failure).
    - Add *_severity_score* column (int 1-3).
    - Add *_date* column (date part only, NaT-safe).
    """
    df = df.copy()

    # ── Date ──────────────────────────────────────────────────
    if "created_at" in df.columns:
        df["_date"] = pd.to_datetime(df["created_at"], errors="coerce").dt.normalize()
    elif "date" in df.columns:
        df["_date"] = pd.to_datetime(df["date"], errors="coerce").dt.normalize()
    else:
        df["_date"] = pd.NaT

    # ── Severity score ─────────────────────────────────────────
    sev_col = "predicted_severity" if "predicted_severity" in df.columns else "severity"
    df["_severity_score"] = (
        df[sev_col].map(SEVERITY_MAP).fillna(1).astype(int)
        if sev_col in df.columns
        else 1
    )

    # ── Category ───────────────────────────────────────────────
    df["_category"] = (
        df["predicted_category"]
        if "predicted_category" in df.columns
        else df.get("category", pd.Series("Unknown", index=df.index))
    )

    return df


# ──────────────────────────────────────────────────────────────
# 1. RECURRING PATTERN DETECTION
# ──────────────────────────────────────────────────────────────
def detect_recurring_patterns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Identify clusters with persistent, high-volume complaint activity.

    A cluster is flagged recurring when EITHER condition is met:

    Condition A — Volume + Duration:
        active_days >= 5  AND  total_complaints >= 50

    Condition B — Repeated High-Severity Days:
        high_severity_count >= 3  across >= 2 distinct dates

    Parameters
    ----------
    df : pd.DataFrame
        Normalised complaint DataFrame (output of ``_normalise_df``).

    Returns
    -------
    pd.DataFrame
        One row per cluster with columns:
        cluster_id, total_complaints, active_days,
        high_severity_count, recurring_issue_flag
    """
    records = []

    for cid, grp in df.groupby("cluster_id"):
        total       = len(grp)
        valid_dates = grp["_date"].dropna()
        active_days = int(valid_dates.nunique())

        high_sev_rows  = grp[grp["_severity_score"] == 3]
        high_sev_count = len(high_sev_rows)
        high_sev_days  = int(high_sev_rows["_date"].dropna().nunique())

        # Condition A
        cond_a = (active_days >= RECURRING_ACTIVE_DAYS and
                  total     >= RECURRING_MIN_COMPLAINTS)
        # Condition B
        cond_b = (high_sev_count >= RECURRING_HIGH_SEV_COUNT and
                  high_sev_days  >= RECURRING_HIGH_SEV_MIN_DAYS)

        records.append({
            "cluster_id":          cid,
            "total_complaints":    total,
            "active_days":         active_days,
            "high_severity_count": high_sev_count,
            "recurring_issue_flag": bool(cond_a or cond_b),
        })

    return pd.DataFrame(records)


# ──────────────────────────────────────────────────────────────
# 2. EMERGING PATTERN DETECTION
# ──────────────────────────────────────────────────────────────
def detect_emerging_patterns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Detect clusters with a sudden surge in complaint volume.

    Algorithm (per cluster):
      1. Build daily complaint counts.
      2. Fill gaps in the date range with 0 so rolling doesn't skip days.
      3. Compute 3-day rolling mean.
      4. Shift by 1 day → "previous window" average.
      5. growth_rate = max( (current - prev) / prev )  across all days.
      6. emerging_pattern_flag = True  if  peak growth_rate > 30 %.

    Parameters
    ----------
    df : pd.DataFrame
        Normalised complaint DataFrame (output of ``_normalise_df``).

    Returns
    -------
    pd.DataFrame
        One row per cluster with columns:
        cluster_id, growth_rate, emerging_pattern_flag
    """
    # Drop rows with no date so daily grouping is safe
    dfd = df.dropna(subset=["_date"]).copy()

    if dfd.empty:
        clusters = df["cluster_id"].unique()
        return pd.DataFrame({
            "cluster_id":          clusters,
            "growth_rate":         [0.0] * len(clusters),
            "emerging_pattern_flag": [False] * len(clusters),
        })

    # Daily counts per cluster
    daily = (
        dfd.groupby(["_date", "cluster_id"])
           .size()
           .reset_index(name="daily_count")
    )

    # Full date × cluster grid — fill gaps
    date_range  = pd.date_range(daily["_date"].min(), daily["_date"].max(), freq="D")
    cluster_ids = daily["cluster_id"].unique()
    full_index  = pd.MultiIndex.from_product(
        [date_range, cluster_ids], names=["_date", "cluster_id"]
    )
    daily = (
        daily
        .set_index(["_date", "cluster_id"])
        .reindex(full_index, fill_value=0)
        .reset_index()
    )

    # Rolling 3-day average & growth rate
    daily = daily.sort_values(["cluster_id", "_date"])
    daily["rolling_avg"] = (
        daily.groupby("cluster_id")["daily_count"]
             .transform(lambda s: s.rolling(3, min_periods=1).mean())
    )
    daily["prev_rolling_avg"] = daily.groupby("cluster_id")["rolling_avg"].shift(1)

    daily["day_growth"] = daily.apply(
        lambda r: _safe_div(
            r["rolling_avg"] - r["prev_rolling_avg"],
            r["prev_rolling_avg"],
            default=0.0,
        ),
        axis=1,
    )

    # Peak growth per cluster
    peak = (
        daily.groupby("cluster_id")["day_growth"]
             .max()
             .reset_index()
             .rename(columns={"day_growth": "growth_rate"})
    )
    peak["growth_rate"]         = peak["growth_rate"].fillna(0.0).round(4)
    peak["emerging_pattern_flag"] = peak["growth_rate"] > EMERGING_GROWTH_THRESHOLD

    return peak


# ──────────────────────────────────────────────────────────────
# 3. RISK SCORE CALCULATION
# ──────────────────────────────────────────────────────────────
def compute_risk_scores(
    base: pd.DataFrame,       # output of detect_recurring_patterns
    emerging: pd.DataFrame,   # output of detect_emerging_patterns
    df: pd.DataFrame,         # normalised complaint DataFrame
) -> pd.DataFrame:
    """
    Compute a composite risk score for each cluster.

    Formula
    -------
    ::

        risk_score = 0.5 × size_norm
                   + 0.3 × growth_norm
                   + 0.2 × severity_norm

    Where:
        size_norm     = min-max normalised total_complaints
        growth_norm   = min-max normalised growth_rate (negatives clamped to 0)
        severity_norm = (avg_severity - 1) / 2  →  Low=0, Medium=0.5, High=1

    Parameters
    ----------
    base : pd.DataFrame
        Output of ``detect_recurring_patterns``.
    emerging : pd.DataFrame
        Output of ``detect_emerging_patterns``.
    df : pd.DataFrame
        Normalised complaint DataFrame (for per-cluster avg severity).

    Returns
    -------
    pd.DataFrame
        *base* enriched with columns:
        avg_severity, growth_rate, emerging_pattern_flag,
        risk_score, critical_pattern_flag
    """
    result = base.copy()

    # ── Merge growth data ─────────────────────────────────────
    result = result.merge(
        emerging[["cluster_id", "growth_rate", "emerging_pattern_flag"]],
        on="cluster_id",
        how="left",
    )
    result["growth_rate"].fillna(0.0, inplace=True)
    result["emerging_pattern_flag"].fillna(False, inplace=True)

    # ── Average severity per cluster ──────────────────────────
    avg_sev = (
        df.groupby("cluster_id")["_severity_score"]
          .mean()
          .rename("avg_severity")
          .round(3)
    )
    result = result.merge(avg_sev, on="cluster_id", how="left")
    result["avg_severity"].fillna(1.0, inplace=True)

    # ── Normalised components ─────────────────────────────────
    size_norm     = _minmax_norm(result["total_complaints"])
    growth_norm   = _minmax_norm(result["growth_rate"].clip(lower=0))
    sev_norm      = ((result["avg_severity"] - 1) / 2).clip(0, 1)

    result["risk_score"] = (
        W_SIZE     * size_norm  +
        W_GROWTH   * growth_norm +
        W_SEVERITY * sev_norm
    ).fillna(0.0).round(4)

    result["critical_pattern_flag"] = result["risk_score"] > CRITICAL_RISK_THRESHOLD

    return result


# ──────────────────────────────────────────────────────────────
# 4. PATTERN SUMMARY
# ──────────────────────────────────────────────────────────────
def build_pattern_summary(
    scored: pd.DataFrame,   # output of compute_risk_scores
    df: pd.DataFrame,       # normalised complaint DataFrame
) -> pd.DataFrame:
    """
    Assemble the final pattern-summary DataFrame.

    Returns
    -------
    pd.DataFrame
        One row per cluster, sorted by risk_score descending.
        Columns:
            cluster_id, dominant_category, total_complaints,
            active_days, avg_severity, growth_rate, risk_score,
            recurring_issue_flag, emerging_pattern_flag,
            critical_pattern_flag
    """
    # Dominant category per cluster
    dom_cat = (
        df.groupby("cluster_id")["_category"]
          .agg(lambda s: s.mode().iloc[0] if not s.mode().empty else "Unknown")
          .rename("dominant_category")
    )

    summary = scored.merge(dom_cat, on="cluster_id", how="left")
    summary["dominant_category"].fillna("Unknown", inplace=True)

    cols = [
        "cluster_id",
        "dominant_category",
        "total_complaints",
        "active_days",
        "avg_severity",
        "growth_rate",
        "risk_score",
        "recurring_issue_flag",
        "emerging_pattern_flag",
        "critical_pattern_flag",
    ]
    # Keep only the requested columns (add any extras at the end)
    ordered = [c for c in cols if c in summary.columns]
    extras  = [c for c in summary.columns if c not in ordered]
    summary = summary[ordered + extras]

    return summary.sort_values("risk_score", ascending=False).reset_index(drop=True)


# ──────────────────────────────────────────────────────────────
# MAIN ENTRY POINT
# ──────────────────────────────────────────────────────────────
def analyze_patterns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Full pattern-intelligence pipeline.

    Runs all four detectors in sequence and returns the consolidated
    pattern-summary table.

    Parameters
    ----------
    df : pd.DataFrame
        Raw or pre-processed complaint DataFrame. Required columns::

            cluster_id, predicted_category, predicted_severity, created_at

        Optional columns (fall-backs used when absent):
            severity (alias for predicted_severity),
            category (alias for predicted_category),
            date     (alias for created_at)

    Returns
    -------
    pd.DataFrame
        One row per cluster with pattern intelligence columns.
        See ``build_pattern_summary`` for the full column list.

    Examples
    --------
    >>> import pandas as pd
    >>> from scripts.pattern_engine import analyze_patterns
    >>> df = pd.read_csv("data/output/backend_processed.csv")
    >>> summary = analyze_patterns(df)
    >>> print(summary)
    """
    if df is None or df.empty:
        return pd.DataFrame()

    # 0. Normalise input
    ndf = _normalise_df(df)

    # 1. Recurring detection
    recurring = detect_recurring_patterns(ndf)

    # 2. Emerging detection
    emerging = detect_emerging_patterns(ndf)

    # 3. Risk scoring
    scored = compute_risk_scores(recurring, emerging, ndf)

    # 4. Summary
    summary = build_pattern_summary(scored, ndf)

    return summary
