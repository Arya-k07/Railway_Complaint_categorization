"""
Cluster Interpretation & Automatic Labeling
=============================================
Converts numeric cluster_ids into human-readable pattern labels.
Extends existing clustering output — does NOT re-run clustering.

Input  : data/output/backend_processed.csv
         data/output/recurring_clusters_summary.csv
Outputs:
  - data/output/train_converted_intelligence_labeled.csv  (main df + cluster_label)
  - data/output/cluster_summary.csv                       (enriched cluster profile)

Usage:
  python scripts/cluster_interpreter.py
"""

import os
import re
import warnings
import numpy as np
import pandas as pd
from collections import Counter
from sklearn.feature_extraction.text import TfidfVectorizer

warnings.filterwarnings('ignore')

# ──────────────────────────────────────────────────────────────
# PATHS
# ──────────────────────────────────────────────────────────────
_SCRIPT_DIR     = os.path.dirname(os.path.abspath(__file__))
_BASE           = os.path.normpath(os.path.join(_SCRIPT_DIR, '..'))
_DATA_OUT       = os.path.join(_BASE, 'data', 'output')

INPUT_CSV       = os.path.join(_DATA_OUT, 'backend_processed.csv')
RECURRING_CSV   = os.path.join(_DATA_OUT, 'recurring_clusters_summary.csv')
LABELED_CSV     = os.path.join(_DATA_OUT, 'train_converted_intelligence_labeled.csv')
SUMMARY_CSV     = os.path.join(_DATA_OUT, 'cluster_summary.csv')

# ──────────────────────────────────────────────────────────────
# CONSTANTS
# ──────────────────────────────────────────────────────────────
TFIDF_MAX_FEATURES = 8000
TFIDF_NGRAM        = (1, 2)
TOP_N_TFIDF        = 10
TOP_N_FREQ         = 10

# Rule-based label map (dominant_category → cluster_label)
CATEGORY_LABEL_MAP = {
    'Delay Issues'      : 'Delay Pattern',
    'Cleanliness'       : 'Cleanliness Pattern',
    'Safety Concerns'   : 'Safety Risk Pattern',
    'Staff Behavior'    : 'Staff Conduct Issues',
    'Food Quality'      : 'Catering Quality Issues',
    'Ticketing Problems': 'Ticketing System Issues',
}
DEFAULT_LABEL = 'General Service Pattern'

# ──────────────────────────────────────────────────────────────
# STOPWORDS (inline)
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


# ──────────────────────────────────────────────────────────────
# MODULE 1 — DATA LOADING
# ──────────────────────────────────────────────────────────────
def load_data(path: str) -> pd.DataFrame:
    for enc in ('utf-8', 'latin-1', 'cp1252'):
        try:
            df = pd.read_csv(path, encoding=enc)
            print(f"[LOAD] {len(df):,} records  ·  {len(df.columns)} columns  ({enc})")
            return df
        except UnicodeDecodeError:
            continue
    raise RuntimeError(f"Cannot decode: {path}")


# ──────────────────────────────────────────────────────────────
# MODULE 2 — TEXT PREPARATION
# ──────────────────────────────────────────────────────────────
def _preprocess(text) -> str:
    """Lowercase, strip URLs/mentions/punctuation, remove stopwords."""
    if not isinstance(text, str) or not text.strip():
        return ''
    text = text.lower()
    text = re.sub(r'http\S+|www\S+', ' ', text)
    text = re.sub(r'@\w+', ' ', text)
    text = re.sub(r'[^a-z\s]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return ' '.join(w for w in text.split() if w not in _STOPWORDS and len(w) > 1)


def get_clean_column(df: pd.DataFrame) -> pd.Series:
    """
    Use existing clean_text if available and populated (avg len > 5 chars),
    otherwise derive from raw text column.
    """
    if 'clean_text' in df.columns:
        col = df['clean_text'].fillna('').astype(str).str.strip()
        if col.str.len().mean() > 5:
            print("[TEXT] Using existing 'clean_text' column.")
            return col
    print("[TEXT] Deriving clean_text from 'text' column.")
    return df['text'].fillna('').apply(_preprocess)


# ──────────────────────────────────────────────────────────────
# MODULE 3 — TF-IDF VECTORIZATION
# ──────────────────────────────────────────────────────────────
def fit_tfidf(clean_texts: pd.Series):
    """
    Fit TF-IDF on the corpus.
    Uses same settings as recurring_issue_detector.py for consistency.
    Returns (vectorizer, sparse_matrix).
    """
    vec = TfidfVectorizer(
        max_features=TFIDF_MAX_FEATURES,
        ngram_range=TFIDF_NGRAM,
        sublinear_tf=True,
        min_df=2,
    )
    matrix = vec.fit_transform(clean_texts)
    print(f"[TFIDF] Matrix  shape={matrix.shape}  vocab={len(vec.vocabulary_):,}")
    return vec, matrix


# ──────────────────────────────────────────────────────────────
# MODULE 4 — CLUSTER LABEL GENERATION (rule-based)
# ──────────────────────────────────────────────────────────────
def assign_cluster_label(dominant_category: str) -> str:
    """Map a dominant category to a human-readable cluster label."""
    return CATEGORY_LABEL_MAP.get(dominant_category, DEFAULT_LABEL)


# ──────────────────────────────────────────────────────────────
# MODULE 5 — MOST FREQUENT WORDS (raw frequency)
# ──────────────────────────────────────────────────────────────
def top_frequent_words(texts: pd.Series, n: int = TOP_N_FREQ) -> str:
    """
    Compute raw word frequency across all texts in a cluster.
    Returns comma-separated top-n words (stopwords already removed).
    """
    all_tokens: list[str] = []
    for t in texts:
        if isinstance(t, str):
            all_tokens.extend(t.split())
    if not all_tokens:
        return ''
    counter   = Counter(all_tokens)
    top_words = [w for w, _ in counter.most_common(n * 2) if len(w) > 1][:n]
    return ', '.join(top_words)


# ──────────────────────────────────────────────────────────────
# MODULE 6 — CLUSTER INTERPRETATION (main logic)
# ──────────────────────────────────────────────────────────────
def interpret_clusters(
    df: pd.DataFrame,
    clean_texts: pd.Series,
    vectorizer,
    tfidf_matrix,
    recurring_df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    For every cluster_id in df:
      - Extract mean TF-IDF score per term  → top 10 TF-IDF keywords
      - Compute raw word frequency          → top 10 frequent words
      - Identify dominant category
      - Assign human-readable cluster_label (rule-based)
      - Merge recurring_issue_flag + high_severity_count from recurring_df

    Returns:
        (updated_df, cluster_summary_df)
    """
    if 'cluster_id' not in df.columns:
        raise ValueError("'cluster_id' column not found in dataframe.")

    terms       = vectorizer.get_feature_names_out()
    cluster_ids = sorted(df['cluster_id'].dropna().unique())
    summary_rows = []

    for cid in cluster_ids:
        mask   = df['cluster_id'] == cid
        sub_df = df[mask]
        sub_idx = mask.values                    # boolean array for sparse indexing

        # ── TF-IDF keywords (mean score across cluster rows) ───────
        sub_matrix   = tfidf_matrix[sub_idx]
        mean_scores  = np.asarray(sub_matrix.mean(axis=0)).flatten()
        top_tfidf_idx = mean_scores.argsort()[::-1][:TOP_N_TFIDF]
        top_tfidf_kw  = ', '.join(terms[top_tfidf_idx])

        # ── Most frequent words (raw) ───────────────────────────────
        cluster_texts = clean_texts[mask]
        top_freq_kw   = top_frequent_words(cluster_texts, TOP_N_FREQ)

        # ── Dominant category ───────────────────────────────────────
        if 'category' in sub_df.columns and not sub_df['category'].dropna().empty:
            dom_cat = sub_df['category'].mode().iloc[0]
        else:
            dom_cat = 'Unknown'

        # ── Cluster label (rule-based) ──────────────────────────────
        label = assign_cluster_label(dom_cat)

        # ── Recurring flag + high severity (from recurring_df) ──────
        rec_row = recurring_df[recurring_df['cluster_id'] == cid]
        recurring_flag  = bool(rec_row['recurring_issue_flag'].iloc[0])  if not rec_row.empty else False
        high_sev_count  = int(rec_row['high_severity_count'].iloc[0])    if not rec_row.empty else 0

        summary_rows.append({
            'cluster_id'           : int(cid),
            'cluster_label'        : label,
            'total_complaints'     : int(mask.sum()),
            'dominant_category'    : dom_cat,
            'top_keywords'         : top_tfidf_kw,
            'most_frequent_words'  : top_freq_kw,
            'recurring_issue_flag' : recurring_flag,
            'high_severity_count'  : high_sev_count,
        })

    # Build summary dataframe
    summary_df = pd.DataFrame(summary_rows)

    # Map cluster_label back to main dataframe
    label_map        = summary_df.set_index('cluster_id')['cluster_label']
    df               = df.copy()
    df['cluster_label'] = df['cluster_id'].map(label_map)

    print(f"[INTERPRET] Labeled {len(cluster_ids)} clusters.")
    return df, summary_df


# ──────────────────────────────────────────────────────────────
# MODULE 7 — PRINT INTERPRETATION REPORT
# ──────────────────────────────────────────────────────────────
def print_report(summary_df: pd.DataFrame) -> None:
    sep = '-' * 56

    print()
    print('=' * 56)
    print('  CLUSTER INTERPRETATION REPORT')
    print('=' * 56)

    for _, row in summary_df.sort_values('cluster_id').iterrows():
        print(sep)
        print(f"  Cluster  : {int(row['cluster_id'])}")
        print(f"  Label    : {row['cluster_label']}")
        print(f"  Category : {row['dominant_category']}")
        print(f"  Complaints       : {int(row['total_complaints']):,}")
        print(f"  High Severity    : {int(row['high_severity_count'])}")
        print(f"  Recurring Cluster: {row['recurring_issue_flag']}")
        print()
        print("  Top TF-IDF Keywords:")
        for kw in row['top_keywords'].split(', '):
            print(f"      {kw}")
        print()
        print("  Most Frequent Words:")
        for w in row['most_frequent_words'].split(', '):
            print(f"      {w}")

    print(sep)

    # Summary table
    print()
    print('  SUMMARY TABLE')
    print()
    print(f"  {'ID':>4}  {'Label':<26}  {'Complaints':>10}  {'Recurring'}")
    print('  ' + '-' * 54)
    for _, row in summary_df.sort_values('cluster_id').iterrows():
        print(
            f"  {int(row['cluster_id']):>4}  "
            f"{row['cluster_label']:<26}  "
            f"{int(row['total_complaints']):>10}  "
            f"{'Yes' if row['recurring_issue_flag'] else 'No'}"
        )

    print()
    print('=' * 56)
    print()


# ──────────────────────────────────────────────────────────────
# MAIN PIPELINE
# ──────────────────────────────────────────────────────────────
def main():
    print()
    print('=' * 56)
    print('  CLUSTER INTERPRETER  —  START')
    print('=' * 56)
    print()

    # 1. Load main dataset
    df = load_data(INPUT_CSV)

    # 2. Load recurring cluster summary (for recurring_issue_flag + high_severity_count)
    recurring_df = load_data(RECURRING_CSV)
    print(f"[LOAD] {len(recurring_df)} cluster profiles loaded from recurring summary.")

    # 3. Prepare clean text
    clean_texts = get_clean_column(df)

    # 4. Fit TF-IDF
    vectorizer, tfidf_matrix = fit_tfidf(clean_texts)

    # 5. Interpret clusters
    df, summary_df = interpret_clusters(
        df, clean_texts, vectorizer, tfidf_matrix, recurring_df
    )

    # 6. Print report
    print_report(summary_df)

    # 7. Save enriched cluster_summary.csv
    summary_df.to_csv(SUMMARY_CSV, index=False, encoding='utf-8')
    print(f"[SAVE] cluster_summary.csv → {SUMMARY_CSV}")

    # 8. Save labeled main dataset
    df.to_csv(LABELED_CSV, index=False, encoding='utf-8')
    print(f"[SAVE] Labeled dataset    → {LABELED_CSV}")

    # 9. Final stats
    print()
    print(f"[DONE] {len(df):,} complaints labeled across {df['cluster_id'].nunique()} clusters.")
    print(f"[DONE] Unique cluster labels: {sorted(df['cluster_label'].dropna().unique())}")
    print()


if __name__ == '__main__':
    main()
