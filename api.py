"""
FastAPI Backend — Railway Complaint Intelligence API
=====================================================
Serves predictions from pre-trained category and severity models.
Connects to a React frontend via CORS-enabled REST endpoints.

Endpoints:
  GET  /                    — health check
  POST /predict             — single complaint prediction
  POST /predict-batch       — bulk complaint predictions
  GET  /analytics           — summary statistics from processed dataset

  Categorization:
  POST /categorize          — TF-IDF cosine-similarity categorization
  GET  /categories          — category distribution from processed dataset

  Pattern Detection:
  GET  /patterns            — all clusters with pattern flags
  GET  /patterns/recurring  — clusters with share > 10% (recurring)
  GET  /patterns/emerging   — clusters with growth rate > 30% (emerging)
  GET  /patterns/critical   — clusters with risk score > 0.60 (critical)
  GET  /patterns/summary    — high-level pattern overview

Usage:
  python api.py
  uvicorn api:app --host 0.0.0.0 --port 8000 --reload
"""

import os
import re
import pickle
import logging
from typing import Any, Dict, List, Optional

import pandas as pd
import numpy as np
import uvicorn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# ──────────────────────────────────────────────────────────────
# LOGGING
# ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────
# PATHS  — anchored to this file's location
# ──────────────────────────────────────────────────────────────
_BASE       = os.path.dirname(os.path.abspath(__file__))
_MODELS_DIR = os.path.normpath(os.path.join(_BASE, 'data', 'models'))
_DATA_OUT   = os.path.normpath(os.path.join(_BASE, 'data', 'output'))

CAT_MODEL_PATH   = os.path.join(_MODELS_DIR, 'category_model.pkl')
SEV_MODEL_PATH   = os.path.join(_MODELS_DIR, 'severity_model.pkl')
PROCESSED_CSV    = os.path.join(_DATA_OUT,   'backend_processed.csv')
CLUSTER_SUMMARY_CSV = os.path.join(_DATA_OUT, 'cluster_summary.csv')

# ──────────────────────────────────────────────────────────────
# CATEGORY CONSTANTS
# ──────────────────────────────────────────────────────────────
AUTO_DETECT_LABEL = "Auto Detect with AI"

MANUAL_CATEGORIES = [
    "Cleanliness",
    "Delay Issues",
    "Food Quality",
    "Safety Concerns",
    "Staff Behavior",
    "Ticketing Problems",
]

ALLOWED_CATEGORIES = [AUTO_DETECT_LABEL] + MANUAL_CATEGORIES

# ──────────────────────────────────────────────────────────────
# CATEGORY DESCRIPTIONS  (TF-IDF cosine similarity categorizer)
# ──────────────────────────────────────────────────────────────
CATEGORY_DESCRIPTIONS: Dict[str, str] = {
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

# Pre-fit TF-IDF vectorizer on category descriptions (done once at import)
_CAT_LABELS  = list(CATEGORY_DESCRIPTIONS.keys())
_CAT_DESCS   = list(CATEGORY_DESCRIPTIONS.values())
_tfidf_vec   = TfidfVectorizer(ngram_range=(1, 2))
_cat_matrix  = _tfidf_vec.fit_transform(_CAT_DESCS)

# ──────────────────────────────────────────────────────────────
# STOPWORDS  (inline — no NLTK dependency)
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
# TEXT PREPROCESSING
# ──────────────────────────────────────────────────────────────
def preprocess_text(text: str) -> str:
    """
    Preprocessing pipeline (must mirror training pipeline):
      1. Lowercase
      2. Remove URLs
      3. Remove @mentions
      4. Remove punctuation + numbers
      5. Collapse whitespace
      6. Remove stopwords
    Returns empty string for null / blank input.
    """
    if not isinstance(text, str) or not text.strip():
        return ""
    text = text.lower()
    text = re.sub(r'http\S+|www\S+', ' ', text)
    text = re.sub(r'@\w+', ' ', text)
    text = re.sub(r'[^a-z\s]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    tokens = [w for w in text.split() if w not in _STOPWORDS and len(w) > 1]
    return ' '.join(tokens)

# ──────────────────────────────────────────────────────────────
# MODEL LOADING
# ──────────────────────────────────────────────────────────────
def _load_bundle(path: str, name: str) -> dict:
    """Load a {vectorizer, model, labels} pickle bundle."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"{name} not found at: {path}")
    with open(path, 'rb') as f:
        bundle = pickle.load(f)
    log.info(f"Loaded {name} — labels: {bundle['labels']}")
    return bundle


def load_models() -> tuple[dict, dict]:
    """Load category and severity model bundles. Fail-fast on missing files."""
    log.info("Loading pre-trained models...")
    cat_bundle = _load_bundle(CAT_MODEL_PATH, 'category_model.pkl')
    sev_bundle = _load_bundle(SEV_MODEL_PATH, 'severity_model.pkl')
    log.info("All models loaded successfully.")
    return cat_bundle, sev_bundle


def load_analytics_data() -> pd.DataFrame:
    """Load the processed dataset for analytics endpoint."""
    if not os.path.exists(PROCESSED_CSV):
        raise FileNotFoundError(f"Processed CSV not found: {PROCESSED_CSV}")
    try:
        df = pd.read_csv(PROCESSED_CSV, encoding='utf-8')
    except UnicodeDecodeError:
        df = pd.read_csv(PROCESSED_CSV, encoding='latin-1')
    return df


def load_cluster_summary() -> pd.DataFrame:
    """Load cluster_summary.csv (enriched with pattern flags)."""
    if not os.path.exists(CLUSTER_SUMMARY_CSV):
        raise FileNotFoundError(f"Cluster summary not found: {CLUSTER_SUMMARY_CSV}")
    for enc in ('utf-8', 'latin-1', 'cp1252'):
        try:
            return pd.read_csv(CLUSTER_SUMMARY_CSV, encoding=enc)
        except UnicodeDecodeError:
            continue
    raise RuntimeError(f"Cannot decode: {CLUSTER_SUMMARY_CSV}")


def categorize_text(text: str) -> Dict[str, Any]:
    """
    Categorize a complaint using TF-IDF cosine similarity against
    CATEGORY_DESCRIPTIONS.  Returns the best category + all scores.
    """
    cleaned = preprocess_text(text)
    if not cleaned:
        return {
            "category": "Unknown",
            "confidence": 0.0,
            "all_scores": {lbl: 0.0 for lbl in _CAT_LABELS},
        }
    query_vec = _tfidf_vec.transform([cleaned])
    scores    = cosine_similarity(query_vec, _cat_matrix)[0]
    best_idx  = int(np.argmax(scores))
    all_scores = {lbl: round(float(scores[i]), 4) for i, lbl in enumerate(_CAT_LABELS)}
    return {
        "category":   _CAT_LABELS[best_idx],
        "confidence": round(float(scores[best_idx]), 4),
        "all_scores": all_scores,
    }

# ──────────────────────────────────────────────────────────────
# PREDICTION LOGIC
# ──────────────────────────────────────────────────────────────
def predict_single(
    text: str,
    cat_bundle: dict,
    sev_bundle: dict,
) -> dict:
    """
    Preprocess → vectorize → predict category + severity + confidence.

    Returns:
        dict with category, severity, priority_flag,
              confidence_category, confidence_severity
    """
    cleaned = preprocess_text(text)

    # Fallback for empty text after cleaning
    if not cleaned:
        return {
            "category": "Unknown",
            "severity": "Low",
            "priority_flag": "Normal",
            "confidence_category": 0.0,
            "confidence_severity": 0.0,
        }

    # Category prediction
    cat_vec   = cat_bundle['vectorizer'].transform([cleaned])
    cat_proba = cat_bundle['model'].predict_proba(cat_vec)[0]
    cat_idx   = int(np.argmax(cat_proba))
    category  = cat_bundle['labels'][cat_idx]
    conf_cat  = round(float(cat_proba[cat_idx]), 4)

    # Severity prediction
    sev_vec   = sev_bundle['vectorizer'].transform([cleaned])
    sev_proba = sev_bundle['model'].predict_proba(sev_vec)[0]
    sev_idx   = int(np.argmax(sev_proba))
    severity  = sev_bundle['labels'][sev_idx]
    conf_sev  = round(float(sev_proba[sev_idx]), 4)

    # Priority flag
    priority_flag = "Critical" if severity == "High" else "Normal"

    return {
        "category": category,
        "severity": severity,
        "priority_flag": priority_flag,
        "confidence_category": conf_cat,
        "confidence_severity": conf_sev,
    }

def predict_with_category(
    text: str,
    selected_category: str,
    cat_bundle: dict,
    sev_bundle: dict,
) -> dict:
    """
    Unified prediction entry point.

    - If selected_category == AUTO_DETECT_LABEL:
        → run category_model to predict category
        → confidence_category = model probability (float)
    - If selected_category is one of the 6 manual labels:
        → skip category model entirely
        → use selected_category directly
        → confidence_category = None

    Severity prediction always runs regardless of category source.
    """
    cleaned = preprocess_text(text)

    # ── Fallback for empty text ──────────────────────────────
    if not cleaned:
        return {
            "final_category":      selected_category if selected_category != AUTO_DETECT_LABEL else "Unknown",
            "severity":            "Low",
            "priority_flag":       "Normal",
            "confidence_category": None,
            "confidence_severity": 0.0,
        }

    # ── Category: Auto Detect ────────────────────────────────
    if selected_category == AUTO_DETECT_LABEL:
        cat_vec   = cat_bundle['vectorizer'].transform([cleaned])
        cat_proba = cat_bundle['model'].predict_proba(cat_vec)[0]
        cat_idx   = int(np.argmax(cat_proba))
        final_category      = cat_bundle['labels'][cat_idx]
        confidence_category = round(float(cat_proba[cat_idx]), 4)
    # ── Category: Manual label ───────────────────────────────
    else:
        final_category      = selected_category
        confidence_category = None

    # ── Severity (always predicted) ──────────────────────────
    sev_vec   = sev_bundle['vectorizer'].transform([cleaned])
    sev_proba = sev_bundle['model'].predict_proba(sev_vec)[0]
    sev_idx   = int(np.argmax(sev_proba))
    severity  = sev_bundle['labels'][sev_idx]
    conf_sev  = round(float(sev_proba[sev_idx]), 4)

    priority_flag = "Critical" if severity == "High" else "Normal"

    return {
        "final_category":      final_category,
        "severity":            severity,
        "priority_flag":       priority_flag,
        "confidence_category": confidence_category,
        "confidence_severity": conf_sev,
    }


# ──────────────────────────────────────────────────────────────
# FASTAPI APPLICATION
# ──────────────────────────────────────────────────────────────
app = FastAPI(
    title="Railway Complaint Intelligence API",
    description=(
        "AI-driven complaint classification, severity tagging, "
        "and analytics for Indian Railways."
    ),
    version="1.0.0",
)

# CORS — allow all origins (React dev server on any port)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Load models at startup (once, stays in memory) ──────────
@app.on_event("startup")
async def startup_event():
    try:
        app.state.cat_bundle, app.state.sev_bundle = load_models()
        app.state.analytics_df = load_analytics_data()
        log.info(
            f"Analytics data loaded: "
            f"{len(app.state.analytics_df):,} records"
        )
        app.state.cluster_summary_df = load_cluster_summary()
        log.info(
            f"Cluster summary loaded: "
            f"{len(app.state.cluster_summary_df):,} clusters"
        )
    except FileNotFoundError as e:
        log.error(f"Startup failed: {e}")
        raise

# ──────────────────────────────────────────────────────────────
# PYDANTIC REQUEST / RESPONSE SCHEMAS
# ──────────────────────────────────────────────────────────────
class ComplaintRequest(BaseModel):
    text: str = Field(
        ...,
        min_length=1,
        example="Train delayed by 4 hours and toilets are dirty",
    )
    selected_category: str = Field(
        ...,
        example="Auto Detect with AI",
        description=(
            "One of the 6 manual category labels, or \""
            + AUTO_DETECT_LABEL
            + "\" to use the ML model."
        ),
    )


class PredictionResponse(BaseModel):
    final_category:      str
    severity:            str
    priority_flag:       str
    confidence_category: Optional[float]   # null when manual label used
    confidence_severity: float


class BulkComplaintRequest(BaseModel):
    complaints: List[str] = Field(
        ...,
        min_length=1,
        example=["Train delayed", "Food was stale and overpriced"],
    )


class BulkPredictionResponse(BaseModel):
    results: List[PredictionResponse]
    total: int


class AnalyticsResponse(BaseModel):
    total_complaints: int
    category_distribution: dict
    severity_distribution: dict
    high_priority_count: int


# ── Categorization schemas ────────────────────────────────────
class CategorizeRequest(BaseModel):
    text: str = Field(
        ...,
        min_length=1,
        example="Toilet was extremely dirty and smelled terrible",
    )


class CategorizeResponse(BaseModel):
    category:   str
    confidence: float
    all_scores: Dict[str, float]


class CategoryStat(BaseModel):
    category:         str
    complaint_count:  int
    percentage:       float


class CategoriesResponse(BaseModel):
    total_complaints: int
    categories:       List[CategoryStat]


# ── Pattern schemas ───────────────────────────────────────────
class PatternCluster(BaseModel):
    cluster_id:              int
    cluster_label:           str
    total_complaints:        int
    cluster_percentage:      float
    dominant_category:       Optional[str]
    top_keywords:            Optional[str]
    avg_severity:            Optional[float]
    growth_rate:             Optional[float]
    risk_score:              Optional[float]
    recurring_pattern_flag:  bool
    emerging_pattern_flag:   bool
    critical_pattern_flag:   bool


class PatternsResponse(BaseModel):
    total_clusters: int
    clusters:       List[PatternCluster]


class PatternSummaryResponse(BaseModel):
    total_clusters:     int
    recurring_count:    int
    emerging_count:     int
    critical_count:     int
    top_risk_cluster:   Optional[PatternCluster]
    recurring_clusters: List[PatternCluster]
    emerging_clusters:  List[PatternCluster]
    critical_clusters:  List[PatternCluster]

# ──────────────────────────────────────────────────────────────
# ENDPOINTS
# ──────────────────────────────────────────────────────────────

# 1. Health Check
@app.get("/", tags=["Health"])
async def health_check():
    """Returns API status."""
    return {"status": "API running"}


# 2. Single Prediction
@app.post("/predict", response_model=PredictionResponse, tags=["Prediction"])
async def predict_complaint(request: ComplaintRequest):
    """
    Predict severity (and optionally category) for a single complaint.

    **selected_category** behaviour:
    - `"Auto Detect with AI"` → category_model.pkl predicts the category;
      `confidence_category` is the model probability.
    - Any of the 6 manual labels → category is used as-is;
      `confidence_category` is `null`.

    Severity is always predicted by severity_model.pkl.
    """
    # ── Validate selected_category ───────────────────────────
    if request.selected_category not in ALLOWED_CATEGORIES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Invalid selected_category: '{request.selected_category}'. "
                f"Allowed values: {ALLOWED_CATEGORIES}"
            ),
        )

    try:
        result = predict_with_category(
            request.text,
            request.selected_category,
            app.state.cat_bundle,
            app.state.sev_bundle,
        )
        log.info(
            f"Prediction | mode={'AUTO' if request.selected_category == AUTO_DETECT_LABEL else 'MANUAL'} "
            f"final_category={result['final_category']} "
            f"severity={result['severity']} "
            f"priority={result['priority_flag']}"
        )
        return result
    except Exception as e:
        log.error(f"Prediction error: {e}")
        raise HTTPException(status_code=500, detail=f"Prediction failed: {str(e)}")


# 3. Bulk Prediction
@app.post("/predict-batch", response_model=BulkPredictionResponse, tags=["Prediction"])
async def predict_batch(request: BulkComplaintRequest):
    """
    Predict category and severity for a list of complaint texts.

    - Accepts up to 500 complaints per call
    - Returns list of individual predictions
    """
    if len(request.complaints) > 500:
        raise HTTPException(
            status_code=400,
            detail="Batch size cannot exceed 500 complaints per request.",
        )

    try:
        results = [
            predict_single(text, app.state.cat_bundle, app.state.sev_bundle)
            for text in request.complaints
        ]
        log.info(f"Batch prediction: {len(results)} complaints processed.")
        return {"results": results, "total": len(results)}
    except Exception as e:
        log.error(f"Batch prediction error: {e}")
        raise HTTPException(status_code=500, detail=f"Batch prediction failed: {str(e)}")


# 4. Analytics Summary
@app.get("/analytics", response_model=AnalyticsResponse, tags=["Analytics"])
async def get_analytics():
    """
    Returns summary statistics from the processed dataset:
    - Total complaint count
    - Category distribution
    - Severity distribution
    - High-priority complaint count
    """
    try:
        df = app.state.analytics_df

        category_dist  = df['category'].value_counts().to_dict()
        severity_dist  = (
            df['severity']
            .value_counts()
            .reindex(['High', 'Medium', 'Low'], fill_value=0)
            .to_dict()
        )
        high_priority  = int(
            df['priority_flag'].eq('Critical').sum()
            if 'priority_flag' in df.columns
            else df['severity'].eq('High').sum()
        )

        return {
            "total_complaints"     : len(df),
            "category_distribution": category_dist,
            "severity_distribution": severity_dist,
            "high_priority_count"  : high_priority,
        }
    except Exception as e:
        log.error(f"Analytics error: {e}")
        raise HTTPException(status_code=500, detail=f"Analytics failed: {str(e)}")

# ──────────────────────────────────────────────────────────────
# CATEGORIZATION ENDPOINTS
# ──────────────────────────────────────────────────────────────

# 5. Single Categorization (TF-IDF cosine similarity)
@app.post("/categorize", response_model=CategorizeResponse, tags=["Categorization"])
async def categorize_complaint(request: CategorizeRequest):
    """
    Categorize a single complaint using TF-IDF cosine similarity against
    predefined category descriptions.

    Returns the best matching **category**, its **confidence** score,
    and **all_scores** — cosine similarity against every category.

    Categories: Cleanliness | Delay Issues | Staff Behavior |
                Food Quality | Safety Concerns | Ticketing Problems
    """
    try:
        result = categorize_text(request.text)
        log.info(f"Categorize | category={result['category']} confidence={result['confidence']}")
        return result
    except Exception as e:
        log.error(f"Categorization error: {e}")
        raise HTTPException(status_code=500, detail=f"Categorization failed: {str(e)}")


# 6. Category Distribution from processed dataset
@app.get("/categories", response_model=CategoriesResponse, tags=["Categorization"])
async def get_categories():
    """
    Returns each category with its complaint count and percentage share
    from the processed dataset.
    """
    try:
        df    = app.state.analytics_df
        total = len(df)
        counts = df['category'].value_counts()
        categories = [
            CategoryStat(
                category=cat,
                complaint_count=int(cnt),
                percentage=round(float(cnt) / total * 100, 2),
            )
            for cat, cnt in counts.items()
        ]
        return CategoriesResponse(total_complaints=total, categories=categories)
    except Exception as e:
        log.error(f"Categories error: {e}")
        raise HTTPException(status_code=500, detail=f"Categories failed: {str(e)}")


# ──────────────────────────────────────────────────────────────
# PATTERN DETECTION ENDPOINTS
# ──────────────────────────────────────────────────────────────

def _df_to_clusters(df: pd.DataFrame) -> List[PatternCluster]:
    """Convert cluster summary DataFrame rows to PatternCluster objects."""
    clusters = []
    for _, row in df.iterrows():
        clusters.append(PatternCluster(
            cluster_id             = int(row['cluster_id']),
            cluster_label          = str(row.get('cluster_label', f"Cluster {int(row['cluster_id'])}")),
            total_complaints       = int(row.get('total_complaints', 0)),
            cluster_percentage     = round(float(row.get('cluster_percentage', 0.0)) * 100, 2),
            dominant_category      = str(row['dominant_category']) if pd.notna(row.get('dominant_category')) else None,
            top_keywords           = str(row['top_keywords'])       if pd.notna(row.get('top_keywords'))       else None,
            avg_severity           = round(float(row['avg_severity']), 3)  if pd.notna(row.get('avg_severity'))  else None,
            growth_rate            = round(float(row['growth_rate']) * 100, 2) if pd.notna(row.get('growth_rate')) else None,
            risk_score             = round(float(row['risk_score']), 4)    if pd.notna(row.get('risk_score'))    else None,
            recurring_pattern_flag = bool(row.get('recurring_pattern_flag', False)),
            emerging_pattern_flag  = bool(row.get('emerging_pattern_flag', False)),
            critical_pattern_flag  = bool(row.get('critical_pattern_flag', False)),
        ))
    return clusters


# 7. All Patterns
@app.get("/patterns", response_model=PatternsResponse, tags=["Pattern Detection"])
async def get_all_patterns():
    """
    Returns all complaint clusters with their pattern flags:
    - **recurring_pattern_flag** — cluster share > 10% of all complaints
    - **emerging_pattern_flag**  — peak 3-day growth rate > 30%
    - **critical_pattern_flag**  — composite risk score > 0.60

    Clusters are sorted by risk score (highest first).
    """
    try:
        df = app.state.cluster_summary_df.sort_values('risk_score', ascending=False)
        clusters = _df_to_clusters(df)
        return PatternsResponse(total_clusters=len(clusters), clusters=clusters)
    except Exception as e:
        log.error(f"Patterns error: {e}")
        raise HTTPException(status_code=500, detail=f"Patterns failed: {str(e)}")


# 8. Recurring Patterns
@app.get("/patterns/recurring", response_model=PatternsResponse, tags=["Pattern Detection"])
async def get_recurring_patterns():
    """
    Returns only clusters flagged as **recurring** — those accounting for
    more than 10% of all complaints. These represent persistent, high-volume
    problem areas.
    """
    try:
        df = app.state.cluster_summary_df
        filtered = df[df['recurring_pattern_flag'] == True].sort_values('cluster_percentage', ascending=False)
        clusters = _df_to_clusters(filtered)
        return PatternsResponse(total_clusters=len(clusters), clusters=clusters)
    except Exception as e:
        log.error(f"Recurring patterns error: {e}")
        raise HTTPException(status_code=500, detail=f"Recurring patterns failed: {str(e)}")


# 9. Emerging Patterns
@app.get("/patterns/emerging", response_model=PatternsResponse, tags=["Pattern Detection"])
async def get_emerging_patterns():
    """
    Returns only clusters flagged as **emerging** — those with a peak
    3-day rolling growth rate exceeding 30%. These represent rapidly
    escalating complaint areas that need early intervention.
    """
    try:
        df = app.state.cluster_summary_df
        filtered = df[df['emerging_pattern_flag'] == True].sort_values('growth_rate', ascending=False)
        clusters = _df_to_clusters(filtered)
        return PatternsResponse(total_clusters=len(clusters), clusters=clusters)
    except Exception as e:
        log.error(f"Emerging patterns error: {e}")
        raise HTTPException(status_code=500, detail=f"Emerging patterns failed: {str(e)}")


# 10. Critical Patterns
@app.get("/patterns/critical", response_model=PatternsResponse, tags=["Pattern Detection"])
async def get_critical_patterns():
    """
    Returns only clusters flagged as **critical** — composite risk score > 0.60.

    Risk score formula:
    `risk = 0.5 × size_norm + 0.3 × growth_norm + 0.2 × severity_norm`
    """
    try:
        df = app.state.cluster_summary_df
        filtered = df[df['critical_pattern_flag'] == True].sort_values('risk_score', ascending=False)
        clusters = _df_to_clusters(filtered)
        return PatternsResponse(total_clusters=len(clusters), clusters=clusters)
    except Exception as e:
        log.error(f"Critical patterns error: {e}")
        raise HTTPException(status_code=500, detail=f"Critical patterns failed: {str(e)}")


# 11. Pattern Summary
@app.get("/patterns/summary", response_model=PatternSummaryResponse, tags=["Pattern Detection"])
async def get_pattern_summary():
    """
    Returns a high-level overview of detected patterns:
    - Count of recurring / emerging / critical clusters
    - The single highest-risk cluster
    - Full lists of each flagged group
    """
    try:
        df = app.state.cluster_summary_df

        recurring = df[df['recurring_pattern_flag'] == True].sort_values('cluster_percentage', ascending=False)
        emerging  = df[df['emerging_pattern_flag']  == True].sort_values('growth_rate', ascending=False)
        critical  = df[df['critical_pattern_flag']  == True].sort_values('risk_score', ascending=False)

        top_risk_row   = df.sort_values('risk_score', ascending=False).iloc[0] if len(df) > 0 else None
        top_risk_cluster = _df_to_clusters(top_risk_row.to_frame().T)[0] if top_risk_row is not None else None

        return PatternSummaryResponse(
            total_clusters     = len(df),
            recurring_count    = len(recurring),
            emerging_count     = len(emerging),
            critical_count     = len(critical),
            top_risk_cluster   = top_risk_cluster,
            recurring_clusters = _df_to_clusters(recurring),
            emerging_clusters  = _df_to_clusters(emerging),
            critical_clusters  = _df_to_clusters(critical),
        )
    except Exception as e:
        log.error(f"Pattern summary error: {e}")
        raise HTTPException(status_code=500, detail=f"Pattern summary failed: {str(e)}")


# ──────────────────────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    uvicorn.run(
        "api:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
