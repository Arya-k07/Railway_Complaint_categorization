"""
AI-Driven Severity Detection System for Indian Railways Complaints
==================================================================
Extends the complaint intelligence system by assigning a severity
level (High / Medium / Low) to each complaint using a hybrid approach:

  1. Rule-based keyword scoring  — fast, transparent, domain-specific
  2. TF-IDF cosine similarity    — catches paraphrased / implicit cases
  3. Combined score fusion       — weighted blend, highest wins

Severity Levels:
    High   – safety threats, emergencies, violence, stranded trains
    Medium – delays, dirty coaches, rude staff, food/ticket issues
    Low    – minor inconvenience, general feedback, non-urgent issues

Input : ../data/output/train_categorized.csv
Output: ../data/output/train_converted_final.csv
"""

import re
import os
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# ──────────────────────────────────────────────────────────────
# PATHS  (resolved from script location, works from any cwd)
# ──────────────────────────────────────────────────────────────
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_DATA_OUT   = os.path.normpath(os.path.join(_SCRIPT_DIR, '..', 'data', 'output'))

INPUT_FILE  = os.path.join(_DATA_OUT, 'train_categorized.csv')
OUTPUT_FILE = os.path.join(_DATA_OUT, 'train_converted_final.csv')
TEXT_COLUMN = 'text'

# ──────────────────────────────────────────────────────────────
# SEVERITY KEYWORD LISTS
# Higher weight = stronger signal for that severity level.
# Format: { keyword: weight }
# ──────────────────────────────────────────────────────────────
HIGH_KEYWORDS = {
    # Safety / physical threat
    'theft': 3, 'stolen': 3, 'robbery': 3, 'chain snatching': 3,
    'harassment': 3, 'harassed': 3, 'molested': 3, 'assault': 3,
    'attacked': 3, 'violence': 3, 'fight': 2, 'brawl': 2,
    # Medical / fire
    'accident': 3, 'fire': 3, 'derail': 3, 'derailed': 3,
    'emergency': 3, 'medical': 2, 'injured': 3, 'injury': 3,
    'dead': 3, 'death': 3, 'died': 3,
    # Stranded / stuck
    'stranded': 3, 'stuck': 2, 'halted for hours': 3,
    'no movement': 2, 'engine failure': 3, 'train stopped': 2,
    # Security
    'no security': 2, 'security failure': 3, 'unsafe': 2,
    'danger': 2, 'dangerous': 2, 'threat': 2, 'threatening': 2,
    'rape': 3, 'murder': 3, 'kidnap': 3,
}

MEDIUM_KEYWORDS = {
    # Delay
    'late': 2, 'delay': 2, 'delayed': 2, 'running late': 3,
    'hours late': 3, 'cancelled': 2, 'cancellation': 2,
    'rescheduled': 2, 'missed connection': 2,
    # Cleanliness
    'dirty': 2, 'filthy': 2, 'unhygienic': 2, 'garbage': 2,
    'unclean': 2, 'foul smell': 2, 'cockroach': 2, 'rats': 2,
    'no water': 2, 'toilet': 1, 'washroom': 1,
    # Staff
    'rude': 2, 'misbehave': 2, 'misbehavior': 2, 'misconduct': 2,
    'arrogant': 2, 'unhelpful': 2, 'not helping': 2,
    # Food
    'stale food': 3, 'bad food': 2, 'food quality': 2,
    'overpriced': 2, 'overcharged': 2, 'catering': 1,
    # Tickets / refund
    'refund': 2, 'refund not received': 3, 'booking failed': 2,
    'irctc not working': 2, 'pnr': 1, 'seat not allotted': 2,
    'waiting list': 1, 'ticket issue': 2,
}

LOW_KEYWORDS = {
    # General / minor
    'feedback': 2, 'suggestion': 2, 'request': 1, 'please': 1,
    'minor': 2, 'small issue': 2, 'inconvenience': 2,
    'inform': 1, 'update': 1, 'information': 1,
    'would like': 1, 'kindly': 1, 'appreciate': 1,
    'thank': 1, 'thanks': 1, 'good service': 2, 'well done': 2,
}

# ──────────────────────────────────────────────────────────────
# REFERENCE DESCRIPTIONS  (for TF-IDF similarity fallback)
# ──────────────────────────────────────────────────────────────
SEVERITY_DESCRIPTIONS = {
    'High': (
        "theft robbery chain snatching assault harassment molested attacked "
        "violence fire accident derailment medical emergency injured injury "
        "death stranded engine failure unsafe danger threat rape murder kidnap "
        "no security security failure physical danger life threatening emergency "
        "stuck for hours train halted passengers in danger"
    ),
    'Medium': (
        "train late delay delayed cancelled rescheduled running late hours late "
        "dirty filthy unhygienic garbage unclean toilet cockroach rats no water "
        "rude staff misbehave misconduct arrogant unhelpful not helping "
        "stale food bad food overpriced catering refund not received "
        "booking failed irctc not working seat not allotted ticket issue pnr"
    ),
    'Low': (
        "feedback suggestion request minor inconvenience general update "
        "information inform kindly appreciate thank thanks good service "
        "please consider small issue non urgent routine service suggestion"
    ),
}

# Weight blend: keyword score vs TF-IDF score
KEYWORD_WEIGHT = 0.70
TFIDF_WEIGHT   = 0.30


# ──────────────────────────────────────────────────────────────
# TEXT CLEANING
# ──────────────────────────────────────────────────────────────
def clean_text(text: str) -> str:
    """
    Lowercase, remove URLs and @mentions, strip punctuation,
    normalise whitespace. Returns empty string for null/blank input.
    """
    if not isinstance(text, str) or not text.strip():
        return ""
    text = text.lower()
    text = re.sub(r'http\S+|www\S+', ' ', text)   # remove URLs
    text = re.sub(r'@\w+', ' ', text)              # remove @mentions
    text = re.sub(r'[^a-z0-9\s]', ' ', text)       # keep alphanumeric
    text = re.sub(r'\s+', ' ', text).strip()
    return text


# ──────────────────────────────────────────────────────────────
# KEYWORD SCORING
# ──────────────────────────────────────────────────────────────
def keyword_score(text: str) -> dict:
    """
    Scan cleaned text against keyword lists; accumulate weighted scores.

    Returns:
        dict: {'High': float, 'Medium': float, 'Low': float}
              (normalised so they sum to 1, or uniform if all zero)
    """
    scores = {'High': 0.0, 'Medium': 0.0, 'Low': 0.0}

    for kw, weight in HIGH_KEYWORDS.items():
        if kw in text:
            scores['High'] += weight

    for kw, weight in MEDIUM_KEYWORDS.items():
        if kw in text:
            scores['Medium'] += weight

    for kw, weight in LOW_KEYWORDS.items():
        if kw in text:
            scores['Low'] += weight

    total = sum(scores.values())
    if total == 0:
        # No keyword matched – return neutral (will be settled by TF-IDF)
        return {'High': 0.0, 'Medium': 0.0, 'Low': 0.0}

    # Normalise to [0, 1]
    return {k: v / total for k, v in scores.items()}


# ──────────────────────────────────────────────────────────────
# TF-IDF MODEL
# ──────────────────────────────────────────────────────────────
def build_tfidf_model(severity_descriptions: dict, complaint_texts: list):
    """
    Fit TF-IDF on descriptions + complaints, return:
        severity_matrix   : (3 × vocab) for the 3 severity descriptions
        complaint_matrix  : (N × vocab) for all complaints
        severity_names    : ordered list ['High', 'Medium', 'Low']
    """
    severity_names = list(severity_descriptions.keys())
    desc_corpus    = list(severity_descriptions.values())

    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        min_df=1,
        sublinear_tf=True,
        strip_accents='unicode',
        analyzer='word',
    )
    vectorizer.fit(desc_corpus + complaint_texts)

    severity_matrix  = vectorizer.transform(desc_corpus)
    complaint_matrix = vectorizer.transform(complaint_texts)

    return severity_matrix, complaint_matrix, severity_names


# ──────────────────────────────────────────────────────────────
# SEVERITY ASSIGNMENT
# ──────────────────────────────────────────────────────────────
def assign_severity(
    cleaned_texts: list,
    severity_matrix,
    complaint_matrix,
    severity_names: list,
) -> list:
    """
    Hybrid scoring: keyword score (70 %) + TF-IDF cosine score (30 %).
    Assigns the severity level with the highest fused score.

    Returns a list of severity strings (one per complaint).
    """
    # TF-IDF cosine similarities: shape (N, 3)
    cos_sim = cosine_similarity(complaint_matrix, severity_matrix)

    assigned   = []
    level_order = severity_names   # ['High', 'Medium', 'Low']

    for i, text in enumerate(cleaned_texts):
        # --- keyword component ---
        kw_scores = keyword_score(text)
        kw_vec    = [kw_scores[lv] for lv in level_order]

        # --- TF-IDF component ---
        tf_vec = cos_sim[i].tolist()

        # --- fuse ---
        fused = [
            KEYWORD_WEIGHT * kw + TFIDF_WEIGHT * tf
            for kw, tf in zip(kw_vec, tf_vec)
        ]

        # Pick severity with the highest fused score
        best_idx = fused.index(max(fused))
        assigned.append(level_order[best_idx])

    return assigned


# ──────────────────────────────────────────────────────────────
# DATA LOADING
# ──────────────────────────────────────────────────────────────
def load_data(filepath: str) -> pd.DataFrame:
    """Load CSV with automatic encoding fallback."""
    print(f"Loading data from:\n  {filepath}")
    try:
        df = pd.read_csv(filepath, encoding='utf-8')
    except UnicodeDecodeError:
        df = pd.read_csv(filepath, encoding='latin-1')
    print(f"  {len(df):,} records loaded | columns: {df.columns.tolist()}")
    return df


# ──────────────────────────────────────────────────────────────
# DISTRIBUTION SUMMARY
# ──────────────────────────────────────────────────────────────
def print_distribution(df: pd.DataFrame) -> None:
    """Print a formatted severity distribution table."""
    total = len(df)
    dist  = df['severity'].value_counts().reindex(['High', 'Medium', 'Low'], fill_value=0)

    print("\n" + "=" * 56)
    print("  COMPLAINT SEVERITY DISTRIBUTION")
    print("=" * 56)
    print(f"  {'Severity':<10}  {'Count':>6}  {'Share':>7}  Bar")
    print("-" * 56)

    colors = {'High': '▰', 'Medium': '▱', 'Low': '░'}
    for level, count in dist.items():
        pct = count / total * 100
        bar = colors.get(level, '█') * int(pct / 2)
        print(f"  {level:<10}  {count:>6,}  {pct:>6.1f}%  {bar}")

    print("-" * 56)
    print(f"  {'TOTAL':<10}  {total:>6,}  100.0%")
    print("=" * 56)

    # Cross-tab: category × severity
    if 'category' in df.columns:
        print("\n  Category × Severity breakdown:")
        cross = (
            df.groupby(['category', 'severity'])
              .size()
              .unstack(fill_value=0)
              .reindex(columns=['High', 'Medium', 'Low'], fill_value=0)
        )
        print(cross.to_string())
        print()


# ──────────────────────────────────────────────────────────────
# MAIN PIPELINE
# ──────────────────────────────────────────────────────────────
def main():
    print("=" * 56)
    print("  RAILWAY COMPLAINT SEVERITY DETECTION SYSTEM")
    print("=" * 56 + "\n")

    # 1. Load data
    df = load_data(INPUT_FILE)

    # 2. Handle nulls
    null_count = df[TEXT_COLUMN].isna().sum()
    if null_count:
        print(f"\n  Warning: {null_count} null values in '{TEXT_COLUMN}' — filled with empty string.")
    df[TEXT_COLUMN] = df[TEXT_COLUMN].fillna('')

    # 3. Clean text
    print("\nCleaning complaint texts...")
    cleaned = df[TEXT_COLUMN].apply(clean_text).tolist()
    empty   = sum(1 for t in cleaned if not t)
    print(f"  {len(cleaned):,} texts cleaned | {empty} empty after cleaning")

    # 4. Build TF-IDF model
    print("\nFitting TF-IDF severity model...")
    severity_matrix, complaint_matrix, severity_names = build_tfidf_model(
        SEVERITY_DESCRIPTIONS, cleaned
    )
    print(f"  Severity levels : {severity_names}")

    # 5. Assign severity
    print("\nAssigning severity levels (keyword 70% + TF-IDF 30%)...")
    severities = assign_severity(cleaned, severity_matrix, complaint_matrix, severity_names)

    # 6. Attach to dataframe
    df['severity'] = severities
    print("  'severity' column added.")

    # 7. Save output
    df.to_csv(OUTPUT_FILE, index=False, encoding='utf-8')
    print(f"\n  Saved → {OUTPUT_FILE}")

    # 8. Print distribution
    print_distribution(df)

    print("  Pipeline completed successfully.")


if __name__ == '__main__':
    main()
