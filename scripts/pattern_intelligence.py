"""
Pattern Intelligence Engine
============================
Part 1: Recurring Pattern Detection   (cluster size threshold)
Part 2: Emerging Trend Detection      (rolling 3-day growth rate)
Part 3: High-Risk Pattern Scoring     (composite risk score)

IMPORTANT: Does NOT touch preprocessing, classifiers, severity tagger, or
           clustering. Reads from backend_processed.csv + cluster_summary.csv,
           enriches cluster_summary.csv, and saves a new risk-scored CSV.

Inputs : data/output/backend_processed.csv
         data/output/cluster_summary.csv
Outputs:
  - data/output/cluster_summary.csv                          (enriched in-place)
  - data/output/train_converted_intelligence_risk_scored.csv

Usage:
  python scripts/pattern_intelligence.py
"""

import os
import warnings
import numpy as np
import pandas as pd

warnings.filterwarnings('ignore')

# ──────────────────────────────────────────────────────────────
# PATHS
# ──────────────────────────────────────────────────────────────
_SCRIPT_DIR  = os.path.dirname(os.path.abspath(__file__))
_BASE        = os.path.normpath(os.path.join(_SCRIPT_DIR, '..'))
_DATA_OUT    = os.path.join(_BASE, 'data', 'output')

INPUT_CSV    = os.path.join(_DATA_OUT, 'backend_processed.csv')
SUMMARY_CSV  = os.path.join(_DATA_OUT, 'cluster_summary.csv')
RISK_CSV     = os.path.join(_DATA_OUT, 'train_converted_intelligence_risk_scored.csv')

# ──────────────────────────────────────────────────────────────
# CONSTANTS
# ──────────────────────────────────────────────────────────────
RECURRING_THRESHOLD  = 0.10   # cluster accounts for > 10% of all complaints
EMERGING_THRESHOLD   = 0.30   # 30% growth in 3-day rolling average
CRITICAL_THRESHOLD   = 0.60   # risk score above this → critical

SEVERITY_MAP = {'Low': 1, 'Medium': 2, 'High': 3}

# Risk score weights
W_SIZE     = 0.5
W_GROWTH   = 0.3
W_SEVERITY = 0.2


# ──────────────────────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────────────────────
def _load(path: str, label: str) -> pd.DataFrame:
    for enc in ('utf-8', 'latin-1', 'cp1252'):
        try:
            df = pd.read_csv(path, encoding=enc)
            print(f"[LOAD] {label}: {len(df):,} rows · {len(df.columns)} cols  ({enc})")
            return df
        except UnicodeDecodeError:
            continue
    raise RuntimeError(f"Cannot decode: {path}")


def _safe_div(a, b, default=0.0):
    """Division that returns `default` instead of inf/nan."""
    try:
        if b == 0 or pd.isna(b):
            return default
        return a / b
    except Exception:
        return default


def _minmax(series: pd.Series) -> pd.Series:
    """Min-max normalise to [0, 1]; returns all-zero if range is zero."""
    lo, hi = series.min(), series.max()
    if hi == lo:
        return pd.Series(0.0, index=series.index)
    return (series - lo) / (hi - lo)


# ──────────────────────────────────────────────────────────────
# PART 1 — RECURRING PATTERN DETECTION
# ──────────────────────────────────────────────────────────────
def detect_recurring_patterns(
    df: pd.DataFrame,
    summary: pd.DataFrame,
) -> pd.DataFrame:
    """
    Flag clusters whose complaint share exceeds RECURRING_THRESHOLD (10%).

    Adds columns to summary:
        cluster_percentage        float  (0–1)
        recurring_pattern_flag    bool
    """
    total = len(df)
    size_map = df['cluster_id'].value_counts().to_dict()

    summary = summary.copy()
    summary['cluster_percentage'] = (
        summary['cluster_id']
        .map(size_map)
        .fillna(0)
        .astype(float)
        / total
    )
    summary['recurring_pattern_flag'] = (
        summary['cluster_percentage'] > RECURRING_THRESHOLD
    )

    # ── Print ──────────────────────────────────────────────────
    recurring = summary[summary['recurring_pattern_flag']]
    print(f"\n[PART 1] Recurring pattern clusters : {len(recurring)} / {len(summary)}")
    print(f"         (threshold: cluster share > {RECURRING_THRESHOLD:.0%})")

    if not recurring.empty:
        top3 = recurring.nlargest(3, 'total_complaints')
        print("         Top 3 by size:")
        for _, row in top3.iterrows():
            lbl = row.get('cluster_label', f"Cluster {int(row['cluster_id'])}")
            print(
                f"           Cluster {int(row['cluster_id'])} · "
                f"{lbl} · "
                f"{row['cluster_percentage']:.1%} · "
                f"{int(row['total_complaints']):,} complaints"
            )

    return summary


# ──────────────────────────────────────────────────────────────
# PART 2 — EMERGING TREND DETECTION
# ──────────────────────────────────────────────────────────────
def detect_emerging_patterns(
    df: pd.DataFrame,
    summary: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Detect sudden growth in cluster activity using a rolling 3-day window.

    Algorithm per cluster:
      1. Build daily complaint counts (date × cluster_id).
      2. Compute 3-day rolling mean.
      3. Shift rolling mean by 1 period → "previous window".
      4. growth_rate = (current_avg − prev_avg) / prev_avg
      5. Peak growth_rate across all days = cluster growth_rate.
      6. Flag if peak growth_rate > EMERGING_THRESHOLD.

    Adds to summary:
        growth_rate               float
        emerging_pattern_flag     bool

    Adds to df:
        daily_growth_rate         float  (per-row daily growth rate of its cluster)
    """
    df = df.copy()

    # ── Normalise date column ──────────────────────────────────
    df['_date'] = pd.to_datetime(
        df['date'] if 'date' in df.columns else df['created_at'],
        errors='coerce'
    ).dt.normalize()

    # ── Daily counts per cluster ──────────────────────────────
    daily = (
        df.groupby(['_date', 'cluster_id'])
          .size()
          .reset_index(name='daily_count')
    )

    # Build full date × cluster grid so rolling doesn't skip gaps
    date_range  = pd.date_range(daily['_date'].min(), daily['_date'].max(), freq='D')
    cluster_ids = daily['cluster_id'].unique()
    full_index  = pd.MultiIndex.from_product(
        [date_range, cluster_ids], names=['_date', 'cluster_id']
    )
    daily = (
        daily
        .set_index(['_date', 'cluster_id'])
        .reindex(full_index, fill_value=0)
        .reset_index()
    )

    # ── Rolling 3-day mean per cluster ─────────────────────────
    daily = daily.sort_values(['cluster_id', '_date'])
    daily['rolling_avg'] = (
        daily.groupby('cluster_id')['daily_count']
             .transform(lambda s: s.rolling(3, min_periods=1).mean())
    )
    daily['prev_rolling_avg'] = daily.groupby('cluster_id')['rolling_avg'].shift(1)

    daily['growth_rate'] = daily.apply(
        lambda r: _safe_div(
            r['rolling_avg'] - r['prev_rolling_avg'],
            r['prev_rolling_avg'],
            default=0.0,
        ),
        axis=1,
    )

    # ── Per-cluster peak growth rate ─────────────────────────
    peak_growth = (
        daily.groupby('cluster_id')['growth_rate']
             .max()
             .rename('growth_rate')
    )

    summary = summary.copy()
    summary['growth_rate'] = (
        summary['cluster_id']
        .map(peak_growth)
        .fillna(0.0)
    )
    summary['emerging_pattern_flag'] = summary['growth_rate'] > EMERGING_THRESHOLD

    # ── Map per-row daily growth_rate ─────────────────────────
    row_growth = (
        daily[['_date', 'cluster_id', 'growth_rate']]
        .rename(columns={'growth_rate': 'daily_growth_rate'})
    )
    df = df.merge(row_growth, on=['_date', 'cluster_id'], how='left')
    df['daily_growth_rate'] = df['daily_growth_rate'].fillna(0.0)
    df = df.drop(columns=['_date'])

    # ── Print ──────────────────────────────────────────────────
    emerging = summary[summary['emerging_pattern_flag']]
    print(f"\n[PART 2] Emerging pattern clusters  : {len(emerging)} / {len(summary)}")
    print(f"         (threshold: peak growth rate > {EMERGING_THRESHOLD:.0%})")

    if not emerging.empty:
        for _, row in emerging.sort_values('growth_rate', ascending=False).iterrows():
            lbl = row.get('cluster_label', f"Cluster {int(row['cluster_id'])}")
            print(
                f"           Cluster {int(row['cluster_id'])} · "
                f"{lbl} · "
                f"growth_rate={row['growth_rate']:+.1%}"
            )
    else:
        print("         No clusters exceeded the emerging pattern threshold.")

    return summary, df


# ──────────────────────────────────────────────────────────────
# PART 3 — HIGH-RISK PATTERN SCORING
# ──────────────────────────────────────────────────────────────
def compute_cluster_risk_scores(
    df: pd.DataFrame,
    summary: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Composite risk score per cluster:

        risk_score =
            (cluster_size_norm  × 0.5) +
            (growth_rate_norm   × 0.3) +
            (avg_severity_score × 0.2)

    Severity mapping: Low=1  Medium=2  High=3
    Normalised avg_severity: (avg - 1) / 2  so it sits in [0,1].

    Adds to summary:
        avg_severity              float
        risk_score                float  (0–1, guaranteed no NaN)
        critical_pattern_flag     bool

    Adds to df:
        severity_score            int    (1 / 2 / 3)
        risk_score                float  (cluster-level score per row)
    """
    df = df.copy()

    # ── Per-row severity score ─────────────────────────────────
    df['severity_score'] = df['severity'].map(SEVERITY_MAP).fillna(1).astype(int)

    # ── Average severity per cluster ──────────────────────────
    avg_sev = (
        df.groupby('cluster_id')['severity_score']
          .mean()
          .rename('avg_severity_raw')
    )

    summary = summary.copy()
    summary['avg_severity'] = (
        summary['cluster_id']
        .map(avg_sev)
        .fillna(1.0)
        .round(3)
    )

    # ── Normalised components ──────────────────────────────────
    size_norm     = _minmax(summary['cluster_percentage'])           # already 0-1 range
    growth_norm   = _minmax(summary['growth_rate'].clip(lower=0))   # cap negatives at 0
    avg_sev_norm  = ((summary['avg_severity'] - 1) / 2).clip(0, 1)  # Low=0, High=1

    summary['risk_score'] = (
        W_SIZE     * size_norm +
        W_GROWTH   * growth_norm +
        W_SEVERITY * avg_sev_norm
    ).fillna(0.0).round(4)

    summary['critical_pattern_flag'] = summary['risk_score'] > CRITICAL_THRESHOLD

    # ── Map risk_score back to main df ─────────────────────────
    risk_map = summary.set_index('cluster_id')['risk_score']
    df['risk_score'] = df['cluster_id'].map(risk_map).fillna(0.0).round(4)

    # ── Print ──────────────────────────────────────────────────
    critical = summary[summary['critical_pattern_flag']]
    print(f"\n[PART 3] Critical pattern clusters  : {len(critical)} / {len(summary)}")
    print(f"         (threshold: risk_score > {CRITICAL_THRESHOLD})")

    if not critical.empty:
        for _, row in critical.sort_values('risk_score', ascending=False).iterrows():
            lbl = row.get('cluster_label', f"Cluster {int(row['cluster_id'])}")
            print(
                f"           Cluster {int(row['cluster_id'])} · "
                f"{lbl} · "
                f"risk={row['risk_score']:.4f}"
            )

    return summary, df


# ──────────────────────────────────────────────────────────────
# INTELLIGENCE REPORT
# ──────────────────────────────────────────────────────────────
def print_intelligence_report(summary: pd.DataFrame) -> None:
    sep = '-' * 52
    print()
    print('=' * 52)
    print('  PATTERN INTELLIGENCE REPORT')
    print('=' * 52)

    for _, row in summary.sort_values('risk_score', ascending=False).iterrows():
        cid = int(row['cluster_id'])
        lbl = row.get('cluster_label', f'Cluster {cid}')
        print(sep)
        print(f"  Cluster {cid}")
        print(f"  Label          : {lbl}")
        print(f"  Size           : {row['cluster_percentage']:.1%}  "
              f"({int(row['total_complaints']):,} complaints)")
        print(f"  Growth Rate    : {row['growth_rate']:+.1%}")
        print(f"  Avg Severity   : {row['avg_severity']:.2f}  "
              f"(Low=1, Medium=2, High=3)")
        print(f"  Risk Score     : {row['risk_score']:.4f}")
        print("  Flags:")
        print(f"      Recurring  : {bool(row['recurring_pattern_flag'])}")
        print(f"      Emerging   : {bool(row['emerging_pattern_flag'])}")
        print(f"      Critical   : {bool(row['critical_pattern_flag'])}")

    print(sep)

    # ── Condensed table ─────────────────────────────────────
    print()
    print(f"  {'ID':>3}  {'Label':<26}  {'Size':>6}  {'Growth':>7}  "
          f"{'Risk':>6}  Flags")
    print('  ' + '-' * 62)
    for _, row in summary.sort_values('risk_score', ascending=False).iterrows():
        flags = ''
        if row['recurring_pattern_flag']: flags += 'R'
        if row['emerging_pattern_flag']:  flags += 'E'
        if row['critical_pattern_flag']:  flags += 'C'
        if not flags: flags = '-'
        lbl = str(row.get('cluster_label', ''))[:26]
        print(
            f"  {int(row['cluster_id']):>3}  {lbl:<26}  "
            f"{row['cluster_percentage']:>6.1%}  "
            f"{row['growth_rate']:>+7.1%}  "
            f"{row['risk_score']:>6.4f}  "
            f"{flags}"
        )

    print()
    print("  Legend: R=Recurring  E=Emerging  C=Critical")
    print('=' * 52)
    print()


# ──────────────────────────────────────────────────────────────
# FINALISE SUMMARY COLUMN ORDER
# ──────────────────────────────────────────────────────────────
_SUMMARY_COLS = [
    'cluster_id',
    'cluster_label',
    'total_complaints',
    'cluster_percentage',
    'dominant_category',
    'top_keywords',
    'most_frequent_words',
    'avg_severity',
    'growth_rate',
    'risk_score',
    'high_severity_count',
    'recurring_issue_flag',        # from cluster_interpreter (cluster-level)
    'recurring_pattern_flag',      # Part 1 (size-based)
    'emerging_pattern_flag',       # Part 2 (growth-based)
    'critical_pattern_flag',       # Part 3 (risk-based)
]

def _reorder_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Keep all required columns in specified order; append any extras."""
    ordered = [c for c in _SUMMARY_COLS if c in df.columns]
    extras  = [c for c in df.columns if c not in ordered]
    return df[ordered + extras]


# ──────────────────────────────────────────────────────────────
# MAIN PIPELINE
# ──────────────────────────────────────────────────────────────
def main():
    print()
    print('=' * 52)
    print('  PATTERN INTELLIGENCE ENGINE  —  START')
    print('=' * 52)
    print()

    # 1. Load data
    df      = _load(INPUT_CSV,  'backend_processed.csv')
    summary = _load(SUMMARY_CSV, 'cluster_summary.csv')

    # 2. Part 1 — Recurring pattern detection
    summary = detect_recurring_patterns(df, summary)

    # 3. Part 2 — Emerging trend detection
    summary, df = detect_emerging_patterns(df, summary)

    # 4. Part 3 — Risk scoring
    summary, df = compute_cluster_risk_scores(df, summary)

    # 5. Intelligence report
    print_intelligence_report(summary)

    # 6. Reorder summary columns and save
    summary = _reorder_summary(summary)
    summary.to_csv(SUMMARY_CSV, index=False, encoding='utf-8')
    print(f"[SAVE] cluster_summary.csv          → {SUMMARY_CSV}")

    # 7. Save risk-scored main dataset
    df.to_csv(RISK_CSV, index=False, encoding='utf-8')
    print(f"[SAVE] risk-scored dataset          → {RISK_CSV}")

    # 8. Final stats
    n_rec  = int(summary['recurring_pattern_flag'].sum())
    n_eme  = int(summary['emerging_pattern_flag'].sum())
    n_crit = int(summary['critical_pattern_flag'].sum())
    print()
    print(f"[DONE]  Recurring  : {n_rec} clusters")
    print(f"[DONE]  Emerging   : {n_eme} clusters")
    print(f"[DONE]  Critical   : {n_crit} clusters")
    print(f"[DONE]  Flagged rows in output CSV: {len(df):,}")
    print()


if __name__ == '__main__':
    main()
