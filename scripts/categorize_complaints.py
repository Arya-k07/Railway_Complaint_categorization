"""
AI-Driven Complaint Intelligence System for Indian Railways
============================================================
Uses TF-IDF vectorization + cosine similarity to automatically
categorize each complaint into a predefined category.

Categories:
    Cleanliness | Delay Issues | Staff Behavior |
    Food Quality | Safety Concerns | Ticketing Problems

Input : ../data/output/train_converted_merged.csv
Output: ../data/output/train_categorized.csv
"""

import re
import os
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# ──────────────────────────────────────────────────────────────
# CONFIGURATION
# Paths are resolved relative to this script's location so the
# script runs correctly regardless of the working directory.
# ──────────────────────────────────────────────────────────────
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_DATA_OUT   = os.path.normpath(os.path.join(_SCRIPT_DIR, '..', 'data', 'output'))

INPUT_FILE  = os.path.join(_DATA_OUT, 'train_converted_merged.csv')
OUTPUT_FILE = os.path.join(_DATA_OUT, 'train_categorized.csv')
TEXT_COLUMN = 'text'

# Rich, keyword-dense descriptions for each category.
# The more representative the description, the better TF-IDF matches.
CATEGORY_DESCRIPTIONS = {
    'Cleanliness': (
        "dirty coach toilet garbage unhygienic filthy smell dustbin litter "
        "unclean platform washroom bathroom grimy waste dirty berth "
        "sweeper cleaning staff not cleaning dirty compartment mosquito rats "
        "cockroach dirty water overflowing drainage odour stench mess "
        "sanitation hygiene squalid foul coach cleanliness toilet condition"
    ),
    'Delay Issues': (
        "train late delay delayed schedule cancelled cancellation rescheduled "
        "running behind time late arrival departure hours late no update "
        "missed connection overdue postponed held up halted diverted "
        "late running slow speed long wait waiting platform delay "
        "delayed arrival departure time punctuality late train late by hours"
    ),
    'Staff Behavior': (
        "rude staff TTE ticket checker misbehave misbehavior misconduct "
        "unhelpful railway employee arrogant guard conductor behavior "
        "harassing passengers bad attitude impolite unprofessional "
        "uncooperative railway officer staff not helping abusive rude "
        "disrespectful staff negligence railway personnel behavior"
    ),
    'Food Quality': (
        "food quality pantry stale food overpriced catering bad food "
        "unhygienic food expired food vendor overcharging dirty food "
        "poor quality meal tasteless food pantry car catering staff "
        "inedible food food not available overpriced water bottle "
        "food poisoning bad quality food railway canteen pantry vendor"
    ),
    'Safety Concerns': (
        "theft stolen robbery chain snatching harassment unsafe insecure "
        "accident fire derailment fight brawl security no safety "
        "molested attacked crime assault dangerous environment "
        "emergency chain pulling no security personnel at night "
        "unsafe coach passenger safety threat danger risk security"
    ),
    'Ticketing Problems': (
        "PNR booking failed ticket irctc not working refund seat allocation "
        "wrong berth no seat confirmed ticket cancelled waiting list "
        "RAC tatkal booking error payment failed seat not allotted "
        "duplicate booking ticket not confirmed irctc server down "
        "refund not received seat problem reservation chart"
    ),
}


# ──────────────────────────────────────────────────────────────
# TEXT CLEANING
# ──────────────────────────────────────────────────────────────
def clean_text(text: str) -> str:
    """
    Lowercase and strip noise from complaint text:
      - Remove @mentions and URLs
      - Remove special characters (keep letters, digits, spaces)
      - Collapse multiple spaces
    """
    if not isinstance(text, str) or not text.strip():
        return ""
    text = text.lower()
    text = re.sub(r'http\S+|www\S+', ' ', text)        # remove URLs
    text = re.sub(r'@\w+', ' ', text)                   # remove @mentions
    text = re.sub(r'[^a-z0-9\s]', ' ', text)            # keep alphanumeric
    text = re.sub(r'\s+', ' ', text).strip()             # normalise whitespace
    return text


# ──────────────────────────────────────────────────────────────
# LOAD DATA
# ──────────────────────────────────────────────────────────────
def load_data(filepath: str) -> pd.DataFrame:
    """Load CSV, return DataFrame. Raises if file not found."""
    print(f"Loading data from: {filepath}")
    try:
        df = pd.read_csv(filepath, encoding='utf-8')
    except UnicodeDecodeError:
        df = pd.read_csv(filepath, encoding='latin-1')
    print(f"  Loaded {len(df):,} records, {df.columns.tolist()}")
    return df


# ──────────────────────────────────────────────────────────────
# BUILD TF-IDF MODEL
# ──────────────────────────────────────────────────────────────
def build_tfidf_model(category_descriptions: dict, complaint_texts: list):
    """
    Fit a single TF-IDF vectorizer on both the category descriptions
    and all complaint texts, then return:
      - vectorizer        : fitted TfidfVectorizer
      - category_matrix   : (n_categories, n_features) matrix for descriptions
      - complaint_matrix  : (n_complaints, n_features) matrix for complaint texts
      - category_names    : ordered list of category labels
    """
    category_names  = list(category_descriptions.keys())
    desc_corpus     = list(category_descriptions.values())

    # Fit on the union of descriptions + complaints for shared vocabulary
    print("\nFitting TF-IDF vectorizer on descriptions + complaints...")
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),     # unigrams and bigrams
        min_df=1,
        sublinear_tf=True,      # apply sublinear TF scaling (log)
        strip_accents='unicode',
        analyzer='word',
    )
    vectorizer.fit(desc_corpus + complaint_texts)

    category_matrix  = vectorizer.transform(desc_corpus)
    complaint_matrix = vectorizer.transform(complaint_texts)

    vocab_size = len(vectorizer.vocabulary_)
    print(f"  Vocabulary size : {vocab_size:,} terms")
    print(f"  Categories      : {category_names}")

    return vectorizer, category_matrix, complaint_matrix, category_names


# ──────────────────────────────────────────────────────────────
# CATEGORIZE
# ──────────────────────────────────────────────────────────────
def assign_categories(complaint_matrix, category_matrix, category_names: list) -> list:
    """
    For every complaint vector compute cosine similarity against every
    category description vector, then assign the label with the top score.

    Returns a list of category strings (one per complaint).
    """
    print("\nComputing cosine similarities and assigning categories...")
    # similarity shape: (n_complaints, n_categories)
    similarities = cosine_similarity(complaint_matrix, category_matrix)

    # Index of maximum similarity per complaint → map to category name
    best_indices = similarities.argmax(axis=1)
    assigned = [category_names[i] for i in best_indices]
    return assigned


# ──────────────────────────────────────────────────────────────
# PRINT SUMMARY
# ──────────────────────────────────────────────────────────────
def print_distribution(df: pd.DataFrame) -> None:
    """Print a formatted category distribution table."""
    total = len(df)
    dist  = df['category'].value_counts()

    print("\n" + "=" * 54)
    print("  COMPLAINT CATEGORY DISTRIBUTION")
    print("=" * 54)
    print(f"  {'Category':<25}  {'Count':>6}  {'Share':>7}")
    print("-" * 54)
    for cat, count in dist.items():
        pct = count / total * 100
        bar = '█' * int(pct / 2)
        print(f"  {cat:<25}  {count:>6,}  {pct:>6.1f}%  {bar}")
    print("-" * 54)
    print(f"  {'TOTAL':<25}  {total:>6,}  100.0%")
    print("=" * 54)


# ──────────────────────────────────────────────────────────────
# MAIN PIPELINE
# ──────────────────────────────────────────────────────────────
def main():
    print("=" * 54)
    print("  RAILWAY COMPLAINT INTELLIGENCE SYSTEM")
    print("=" * 54)

    # 1. Load data
    df = load_data(INPUT_FILE)

    # 2. Handle nulls in text column – replace with empty string
    null_count = df[TEXT_COLUMN].isna().sum()
    if null_count:
        print(f"\n  Warning: {null_count} null values in '{TEXT_COLUMN}' – filling with empty string.")
    df[TEXT_COLUMN] = df[TEXT_COLUMN].fillna('')

    # 3. Clean all complaint texts
    print("\nCleaning complaint texts...")
    cleaned_texts = df[TEXT_COLUMN].apply(clean_text).tolist()
    empty_after_clean = sum(1 for t in cleaned_texts if not t)
    print(f"  {len(cleaned_texts):,} texts cleaned  |  {empty_after_clean} became empty after cleaning")

    # 4. Build TF-IDF model (descriptions + complaints share same vocabulary)
    _, category_matrix, complaint_matrix, category_names = build_tfidf_model(
        CATEGORY_DESCRIPTIONS, cleaned_texts
    )

    # 5. Assign best-matching category to every complaint
    categories = assign_categories(complaint_matrix, category_matrix, category_names)

    # 6. Attach category column to original dataframe
    df['category'] = categories
    print(f"\n  'category' column added to DataFrame.")

    # 7. Save output
    df.to_csv(OUTPUT_FILE, index=False, encoding='utf-8')
    print(f"  Saved categorized data → {OUTPUT_FILE}")

    # 8. Distribution summary
    print_distribution(df)

    print("\n  Pipeline completed successfully.")


if __name__ == '__main__':
    main()
