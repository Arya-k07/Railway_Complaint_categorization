"""
Recurring Issue Cluster Detector
=================================
Detects recurring complaint themes over time and flags persistent
systemic issues in the railway complaints dataset.

Input  : data/output/backend_processed.csv
Outputs:
  - data/output/backend_processed.csv        (+ recurring_issue_flag column)
  - data/output/recurring_clusters_summary.csv
  - data/plots/recurring_cluster_distribution.png

Definition of a Recurring Cluster:
  - Appears on >= 5 different calendar days
  - AND total complaints >= 50
  - OR contains >= 3 High severity complaints spread across multiple days

Usage:
  python scripts/recurring_issue_detector.py
"""

import os
import re
import warnings
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import silhouette_score

warnings.filterwarnings('ignore')

# ──────────────────────────────────────────────────────────────
# PATHS
# ──────────────────────────────────────────────────────────────
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_BASE       = os.path.normpath(os.path.join(_SCRIPT_DIR, '..'))
_DATA_OUT   = os.path.join(_BASE, 'data', 'output')
_PLOTS_DIR  = os.path.join(_BASE, 'data', 'plots')

INPUT_CSV   = os.path.join(_DATA_OUT, 'backend_processed.csv')
OUTPUT_CSV  = os.path.join(_DATA_OUT, 'backend_processed.csv')        # in-place update
SUMMARY_CSV = os.path.join(_DATA_OUT, 'recurring_clusters_summary.csv')
PLOT_PATH   = os.path.join(_PLOTS_DIR, 'recurring_cluster_distribution.png')

os.makedirs(_PLOTS_DIR, exist_ok=True)

# ──────────────────────────────────────────────────────────────
# CONSTANTS
# ──────────────────────────────────────────────────────────────
RANDOM_STATE       = 42
TFIDF_MAX_FEATURES = 8000
TFIDF_NGRAM        = (1, 2)
K_MIN, K_MAX       = 5, 9        # silhouette search range
TOP_N_KEYWORDS     = 10

# Recurring cluster thresholds
MIN_ACTIVE_DAYS    = 5           # must appear on at least this many distinct days
MIN_COMPLAINTS     = 50          # total complaint count threshold
HIGH_SEV_DAYS      = 2           # High severity spread across at least this many days
MIN_HIGH_SEV       = 3           # minimum High severity complaints

# ──────────────────────────────────────────────────────────────
# MODULE 1 — DATA LOADING
# ──────────────────────────────────────────────────────────────
def load_data(path: str) -> pd.DataFrame:
    for enc in ('utf-8', 'latin-1', 'cp1252'):
        try:
            df = pd.read_csv(path, encoding=enc)
            print(f"[LOAD] {len(df):,} records loaded ({enc})")
            return df
        except UnicodeDecodeError:
            continue
    raise RuntimeError(f"Cannot decode file: {path}")


# ──────────────────────────────────────────────────────────────
# MODULE 2 — TEXT PREPROCESSING
# ──────────────────────────────────────────────────────────────
_STOPWORDS = {
    'i','me','my','myself','we','our','ours','ourselves','you','your','yours',
    'yourself','yourselves','he','him','his','himself','she','her','hers',
    'herself','it','its','itself','they','them','their','theirs','themselves',
    'what','which','who','whom','this','that','these','those','am','is','are',
    'was','were','be','been','being','have','has','had','having','do','does',
    'did','doing','a','an','the','and','but','if','or','because','as','until',
    'while','of','at','by','for','with','about','against','between','into',
    'through','during','before','after','above','below','to','from','up','down',
    'in','out','on','off','over','under','again','further','then','once',
    'here','there','when','where','why','how','all','both','each','few','more',
    'most','other','some','such','no','nor','not','only','own','same','so',
    'than','too','very','s','t','can','will','just','don','should','now','d',
    'll','m','o','re','ve','y','ain','ma','rt','amp','via',
}

def _clean(text) -> str:
    if not isinstance(text, str) or not text.strip():
        return ''
    text = text.lower()
    text = re.sub(r'http\S+|www\S+', ' ', text)
    text = re.sub(r'@\w+', ' ', text)
    text = re.sub(r'[^a-z\s]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return ' '.join(
        w for w in text.split() if w not in _STOPWORDS and len(w) > 1
    )


def prepare_text_column(df: pd.DataFrame) -> pd.Series:
    """
    Use existing clean_text if available and populated,
    otherwise re-derive it from the raw text column.
    """
    if 'clean_text' in df.columns:
        filled = df['clean_text'].fillna('').astype(str).str.strip()
        if filled.str.len().mean() > 5:          # already usable
            print("[TEXT] Using existing 'clean_text' column.")
            return filled
    print("[TEXT] Deriving clean_text from 'text' column.")
    return df['text'].fillna('').apply(_clean)


# ──────────────────────────────────────────────────────────────
# MODULE 3 — TF-IDF VECTORIZATION
# ──────────────────────────────────────────────────────────────
def build_tfidf(texts: pd.Series):
    """
    Fit a TF-IDF vectorizer (max_features=8000, ngram_range=(1,2)).
    Returns (vectorizer, sparse_matrix).
    """
    vec = TfidfVectorizer(
        max_features=TFIDF_MAX_FEATURES,
        ngram_range=TFIDF_NGRAM,
        sublinear_tf=True,
        min_df=2,
    )
    matrix = vec.fit_transform(texts)
    print(f"[TFIDF] Matrix shape: {matrix.shape}")
    return vec, matrix


# ──────────────────────────────────────────────────────────────
# MODULE 4 — KMEANS CLUSTERING (dynamic k via silhouette)
# ──────────────────────────────────────────────────────────────
def choose_best_k(matrix, k_min: int, k_max: int) -> int:
    """Select optimal k in [k_min, k_max] by silhouette score."""
    print(f"[CLUSTER] Searching best k in [{k_min}, {k_max}]...")
    scores = {}
    sample = min(5000, matrix.shape[0])
    rng    = np.random.default_rng(RANDOM_STATE)
    idx    = rng.choice(matrix.shape[0], sample, replace=False)
    sub    = matrix[idx]
    for k in range(k_min, k_max + 1):
        km  = KMeans(n_clusters=k, random_state=RANDOM_STATE, n_init=10)
        lbl = km.fit_predict(sub)
        sc  = silhouette_score(sub, lbl, sample_size=min(2000, sample))
        scores[k] = sc
        print(f"         k={k}  silhouette={sc:.4f}")
    best_k = max(scores, key=scores.get)
    print(f"[CLUSTER] Best k={best_k}  (score={scores[best_k]:.4f})")
    return best_k


def run_kmeans(matrix, k: int) -> np.ndarray:
    km = KMeans(n_clusters=k, random_state=RANDOM_STATE, n_init=10)
    labels = km.fit_predict(matrix)
    print(f"[CLUSTER] KMeans k={k} done.")
    return labels


# ──────────────────────────────────────────────────────────────
# MODULE 5 — CLUSTER PROFILING
# ──────────────────────────────────────────────────────────────
def get_top_keywords(vectorizer, tfidf_matrix, cluster_mask, n: int = 10) -> str:
    """
    Extract top-n TF-IDF keywords for a cluster
    by summing term weights for all rows in the cluster.
    """
    sub     = tfidf_matrix[cluster_mask]
    scores  = np.asarray(sub.sum(axis=0)).flatten()
    terms   = vectorizer.get_feature_names_out()
    top_idx = scores.argsort()[::-1][:n]
    return ', '.join(terms[top_idx])


def profile_clusters(
    df: pd.DataFrame,
    vectorizer,
    tfidf_matrix,
    cluster_ids: np.ndarray,
) -> pd.DataFrame:
    """
    For each cluster compute:
      total_complaints, dominant_category, top_keywords,
      active_days, high_severity_count, high_severity_days
    Returns a summary DataFrame.
    """
    df = df.copy()
    df['_cluster'] = cluster_ids

    # Ensure date column is string-normalised
    if 'date' in df.columns:
        df['_date'] = pd.to_datetime(df['date'], errors='coerce').dt.date
    elif 'created_at' in df.columns:
        df['_date'] = pd.to_datetime(df['created_at'], errors='coerce').dt.date
    else:
        df['_date'] = pd.NaT

    rows = []
    n_clusters = int(cluster_ids.max()) + 1

    for cid in range(n_clusters):
        mask     = cluster_ids == cid
        sub_df   = df[mask]
        mask_arr = mask  # boolean array for tfidf indexing

        total     = int(mask.sum())
        dom_cat   = (
            sub_df['category'].mode().iloc[0]
            if 'category' in sub_df.columns and not sub_df['category'].dropna().empty
            else 'Unknown'
        )
        top_kw    = get_top_keywords(vectorizer, tfidf_matrix, mask_arr, TOP_N_KEYWORDS)
        act_days  = int(sub_df['_date'].nunique()) if '_date' in sub_df.columns else 0

        # High severity stats
        if 'severity' in sub_df.columns:
            high_sub    = sub_df[sub_df['severity'] == 'High']
            high_count  = int(len(high_sub))
            high_days   = int(high_sub['_date'].nunique()) if '_date' in high_sub.columns else 0
        else:
            high_count  = 0
            high_days   = 0

        rows.append({
            'cluster_id'          : cid,
            'total_complaints'    : total,
            'dominant_category'   : dom_cat,
            'top_keywords'        : top_kw,
            'active_days'         : act_days,
            'high_severity_count' : high_count,
            '_high_severity_days' : high_days,   # internal, used for flagging
        })

    summary_df = pd.DataFrame(rows)
    print(f"[PROFILE] Profiled {n_clusters} clusters.")
    return summary_df


# ──────────────────────────────────────────────────────────────
# MODULE 6 — RECURRING CLUSTER FLAGGING
# ──────────────────────────────────────────────────────────────
def flag_recurring_clusters(summary_df: pd.DataFrame) -> pd.DataFrame:
    """
    A cluster is 'recurring' if:
      (active_days >= MIN_ACTIVE_DAYS  AND  total_complaints >= MIN_COMPLAINTS)
      OR
      (high_severity_count >= MIN_HIGH_SEV  AND  _high_severity_days >= HIGH_SEV_DAYS)
    """
    crit_volume = (
        (summary_df['active_days']          >= MIN_ACTIVE_DAYS) &
        (summary_df['total_complaints']     >= MIN_COMPLAINTS)
    )
    crit_high = (
        (summary_df['high_severity_count']  >= MIN_HIGH_SEV) &
        (summary_df['_high_severity_days']  >= HIGH_SEV_DAYS)
    )
    summary_df['recurring_issue_flag'] = (crit_volume | crit_high)
    return summary_df


# ──────────────────────────────────────────────────────────────
# MODULE 7 — PRINT SUMMARY
# ──────────────────────────────────────────────────────────────
def print_summary(summary_df: pd.DataFrame) -> None:
    print()
    print("=" * 65)
    print("  RECURRING ISSUE CLUSTER DETECTION — SUMMARY")
    print("=" * 65)

    recurring    = summary_df[summary_df['recurring_issue_flag'] == True]
    non_recurring = summary_df[summary_df['recurring_issue_flag'] == False]

    print(f"  Total clusters          : {len(summary_df)}")
    print(f"  Recurring clusters      : {len(recurring)}")
    print(f"  Non-recurring clusters  : {len(non_recurring)}")
    print()

    if recurring.empty:
        print("  No recurring clusters detected.")
        print("=" * 65)
        return

    top3 = recurring.nlargest(3, 'active_days')
    print("  TOP 3 MOST PERSISTENT RECURRING CLUSTERS:")
    print()

    for rank, (_, row) in enumerate(top3.iterrows(), start=1):
        print(f"  #{rank}  Cluster {int(row['cluster_id'])}")
        print(f"      Category      : {row['dominant_category']}")
        print(f"      Total         : {int(row['total_complaints'])} complaints")
        print(f"      Active Days   : {int(row['active_days'])} days")
        print(f"      High Severity : {int(row['high_severity_count'])}")
        print(f"      Keywords      : {row['top_keywords']}")
        print()

    print()
    print("  ALL RECURRING CLUSTERS:")
    print(f"  {'Cluster':>8}  {'Complaints':>10}  {'Active Days':>11}  {'High Sev':>8}  Category")
    print("  " + "-" * 60)
    for _, row in recurring.sort_values('active_days', ascending=False).iterrows():
        print(
            f"  {int(row['cluster_id']):>8}  "
            f"{int(row['total_complaints']):>10}  "
            f"{int(row['active_days']):>11}  "
            f"{int(row['high_severity_count']):>8}  "
            f"{row['dominant_category']}"
        )
    print("=" * 65)
    print()


# ──────────────────────────────────────────────────────────────
# MODULE 8 — PLOT
# ──────────────────────────────────────────────────────────────
def generate_plot(summary_df: pd.DataFrame, output_path: str) -> None:
    """
    Bar chart: total_complaints per cluster,
    colour-coded by recurring_issue_flag.
    Saved to output_path.
    """
    df = summary_df.sort_values('cluster_id')

    fig, axes = plt.subplots(1, 2, figsize=(14, 6))
    fig.suptitle('Recurring Issue Cluster Analysis', fontsize=14)

    # ── Left: complaint count per cluster ──────────────────
    ax1     = axes[0]
    colours = [
        '#d62728' if flag else '#aec7e8'
        for flag in df['recurring_issue_flag']
    ]
    bars = ax1.bar(
        df['cluster_id'].astype(str),
        df['total_complaints'],
        color=colours,
        edgecolor='black',
        linewidth=0.5,
    )
    ax1.set_title('Total Complaints per Cluster')
    ax1.set_xlabel('Cluster ID')
    ax1.set_ylabel('Number of Complaints')

    # Legend
    from matplotlib.patches import Patch
    legend_elements = [
        Patch(facecolor='#d62728', edgecolor='black', label='Recurring'),
        Patch(facecolor='#aec7e8', edgecolor='black', label='Non-Recurring'),
    ]
    ax1.legend(handles=legend_elements, loc='upper right')

    # Value labels on bars
    for bar in bars:
        h = bar.get_height()
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            h + 5,
            str(int(h)),
            ha='center', va='bottom', fontsize=8,
        )

    # ── Right: active days per cluster ─────────────────────
    ax2 = axes[1]
    ax2.bar(
        df['cluster_id'].astype(str),
        df['active_days'],
        color=colours,
        edgecolor='black',
        linewidth=0.5,
    )
    ax2.axhline(
        y=MIN_ACTIVE_DAYS,
        color='red', linestyle='--', linewidth=1.2,
        label=f'Threshold ({MIN_ACTIVE_DAYS} days)',
    )
    ax2.set_title('Active Days per Cluster')
    ax2.set_xlabel('Cluster ID')
    ax2.set_ylabel('Unique Calendar Days')
    ax2.legend(loc='upper right')

    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close()
    print(f"[PLOT] Saved → {output_path}")


# ──────────────────────────────────────────────────────────────
# MAIN PIPELINE
# ──────────────────────────────────────────────────────────────
def main():
    print()
    print("=" * 65)
    print("  RECURRING ISSUE DETECTOR  —  START")
    print("=" * 65)
    print()

    # 1. Load data
    df = load_data(INPUT_CSV)

    # 2. Prepare text
    clean_texts = prepare_text_column(df)

    # 3. TF-IDF
    vectorizer, tfidf_matrix = build_tfidf(clean_texts)

    # 4. Clustering (use existing cluster_id if already present, else run KMeans)
    if 'cluster_id' in df.columns and df['cluster_id'].notna().all():
        n_existing = int(df['cluster_id'].nunique())
        print(f"[CLUSTER] 'cluster_id' already present ({n_existing} clusters). Re-clustering with max_features=8000...")

    best_k      = choose_best_k(tfidf_matrix, K_MIN, K_MAX)
    cluster_ids = run_kmeans(tfidf_matrix, best_k)
    df['cluster_id'] = cluster_ids     # overwrite with fresh 8000-feature clusters

    # 5. Profile clusters
    summary_df = profile_clusters(df, vectorizer, tfidf_matrix, cluster_ids)

    # 6. Flag recurring clusters
    summary_df = flag_recurring_clusters(summary_df)

    # 7. Map recurring_issue_flag back to main dataframe
    cluster_to_flag = summary_df.set_index('cluster_id')['recurring_issue_flag']
    df['recurring_issue_flag'] = df['cluster_id'].map(cluster_to_flag)

    # 8. Print summary
    print_summary(summary_df)

    # 9. Save recurring_clusters_summary.csv (drop internal helper column)
    export_summary = summary_df.drop(columns=['_high_severity_days']).copy()
    export_summary.to_csv(SUMMARY_CSV, index=False, encoding='utf-8')
    print(f"[SAVE] Summary → {SUMMARY_CSV}")

    # 10. Save updated backend_processed.csv
    df.to_csv(OUTPUT_CSV, index=False, encoding='utf-8')
    print(f"[SAVE] Updated data → {OUTPUT_CSV}")

    # 11. Generate plot
    generate_plot(summary_df, PLOT_PATH)

    # 12. Final stats
    n_recurring     = int(summary_df['recurring_issue_flag'].sum())
    n_flagged_rows  = int(df['recurring_issue_flag'].sum())
    print()
    print(f"[DONE] Recurring clusters   : {n_recurring} / {len(summary_df)}")
    print(f"[DONE] Flagged complaints   : {n_flagged_rows:,} / {len(df):,} "
          f"({100 * n_flagged_rows / len(df):.1f}%)")
    print()


if __name__ == '__main__':
    main()
