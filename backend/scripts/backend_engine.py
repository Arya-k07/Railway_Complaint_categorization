"""
Backend Engine — AI Complaint Intelligence System (Indian Railways)
====================================================================
STANDALONE: reads train_converted_intelligence.csv only.
Touches NO existing file. All outputs are new files.

Deliverables:
  1. Text Preprocessing Pipeline
  2. Category Classification Model   → category_model.pkl
  3. Severity Tagging Model          → severity_model.pkl
  4. Clustering + Visualization      → 4 separate .png plots
  5. Evaluation Metrics              → printed to console
  6. Output Dataset                  → backend_processed.csv

Author  : Production-ready implementation
Seed    : 42 (fully reproducible)
"""

import os
import re
import pickle
import warnings
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.cluster import KMeans
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    accuracy_score, f1_score,
    classification_report, confusion_matrix,
    ConfusionMatrixDisplay
)

warnings.filterwarnings('ignore')

# ──────────────────────────────────────────────────────────────────
# PATHS  — resolved from script location; works from any cwd
# ──────────────────────────────────────────────────────────────────
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_DATA_OUT   = os.path.normpath(os.path.join(_SCRIPT_DIR, '..', 'data', 'output'))
_MODELS_DIR = os.path.normpath(os.path.join(_SCRIPT_DIR, '..', 'data', 'models'))
_PLOTS_DIR  = os.path.normpath(os.path.join(_SCRIPT_DIR, '..', 'data', 'plots'))

INPUT_FILE   = os.path.join(_DATA_OUT, 'train_converted_intelligence.csv')
OUTPUT_FILE  = os.path.join(_DATA_OUT, 'backend_processed.csv')
CAT_MODEL    = os.path.join(_MODELS_DIR, 'category_model.pkl')
SEV_MODEL    = os.path.join(_MODELS_DIR, 'severity_model.pkl')

RANDOM_STATE = 42
TEXT_COLUMN  = 'text'

# NLTK stopwords (inline — no NLTK download needed)
STOPWORDS = {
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


# ──────────────────────────────────────────────────────────────────
# UTILITY
# ──────────────────────────────────────────────────────────────────
def banner(title: str) -> None:
    w = 64
    print('\n' + '=' * w)
    print(f'  {title}')
    print('=' * w)


def ensure_dirs() -> None:
    for d in (_DATA_OUT, _MODELS_DIR, _PLOTS_DIR):
        os.makedirs(d, exist_ok=True)


# ──────────────────────────────────────────────────────────────────
# 0. DATA LOADING
# ──────────────────────────────────────────────────────────────────
def load_data(filepath: str) -> pd.DataFrame:
    """Load CSV with UTF-8 / latin-1 fallback. Parse dates."""
    banner('LOADING DATA')
    if not os.path.exists(filepath):
        raise FileNotFoundError(f'Input not found: {filepath}')

    for enc in ('utf-8', 'latin-1', 'cp1252'):
        try:
            df = pd.read_csv(filepath, encoding=enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError('Could not decode input file.')

    df['created_at'] = pd.to_datetime(df['created_at'], errors='coerce')
    df['date']       = df['created_at'].dt.date

    # Null-safety on text
    null_cnt = df[TEXT_COLUMN].isna().sum()
    if null_cnt:
        print(f'  Warning: {null_cnt} null values in "{TEXT_COLUMN}" — filled empty.')
    df[TEXT_COLUMN] = df[TEXT_COLUMN].fillna('')

    print(f'  Loaded  : {len(df):,} records')
    print(f'  Columns : {df.columns.tolist()}')
    return df


# ──────────────────────────────────────────────────────────────────
# 1. TEXT PREPROCESSING PIPELINE
# ──────────────────────────────────────────────────────────────────
def preprocess_text(text: str) -> str:
    """
    Full preprocessing pipeline (modular, null-safe):
      1. Lowercase
      2. Remove URLs
      3. Remove @mentions
      4. Remove punctuation
      5. Remove numbers
      6. Remove extra whitespace
      7. Remove stopwords
    Returns cleaned string (empty string for null / blank input).
    """
    if not isinstance(text, str) or not text.strip():
        return ''

    text = text.lower()                                      # 1. lowercase
    text = re.sub(r'http\S+|www\S+', ' ', text)             # 2. remove URLs
    text = re.sub(r'@\w+', ' ', text)                       # 3. remove mentions
    text = re.sub(r'[^a-z\s]', ' ', text)                   # 4+5 punctuation+nums
    text = re.sub(r'\s+', ' ', text).strip()                 # 6. whitespace

    # 7. stopword removal
    tokens = [w for w in text.split() if w not in STOPWORDS and len(w) > 1]
    return ' '.join(tokens)


def apply_preprocessing(df: pd.DataFrame) -> pd.DataFrame:
    banner('STEP 1 — TEXT PREPROCESSING PIPELINE')
    df['clean_text'] = df[TEXT_COLUMN].apply(preprocess_text)
    empty = (df['clean_text'] == '').sum()
    print(f'  Processed : {len(df):,} texts')
    print(f'  Empty after cleaning : {empty}')
    print(f'  Sample input  : {df[TEXT_COLUMN].iloc[0][:80]}')
    print(f'  Sample output : {df["clean_text"].iloc[0][:80]}')
    return df


# ──────────────────────────────────────────────────────────────────
# 2 & 3. GENERIC MODEL TRAINER
# ──────────────────────────────────────────────────────────────────
def build_tfidf_vectorizer() -> TfidfVectorizer:
    """Return a configured (unfitted) TF-IDF vectorizer."""
    return TfidfVectorizer(
        max_features=10_000,
        ngram_range=(1, 2),
        sublinear_tf=True,
        strip_accents='unicode',
        min_df=2,
    )


def train_classifier(
    df: pd.DataFrame,
    target_col: str,
    model_path: str,
    label: str,
) -> tuple[TfidfVectorizer, LogisticRegression]:
    """
    Train a TF-IDF + Logistic Regression classifier.

    Steps:
      - Filter rows with non-empty text and valid label
      - 80/20 stratified train/test split
      - Fit TF-IDF on training set only
      - Train Logistic Regression (max_iter=1000, solver=lbfgs)
      - Print accuracy, F1, confusion matrix, classification report
      - Persist (vectorizer + model) as a single .pkl bundle

    Returns:
      (vectorizer, model)
    """
    banner(f'MODEL — {label}')

    # Prepare data
    mask = (df['clean_text'] != '') & (df[target_col].notna())
    X_raw = df.loc[mask, 'clean_text'].tolist()
    y     = df.loc[mask, target_col].tolist()
    print(f'  Target column : {target_col}')
    print(f'  Usable samples: {len(X_raw):,}')
    print(f'  Classes       : {sorted(set(y))}')

    # 80/20 stratified split
    X_train, X_test, y_train, y_test = train_test_split(
        X_raw, y, test_size=0.20,
        random_state=RANDOM_STATE, stratify=y
    )
    print(f'  Train / Test  : {len(X_train):,} / {len(X_test):,}')

    # Fit TF-IDF on training set
    vectorizer = build_tfidf_vectorizer()
    X_train_vec = vectorizer.fit_transform(X_train)
    X_test_vec  = vectorizer.transform(X_test)
    print(f'  Vocabulary    : {len(vectorizer.vocabulary_):,} terms')

    # Train Logistic Regression
    clf = LogisticRegression(
        max_iter=1000,
        random_state=RANDOM_STATE,
        solver='lbfgs',
        multi_class='auto',
        C=1.0,
    )
    clf.fit(X_train_vec, y_train)

    # Evaluate
    y_pred = clf.predict(X_test_vec)
    acc    = accuracy_score(y_test, y_pred)
    f1     = f1_score(y_test, y_pred, average='macro')

    print(f'\n  Accuracy (test) : {acc:.4f}  ({acc*100:.2f}%)')
    print(f'  F1 macro (test) : {f1:.4f}')

    # Confusion matrix
    print(f'\n  Confusion Matrix:')
    labels = sorted(set(y))
    cm     = confusion_matrix(y_test, y_pred, labels=labels)
    cm_df  = pd.DataFrame(cm, index=labels, columns=labels)
    print(cm_df.to_string())

    # Classification report
    print(f'\n  Classification Report:')
    print(classification_report(y_test, y_pred, zero_division=0))

    # Persist bundle
    bundle = {'vectorizer': vectorizer, 'model': clf, 'labels': labels}
    with open(model_path, 'wb') as f:
        pickle.dump(bundle, f)
    print(f'  Saved → {model_path}')

    return vectorizer, clf


# ──────────────────────────────────────────────────────────────────
# 4. CLUSTERING
# ──────────────────────────────────────────────────────────────────
def run_clustering(df: pd.DataFrame, k: int = 7) -> pd.DataFrame:
    """
    Re-cluster using TF-IDF vectors + KMeans(k=7).
    Overwrites the cluster_id column with freshly computed values.
    """
    banner(f'STEP 4A — KMEANS CLUSTERING  (k={k})')

    texts = df['clean_text'].tolist()

    vectorizer = TfidfVectorizer(
        max_features=10_000,
        ngram_range=(1, 2),
        sublinear_tf=True,
        strip_accents='unicode',
        min_df=2,
    )
    tfidf = vectorizer.fit_transform(texts)
    print(f'  TF-IDF shape : {tfidf.shape}')

    km = KMeans(n_clusters=k, random_state=RANDOM_STATE, n_init=10)
    df['cluster_id'] = km.fit_predict(tfidf)

    feature_names = vectorizer.get_feature_names_out()
    print(f'\n  Top keywords per cluster:')
    print('  ' + '-' * 58)
    for cid in range(k):
        top_idx = km.cluster_centers_[cid].argsort()[-10:][::-1]
        kws     = ', '.join(feature_names[top_idx])
        cnt     = (df['cluster_id'] == cid).sum()
        dom_cat = df.loc[df['cluster_id'] == cid, 'category'].mode()
        dom_cat = dom_cat.iloc[0] if not dom_cat.empty else '?'
        print(f'  Cluster {cid} ({cnt:,})  [{dom_cat}]')
        print(f'    {kws}')

    return df


# ──────────────────────────────────────────────────────────────────
# 5. VISUALISATION
# ──────────────────────────────────────────────────────────────────
def _save_fig(path: str) -> None:
    plt.tight_layout()
    plt.savefig(path, dpi=150, bbox_inches='tight')
    plt.close()
    print(f'  Saved → {path}')


def generate_plots(df: pd.DataFrame) -> None:
    banner('STEP 4B — VISUALISATION')
    os.makedirs(_PLOTS_DIR, exist_ok=True)

    valid = df.dropna(subset=['date'])

    # ── Plot 1: Daily complaint volume ──────────────────────────
    daily = (
        valid.groupby('date').size()
             .reset_index(name='complaints')
    )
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
    _save_fig(os.path.join(_PLOTS_DIR, 'daily_complaint_volume.png'))

    # ── Plot 2: Category distribution ───────────────────────────
    cat_counts = df['category'].value_counts()
    fig, ax = plt.subplots(figsize=(10, 6))
    bars = ax.bar(cat_counts.index, cat_counts.values)
    ax.bar_label(bars, fmt='%d', padding=3, fontsize=9)
    ax.set_title('Category Distribution', fontsize=14, fontweight='bold')
    ax.set_xlabel('Category')
    ax.set_ylabel('Complaints')
    plt.xticks(rotation=30, ha='right')
    _save_fig(os.path.join(_PLOTS_DIR, 'category_distribution.png'))

    # ── Plot 3: Severity distribution ───────────────────────────
    sev_counts = df['severity'].value_counts().reindex(
        ['High', 'Medium', 'Low'], fill_value=0
    )
    fig, ax = plt.subplots(figsize=(7, 5))
    bars = ax.bar(sev_counts.index, sev_counts.values)
    ax.bar_label(bars, fmt='%d', padding=3, fontsize=10)
    ax.set_title('Severity Distribution', fontsize=14, fontweight='bold')
    ax.set_xlabel('Severity Level')
    ax.set_ylabel('Complaints')
    _save_fig(os.path.join(_PLOTS_DIR, 'severity_distribution.png'))

    # ── Plot 4: Cluster distribution ────────────────────────────
    cluster_counts = df['cluster_id'].value_counts().sort_index()
    fig, ax = plt.subplots(figsize=(9, 5))
    bars = ax.bar(
        [f'Cluster {i}' for i in cluster_counts.index],
        cluster_counts.values
    )
    ax.bar_label(bars, fmt='%d', padding=3, fontsize=9)
    ax.set_title('Cluster Distribution', fontsize=14, fontweight='bold')
    ax.set_xlabel('Cluster')
    ax.set_ylabel('Complaints')
    plt.xticks(rotation=15, ha='right')
    _save_fig(os.path.join(_PLOTS_DIR, 'cluster_distribution.png'))


# ──────────────────────────────────────────────────────────────────
# 6. APPLY MODELS TO FULL DATASET (predicted columns)
# ──────────────────────────────────────────────────────────────────
def apply_model_predictions(
    df: pd.DataFrame,
    cat_vec: TfidfVectorizer,
    cat_clf: LogisticRegression,
    sev_vec: TfidfVectorizer,
    sev_clf: LogisticRegression,
) -> pd.DataFrame:
    """Add predicted_category and predicted_severity columns."""
    banner('APPLYING MODELS TO FULL DATASET')

    texts = df['clean_text'].tolist()

    df['predicted_category'] = cat_clf.predict(cat_vec.transform(texts))
    df['predicted_severity'] = sev_clf.predict(sev_vec.transform(texts))

    # Agreement rates
    cat_agree = (df['category'] == df['predicted_category']).mean()
    sev_agree = (df['severity'] == df['predicted_severity']).mean()
    print(f'  Category prediction agreement : {cat_agree*100:.1f}%')
    print(f'  Severity prediction agreement : {sev_agree*100:.1f}%')

    return df


# ──────────────────────────────────────────────────────────────────
# 7. SAVE OUTPUTS
# ──────────────────────────────────────────────────────────────────
def save_output(df: pd.DataFrame) -> None:
    banner('SAVING OUTPUT')
    # Drop internal date column added during load (not in original schema)
    out = df.copy()
    out.to_csv(OUTPUT_FILE, index=False, encoding='utf-8')
    print(f'  backend_processed.csv → {OUTPUT_FILE}')
    print(f'  Records : {len(out):,}')
    print(f'  Columns : {out.columns.tolist()}')


# ──────────────────────────────────────────────────────────────────
# 8. FINAL SUMMARY
# ──────────────────────────────────────────────────────────────────
def print_final_summary(df: pd.DataFrame) -> None:
    banner('FINAL SUMMARY STATISTICS')
    total = len(df)
    print(f'  Total records          : {total:,}')
    print(f'  Date range             : {df["date"].min()} → {df["date"].max()}')
    print(f'  Clusters               : {df["cluster_id"].nunique()}')
    print(f'\n  Category breakdown:')
    for cat, cnt in df['category'].value_counts().items():
        print(f'    {cat:<26}  {cnt:>5,}  ({cnt/total*100:.1f}%)')
    print(f'\n  Severity breakdown:')
    for sev, cnt in df['severity'].value_counts().reindex(
        ['High', 'Medium', 'Low'], fill_value=0
    ).items():
        print(f'    {sev:<10}  {cnt:>5,}  ({cnt/total*100:.1f}%)')
    print(f'\n  Priority flag:')
    for flag, cnt in df['priority_flag'].value_counts().items():
        print(f'    {flag:<10}  {cnt:>5,}  ({cnt/total*100:.1f}%)')
    print(f'\n  Output files:')
    print(f'    {OUTPUT_FILE}')
    print(f'    {CAT_MODEL}')
    print(f'    {SEV_MODEL}')
    print(f'    {_PLOTS_DIR}/')


# ──────────────────────────────────────────────────────────────────
# MAIN
# ──────────────────────────────────────────────────────────────────
def main():
    np.random.seed(RANDOM_STATE)
    ensure_dirs()

    print('\n' + '=' * 64)
    print('  RAILWAY COMPLAINT BACKEND ENGINE')
    print('=' * 64)

    # 0. Load
    df = load_data(INPUT_FILE)

    # 1. Preprocess
    df = apply_preprocessing(df)

    # 2. Category classifier
    cat_vec, cat_clf = train_classifier(
        df,
        target_col='category',
        model_path=CAT_MODEL,
        label='CATEGORY CLASSIFICATION',
    )

    # 3. Severity classifier
    sev_vec, sev_clf = train_classifier(
        df,
        target_col='severity',
        model_path=SEV_MODEL,
        label='SEVERITY TAGGING',
    )

    # 4a. Clustering
    df = run_clustering(df, k=7)

    # 4b. Visualisation
    generate_plots(df)

    # 5. Apply predictions to full dataset
    df = apply_model_predictions(df, cat_vec, cat_clf, sev_vec, sev_clf)

    # 6. Save output
    save_output(df)

    # 7. Summary
    print_final_summary(df)

    banner('PIPELINE COMPLETE')


if __name__ == '__main__':
    main()
