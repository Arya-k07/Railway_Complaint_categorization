"""
Complaint Intelligence Layer — Indian Railways AI System
=========================================================
STANDALONE: reads train_converted_final.csv, writes new files only.
Touches NO existing file.

Modules:
  1. Priority Flagging    — Critical vs Normal per complaint
  2. Cluster Detection    — TF-IDF + KMeans (5-8 auto clusters)
  3. Trend Analysis       — daily / category / severity over time
  4. Visualisation        — 4 separate matplotlib plots (no seaborn)
  5. Urgent Case Alert    — "Emerging Critical Cluster" detection

Outputs:
  data/output/train_converted_intelligence.csv
  data/output/cluster_summary.csv
  data/plots/daily_volume.png
  data/plots/category_distribution.png
  data/plots/severity_distribution.png
  data/plots/cluster_distribution.png
"""

import re
import os
import warnings
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')           # non-interactive backend — safe on all systems
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

warnings.filterwarnings('ignore')

# ──────────────────────────────────────────────────────────────
# PATHS
# ──────────────────────────────────────────────────────────────
_SCRIPT_DIR  = os.path.dirname(os.path.abspath(__file__))
_DATA_OUT    = os.path.normpath(os.path.join(_SCRIPT_DIR, '..', 'data', 'output'))
_PLOTS_DIR   = os.path.normpath(os.path.join(_SCRIPT_DIR, '..', 'data', 'plots'))

INPUT_FILE   = os.path.join(_DATA_OUT, 'train_converted_final.csv')
INTEL_FILE   = os.path.join(_DATA_OUT, 'train_converted_intelligence.csv')
CLUSTER_FILE = os.path.join(_DATA_OUT, 'cluster_summary.csv')

TEXT_COLUMN  = 'text'

# ──────────────────────────────────────────────────────────────
# CRITICAL KEYWORDS  (for priority flagging)
# ──────────────────────────────────────────────────────────────
CRITICAL_KEYWORDS = [
    'emergency', 'accident', 'fire', 'assault',
    'unsafe', 'medical', 'theft', 'harassment',
]

# ──────────────────────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────────────────────
def banner(title: str) -> None:
    width = 60
    print("\n" + "=" * width)
    print(f"  {title}")
    print("=" * width)


def clean_text(text: str) -> str:
    """Lowercase, strip URLs, @mentions, punctuation, extra spaces."""
    if not isinstance(text, str) or not text.strip():
        return ""
    text = text.lower()
    text = re.sub(r'http\S+|www\S+', ' ', text)
    text = re.sub(r'@\w+', ' ', text)
    text = re.sub(r'[^a-z0-9\s]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


# ──────────────────────────────────────────────────────────────
# 0. DATA LOADING
# ──────────────────────────────────────────────────────────────
def load_data(filepath: str) -> pd.DataFrame:
    """Load CSV with UTF-8 / latin-1 fallback."""
    banner("LOADING DATA")
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Input file not found: {filepath}")

    try:
        df = pd.read_csv(filepath, encoding='utf-8')
    except UnicodeDecodeError:
        df = pd.read_csv(filepath, encoding='latin-1')

    print(f"  File    : {filepath}")
    print(f"  Records : {len(df):,}")
    print(f"  Columns : {df.columns.tolist()}")

    # Null safety on text column
    null_count = df[TEXT_COLUMN].isna().sum()
    if null_count:
        print(f"  Warning : {null_count} null values in '{TEXT_COLUMN}' — filled empty.")
    df[TEXT_COLUMN] = df[TEXT_COLUMN].fillna('')

    # Parse created_at
    df['created_at'] = pd.to_datetime(df['created_at'], errors='coerce')
    df['date']       = df['created_at'].dt.date

    return df


# ──────────────────────────────────────────────────────────────
# 1. PRIORITY FLAGGING
# ──────────────────────────────────────────────────────────────
def flag_priority(df: pd.DataFrame) -> pd.DataFrame:
    """
    Mark a complaint as 'Critical' if:
      - severity == 'High', OR
      - text contains any CRITICAL_KEYWORD (case-insensitive)
    Otherwise 'Normal'.
    """
    banner("STEP 1 — PRIORITY FLAGGING")

    lowered = df[TEXT_COLUMN].str.lower()

    keyword_hit = pd.Series(False, index=df.index)
    for kw in CRITICAL_KEYWORDS:
        keyword_hit |= lowered.str.contains(kw, na=False, regex=False)

    df['priority_flag'] = np.where(
        (df['severity'] == 'High') | keyword_hit,
        'Critical',
        'Normal'
    )

    critical_count = (df['priority_flag'] == 'Critical').sum()
    normal_count   = (df['priority_flag'] == 'Normal').sum()

    print(f"  Critical  : {critical_count:,}  ({critical_count/len(df)*100:.1f}%)")
    print(f"  Normal    : {normal_count:,}  ({normal_count/len(df)*100:.1f}%)")

    return df


# ──────────────────────────────────────────────────────────────
# 2. CLUSTER DETECTION
# ──────────────────────────────────────────────────────────────
def _best_k(tfidf_matrix, k_min: int = 5, k_max: int = 8) -> int:
    """
    Find the K in [k_min, k_max] with the highest silhouette score.
    Falls back to k_min if scoring fails.
    """
    best_k, best_score = k_min, -1.0
    sample = min(3000, tfidf_matrix.shape[0])   # silhouette is O(n²), cap it

    # Dense sample for silhouette (sparse → dense only on sample)
    idx    = np.random.choice(tfidf_matrix.shape[0], sample, replace=False)
    sample_matrix = tfidf_matrix[idx]

    for k in range(k_min, k_max + 1):
        try:
            km  = KMeans(n_clusters=k, random_state=42, n_init=10)
            lbl = km.fit_predict(tfidf_matrix)
            sil = silhouette_score(sample_matrix, lbl[idx], metric='euclidean')
            print(f"    k={k}  silhouette={sil:.4f}")
            if sil > best_score:
                best_k, best_score = k, sil
        except Exception:
            pass

    print(f"  Best k : {best_k}  (silhouette={best_score:.4f})")
    return best_k


def detect_clusters(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    TF-IDF + KMeans clustering.
    Returns (df with 'cluster_id', cluster_summary DataFrame).
    """
    banner("STEP 2 — CLUSTER DETECTION")

    cleaned = df[TEXT_COLUMN].apply(clean_text).tolist()

    print("  Building TF-IDF matrix...")
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        max_features=8000,
        min_df=2,
        sublinear_tf=True,
        strip_accents='unicode',
    )
    tfidf_matrix = vectorizer.fit_transform(cleaned)
    print(f"  TF-IDF shape : {tfidf_matrix.shape}")

    print("\n  Selecting optimal number of clusters...")
    best_k = _best_k(tfidf_matrix)

    print(f"\n  Fitting KMeans(k={best_k})...")
    km = KMeans(n_clusters=best_k, random_state=42, n_init=10)
    df['cluster_id'] = km.fit_predict(tfidf_matrix)

    # Top keywords per cluster
    feature_names  = vectorizer.get_feature_names_out()
    cluster_centers = km.cluster_centers_

    cluster_rows = []
    print("\n  Top keywords per cluster:")
    print("  " + "-" * 54)

    for cid in range(best_k):
        top_idx  = cluster_centers[cid].argsort()[-10:][::-1]
        top_kws  = ', '.join(feature_names[top_idx])
        count    = (df['cluster_id'] == cid).sum()
        dominant_cat = df.loc[df['cluster_id'] == cid, 'category'].mode()
        dominant_cat = dominant_cat.iloc[0] if not dominant_cat.empty else 'Unknown'

        print(f"  Cluster {cid} ({count:,} complaints) | {dominant_cat}")
        print(f"    Keywords: {top_kws}")

        cluster_rows.append({
            'cluster_id'       : cid,
            'complaint_count'  : count,
            'dominant_category': dominant_cat,
            'top_keywords'     : top_kws,
        })

    cluster_summary = pd.DataFrame(cluster_rows)
    return df, cluster_summary


# ──────────────────────────────────────────────────────────────
# 3. TREND ANALYSIS
# ──────────────────────────────────────────────────────────────
def analyse_trends(df: pd.DataFrame) -> None:
    """Print daily volume, category trend, and severity trend summaries."""
    banner("STEP 3 — TREND ANALYSIS")

    valid = df.dropna(subset=['date'])

    # Daily complaint volume
    daily = valid.groupby('date').size().reset_index(name='complaints')
    print(f"\n  Daily complaint volume (sample — last 7 days):")
    print(daily.tail(7).to_string(index=False))

    # Category trend — complaints per category per day
    cat_trend = (
        valid.groupby(['date', 'category'])
             .size()
             .unstack(fill_value=0)
    )
    print(f"\n  Category trend (total per category over date range):")
    print(cat_trend.sum().sort_values(ascending=False).to_string())

    # Severity trend — proportion per day
    sev_trend = (
        valid.groupby(['date', 'severity'])
             .size()
             .unstack(fill_value=0)
    )
    sev_pct = sev_trend.div(sev_trend.sum(axis=1), axis=0).mul(100).round(1)
    print(f"\n  Severity trend — mean daily % over period:")
    print(sev_pct.mean().sort_values(ascending=False).to_string())


# ──────────────────────────────────────────────────────────────
# 4. VISUALISATION
# ──────────────────────────────────────────────────────────────
def _save_figure(path: str) -> None:
    plt.tight_layout()
    plt.savefig(path, dpi=150, bbox_inches='tight')
    plt.close()
    print(f"  Saved → {path}")


def generate_plots(df: pd.DataFrame, plots_dir: str) -> None:
    """Generate 4 separate plots — no seaborn, no custom colours."""
    banner("STEP 4 — VISUALISATION")
    os.makedirs(plots_dir, exist_ok=True)

    valid = df.dropna(subset=['date'])

    # ── Plot 1: Daily complaint volume ──────────────────────────
    daily = valid.groupby('date').size().reset_index(name='complaints')
    daily['date'] = pd.to_datetime(daily['date'])
    daily = daily.sort_values('date')

    fig, ax = plt.subplots(figsize=(14, 5))
    ax.plot(daily['date'], daily['complaints'], linewidth=1.5, marker='o', markersize=3)
    ax.fill_between(daily['date'], daily['complaints'], alpha=0.15)
    ax.set_title('Daily Complaint Volume', fontsize=14, fontweight='bold')
    ax.set_xlabel('Date')
    ax.set_ylabel('Number of Complaints')
    ax.xaxis.set_major_locator(mticker.MaxNLocator(12))
    plt.xticks(rotation=45, ha='right')
    _save_figure(os.path.join(plots_dir, 'daily_volume.png'))

    # ── Plot 2: Category distribution ───────────────────────────
    cat_counts = df['category'].value_counts()

    fig, ax = plt.subplots(figsize=(10, 6))
    bars = ax.bar(cat_counts.index, cat_counts.values)
    ax.bar_label(bars, fmt='%d', padding=3, fontsize=9)
    ax.set_title('Category Distribution', fontsize=14, fontweight='bold')
    ax.set_xlabel('Category')
    ax.set_ylabel('Number of Complaints')
    plt.xticks(rotation=30, ha='right')
    _save_figure(os.path.join(plots_dir, 'category_distribution.png'))

    # ── Plot 3: Severity distribution ───────────────────────────
    sev_counts = df['severity'].value_counts().reindex(
        ['High', 'Medium', 'Low'], fill_value=0
    )

    fig, ax = plt.subplots(figsize=(7, 5))
    bars = ax.bar(sev_counts.index, sev_counts.values)
    ax.bar_label(bars, fmt='%d', padding=3, fontsize=10)
    ax.set_title('Severity Distribution', fontsize=14, fontweight='bold')
    ax.set_xlabel('Severity Level')
    ax.set_ylabel('Number of Complaints')
    _save_figure(os.path.join(plots_dir, 'severity_distribution.png'))

    # ── Plot 4: Cluster distribution ────────────────────────────
    cluster_counts = df['cluster_id'].value_counts().sort_index()

    fig, ax = plt.subplots(figsize=(9, 5))
    bars = ax.bar(
        [f"Cluster {i}" for i in cluster_counts.index],
        cluster_counts.values
    )
    ax.bar_label(bars, fmt='%d', padding=3, fontsize=9)
    ax.set_title('Cluster Distribution', fontsize=14, fontweight='bold')
    ax.set_xlabel('Cluster')
    ax.set_ylabel('Number of Complaints')
    plt.xticks(rotation=15, ha='right')
    _save_figure(os.path.join(plots_dir, 'cluster_distribution.png'))


# ──────────────────────────────────────────────────────────────
# 5. URGENT CASE DETECTION
# ──────────────────────────────────────────────────────────────
def detect_urgent_clusters(df: pd.DataFrame) -> None:
    """
    Flag "Emerging Critical Cluster" where:
      - More than 5 High-severity complaints
      - In the same cluster
      - On the same day
    """
    banner("STEP 5 — URGENT CASE DETECTION")

    high_df = df[df['severity'] == 'High'].dropna(subset=['date'])

    if high_df.empty:
        print("  No High-severity complaints — no urgent clusters detected.")
        return

    grouped = (
        high_df.groupby(['date', 'cluster_id'])
               .size()
               .reset_index(name='high_count')
    )
    emerging = grouped[grouped['high_count'] > 5].sort_values(
        'high_count', ascending=False
    )

    if emerging.empty:
        print("  No emerging critical clusters detected.")
        return

    print(f"\n  *** EMERGING CRITICAL CLUSTER ALERTS ***")
    print(f"  {len(emerging)} cluster-day combination(s) flagged:\n")
    print(f"  {'Date':<14}  {'Cluster':>8}  {'High Complaints':>16}")
    print("  " + "-" * 44)
    for _, row in emerging.iterrows():
        print(f"  {str(row['date']):<14}  {int(row['cluster_id']):>8}  {int(row['high_count']):>16}")
    print()

    # Mark in dataframe
    alert_keys = set(zip(emerging['date'].astype(str), emerging['cluster_id']))
    df['emerging_critical'] = df.apply(
        lambda r: 'Yes' if (
            str(r['date']), r['cluster_id']
        ) in alert_keys and r['severity'] == 'High' else 'No',
        axis=1
    )


# ──────────────────────────────────────────────────────────────
# 6. SAVE OUTPUTS
# ──────────────────────────────────────────────────────────────
def save_outputs(df: pd.DataFrame, cluster_summary: pd.DataFrame) -> None:
    """Save intelligence dataset and cluster summary. Touches no existing file."""
    banner("SAVING OUTPUTS")

    # Ensure 'emerging_critical' column exists (added only when clusters found)
    if 'emerging_critical' not in df.columns:
        df['emerging_critical'] = 'No'

    df.to_csv(INTEL_FILE, index=False, encoding='utf-8')
    print(f"  Intelligence dataset → {INTEL_FILE}")
    print(f"    Columns : {df.columns.tolist()}")
    print(f"    Records : {len(df):,}")

    cluster_summary.to_csv(CLUSTER_FILE, index=False, encoding='utf-8')
    print(f"\n  Cluster summary      → {CLUSTER_FILE}")
    print(cluster_summary.to_string(index=False))


# ──────────────────────────────────────────────────────────────
# 7. FINAL SUMMARY STATISTICS
# ──────────────────────────────────────────────────────────────
def print_summary(df: pd.DataFrame) -> None:
    banner("FINAL SUMMARY STATISTICS")

    total    = len(df)
    critical = (df['priority_flag'] == 'Critical').sum()
    high     = (df['severity'] == 'High').sum()
    emerging = (df.get('emerging_critical', pd.Series('No')) == 'Yes').sum()
    clusters = df['cluster_id'].nunique()
    date_range = f"{df['date'].min()} → {df['date'].max()}"

    print(f"  Total complaints          : {total:,}")
    print(f"  Critical priority         : {critical:,}  ({critical/total*100:.1f}%)")
    print(f"  High severity             : {high:,}  ({high/total*100:.1f}%)")
    print(f"  Emerging critical alerts  : {emerging:,}")
    print(f"  Clusters detected         : {clusters}")
    print(f"  Date range                : {date_range}")

    print(f"\n  Category breakdown:")
    for cat, cnt in df['category'].value_counts().items():
        print(f"    {cat:<25} {cnt:>5,}  ({cnt/total*100:.1f}%)")

    print(f"\n  Severity breakdown:")
    for sev, cnt in df['severity'].value_counts().reindex(
        ['High', 'Medium', 'Low'], fill_value=0
    ).items():
        print(f"    {sev:<10} {cnt:>5,}  ({cnt/total*100:.1f}%)")


# ──────────────────────────────────────────────────────────────
# MAIN
# ──────────────────────────────────────────────────────────────
def main():
    print("\n" + "=" * 60)
    print("  RAILWAY COMPLAINT INTELLIGENCE LAYER  v1.0")
    print("=" * 60)

    np.random.seed(42)

    # 0. Load
    df = load_data(INPUT_FILE)

    # 1. Priority flagging
    df = flag_priority(df)

    # 2. Clustering
    df, cluster_summary = detect_clusters(df)

    # 3. Trend analysis
    analyse_trends(df)

    # 4. Visualisation
    generate_plots(df, _PLOTS_DIR)

    # 5. Urgent cluster detection
    detect_urgent_clusters(df)

    # 6. Save outputs
    save_outputs(df, cluster_summary)

    # 7. Summary
    print_summary(df)

    banner("PIPELINE COMPLETE")
    print(f"  Intelligence CSV : {INTEL_FILE}")
    print(f"  Cluster CSV      : {CLUSTER_FILE}")
    print(f"  Plots directory  : {_PLOTS_DIR}\n")


if __name__ == '__main__':
    main()
