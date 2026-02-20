"""
Standalone Severity Detection — Indian Railways Complaint Intelligence
======================================================================
IMPORTANT: This script is fully standalone. It does NOT import, modify,
or depend on any other script in the project.

Algorithm: Pure rule-based keyword scoring
    +3 for HIGH-severity keywords
    +1 for MEDIUM-severity keywords

    score >= 3  →  "High"
    score  1-2  →  "Medium"
    score   0   →  "Low"

Input  : train_converted_categorized.csv
         (falls back to train_categorized.csv if primary not found)
Output : train_converted_final.csv

Existing columns expected:
    tweet_id | author_id | inbound | created_at | text | category
New column added:
    severity
"""

import re
import os
import pandas as pd

# ──────────────────────────────────────────────────────────────
# PATHS  — anchored to script location; works from any cwd
# ──────────────────────────────────────────────────────────────
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_DATA_OUT   = os.path.normpath(os.path.join(_SCRIPT_DIR, '..', 'data', 'output'))

# Primary input name as requested; fallback to the actual generated file
_PRIMARY_INPUT = os.path.join(_DATA_OUT, 'train_converted_categorized.csv')
_FALLBACK_INPUT = os.path.join(_DATA_OUT, 'train_categorized.csv')

OUTPUT_FILE = os.path.join(_DATA_OUT, 'train_converted_final.csv')
TEXT_COLUMN = 'text'


# ──────────────────────────────────────────────────────────────
# KEYWORD LISTS
# ──────────────────────────────────────────────────────────────
# HIGH keywords  →  +3 each hit
HIGH_KEYWORDS = [
    # Theft / crime
    'theft', 'stolen', 'robbery', 'robbed', 'chain snatching',
    'pickpocket', 'luggage stolen', 'bag stolen',
    # Harassment / assault
    'harassment', 'harassed', 'molested', 'molestation',
    'assault', 'assaulted', 'attacked', 'attack',
    'rape', 'raping', 'abducted', 'kidnap', 'murder',
    # Violence
    'violence', 'violent', 'fight', 'brawl', 'stabbed', 'stabbing',
    # Accident / derailment
    'accident', 'derail', 'derailed', 'derailment', 'collision',
    'crashed', 'crash',
    # Fire
    'fire', 'burning', 'smoke', 'explosion',
    # Medical emergency
    'medical emergency', 'emergency', 'heart attack', 'unconscious',
    'injured', 'injury', 'dead', 'death', 'died', 'bleeding',
    # Stranded / stuck
    'stranded', 'stranded for hours', 'no movement for hours',
    'engine failure', 'train stuck', 'stuck for hours',
    # Security failure / unsafe
    'unsafe', 'no security', 'security failure',
    'danger', 'dangerous', 'life threat', 'threatening',
]

# MEDIUM keywords  →  +1 each hit
MEDIUM_KEYWORDS = [
    # Delay / cancellation
    'late', 'delay', 'delayed', 'running late',
    'hours late', 'cancelled', 'cancellation', 'rescheduled',
    'missed connection', 'behind schedule', 'overdue',
    # Dirty / unhygienic
    'dirty', 'filthy', 'unhygienic', 'garbage', 'unclean',
    'foul smell', 'odour', 'stench', 'cockroach', 'rats',
    'no water', 'broken toilet', 'dirty toilet', 'dirty coach',
    'dustbin overflowing', 'mosquito',
    # Rude staff
    'rude', 'misbehave', 'misbehavior', 'misconduct',
    'arrogant', 'unhelpful', 'not helping', 'staff behavior',
    'impolite', 'abusive staff', 'tte',
    # Bad food
    'stale food', 'bad food', 'food quality', 'overpriced food',
    'overcharged', 'food poisoning', 'unhygienic food',
    'catering', 'pantry',
    # Ticket / refund
    'refund', 'refund not received', 'refund delay',
    'booking failed', 'irctc not working', 'irctc down',
    'seat not allotted', 'waiting list', 'pnr', 'ticket issue',
    'wrong berth', 'payment failed',
]


# ──────────────────────────────────────────────────────────────
# TEXT PREPROCESSING
# ──────────────────────────────────────────────────────────────
def preprocess(text: str) -> str:
    """
    Prepare complaint text for keyword matching:
      - Coerce to string; return empty string for null/blank
      - Lowercase
      - Remove URLs and @mentions
      - Strip punctuation (keep alphanumeric + spaces)
      - Collapse multiple spaces
    """
    if not isinstance(text, str) or not text.strip():
        return ""
    text = text.lower()
    text = re.sub(r'http\S+|www\S+', ' ', text)   # remove URLs
    text = re.sub(r'@\w+', ' ', text)              # remove @mentions
    text = re.sub(r'[^a-z0-9\s]', ' ', text)       # keep alphanumeric only
    text = re.sub(r'\s+', ' ', text).strip()
    return text


# ──────────────────────────────────────────────────────────────
# SEVERITY SCORING
# ──────────────────────────────────────────────────────────────
def compute_severity_score(text: str) -> int:
    """
    Scan preprocessed text and accumulate a severity score.

    Scoring rules:
        Each HIGH keyword match  → +3
        Each MEDIUM keyword match → +1

    Returns:
        int: total severity score (0 = no signals detected)
    """
    score = 0

    for kw in HIGH_KEYWORDS:
        if kw in text:
            score += 3

    for kw in MEDIUM_KEYWORDS:
        if kw in text:
            score += 1

    return score


def score_to_label(score: int) -> str:
    """
    Convert a numeric severity score to a label.

        score >= 3  →  "High"
        score  1-2  →  "Medium"
        score   0   →  "Low"

    Returns:
        str: 'High' | 'Medium' | 'Low'
    """
    if score >= 3:
        return 'High'
    elif score >= 1:
        return 'Medium'
    else:
        return 'Low'


def assign_severity(text: str) -> str:
    """
    Full pipeline for a single complaint text:
        preprocess → score → label.

    Args:
        text: raw complaint string (may be None/NaN)

    Returns:
        str: 'High' | 'Medium' | 'Low'
    """
    cleaned = preprocess(text)
    score   = compute_severity_score(cleaned)
    return score_to_label(score)


# ──────────────────────────────────────────────────────────────
# DATA LOADING
# ──────────────────────────────────────────────────────────────
def load_data(primary: str, fallback: str) -> pd.DataFrame:
    """
    Load CSV from `primary` path; if not found, try `fallback`.
    Raises FileNotFoundError if neither exists.
    """
    for path in (primary, fallback):
        if os.path.exists(path):
            print(f"  Reading: {path}")
            try:
                df = pd.read_csv(path, encoding='utf-8')
            except UnicodeDecodeError:
                df = pd.read_csv(path, encoding='latin-1')
            print(f"  {len(df):,} records | columns: {df.columns.tolist()}")
            return df

    raise FileNotFoundError(
        f"Neither '{primary}' nor '{fallback}' found. "
        "Run the categorization step first."
    )


# ──────────────────────────────────────────────────────────────
# DISTRIBUTION SUMMARY
# ──────────────────────────────────────────────────────────────
def print_distribution(df: pd.DataFrame) -> None:
    """Print severity distribution table and category cross-tab."""
    total = len(df)
    dist  = df['severity'].value_counts().reindex(
        ['High', 'Medium', 'Low'], fill_value=0
    )
    symbols = {'High': '█', 'Medium': '▓', 'Low': '░'}

    print("\n" + "=" * 56)
    print("  SEVERITY DISTRIBUTION")
    print("=" * 56)
    print(f"  {'Severity':<10}  {'Count':>6}  {'Share':>7}  Bar")
    print("-" * 56)
    for level, count in dist.items():
        pct = count / total * 100
        bar = symbols.get(level, '█') * int(pct / 2)
        print(f"  {level:<10}  {count:>6,}  {pct:>6.1f}%  {bar}")
    print("-" * 56)
    print(f"  {'TOTAL':<10}  {total:>6,}  100.0%")
    print("=" * 56)

    # Category × Severity cross-tab (if category column present)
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
    print("  RAILWAY SEVERITY DETECTION  (standalone, rule-based)")
    print("=" * 56 + "\n")

    # 1. Load input data (primary → fallback)
    print("Loading input data...")
    df = load_data(_PRIMARY_INPUT, _FALLBACK_INPUT)

    # 2. Null-safety: ensure text column exists and fill gaps
    if TEXT_COLUMN not in df.columns:
        raise ValueError(
            f"Column '{TEXT_COLUMN}' not found. "
            f"Available columns: {df.columns.tolist()}"
        )
    null_count = df[TEXT_COLUMN].isna().sum()
    if null_count:
        print(f"\n  Warning: {null_count} null values in '{TEXT_COLUMN}' — treated as empty.")
    df[TEXT_COLUMN] = df[TEXT_COLUMN].fillna('')

    # 3. Assign severity — one label per complaint
    print("\nAssigning severity labels...")
    df['severity'] = df[TEXT_COLUMN].apply(assign_severity)
    print(f"  Done — {len(df):,} complaints labelled.")

    # 4. Save output (does NOT touch any existing file)
    df.to_csv(OUTPUT_FILE, index=False, encoding='utf-8')
    print(f"\n  Saved → {OUTPUT_FILE}")

    # 5. Distribution summary
    print_distribution(df)

    print("  Pipeline completed successfully.")


if __name__ == '__main__':
    main()
