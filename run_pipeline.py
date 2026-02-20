"""
Full Pipeline Runner — New Dataset
====================================
Bootstraps the new dataset (railway_complaints_relevant_only.csv)
into the pipeline and runs all enrichment stages in order.

Stages executed:
  3. categorize_complaints.py
  4. severity_detection_rulebased.py
  5. complaint_intelligence_layer.py
  6. backend_engine.py
  7. recurring_issue_detector.py
  8. cluster_interpreter.py
  9. pattern_intelligence.py

Usage:
  python run_pipeline.py
"""

import os
import sys
import shutil
import subprocess
import time

_BASE       = os.path.dirname(os.path.abspath(__file__))
_DATA_RAW   = os.path.join(_BASE, 'data', 'raw')
_DATA_OUT   = os.path.join(_BASE, 'data', 'output')
_SCRIPTS    = os.path.join(_BASE, 'scripts')

NEW_DATASET = os.path.join(_DATA_RAW, 'railway_complaints_relevant_only.csv')
MERGED_CSV  = os.path.join(_DATA_OUT, 'train_converted_merged.csv')

STAGES = [
    ('Stage 3', 'categorize_complaints.py'),
    ('Stage 4', 'severity_detection_rulebased.py'),
    ('Stage 5', 'complaint_intelligence_layer.py'),
    ('Stage 6', 'backend_engine.py'),
    ('Stage 7', 'recurring_issue_detector.py'),
    ('Stage 8', 'cluster_interpreter.py'),
    ('Stage 9', 'pattern_intelligence.py'),
]


def banner(msg: str, char: str = '=') -> None:
    line = char * 60
    print(f"\n{line}")
    print(f"  {msg}")
    print(f"{line}\n")


def run_stage(label: str, script_name: str) -> None:
    script_path = os.path.join(_SCRIPTS, script_name)
    banner(f"{label} — {script_name}")
    start = time.time()
    result = subprocess.run(
        [sys.executable, script_path],
        env={**os.environ, 'PYTHONIOENCODING': 'utf-8'},
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    elapsed = time.time() - start
    if result.returncode != 0:
        print(f"\n[ERROR] {label} failed with exit code {result.returncode}")
        print("Aborting pipeline.")
        sys.exit(result.returncode)
    print(f"\n[OK] {label} completed in {elapsed:.1f}s")


def main():
    banner("PIPELINE RUNNER — railway_complaints_relevant_only.csv")

    # ── Validate new dataset exists ──────────────────────────
    if not os.path.exists(NEW_DATASET):
        print(f"[ERROR] New dataset not found: {NEW_DATASET}")
        sys.exit(1)

    # ── Step 1: Copy new dataset to expected Stage-2 output path ──
    banner("Bootstrap — copy new dataset → train_converted_merged.csv", '-')
    shutil.copy2(NEW_DATASET, MERGED_CSV)
    print(f"[COPY]  {NEW_DATASET}")
    print(f"    ->  {MERGED_CSV}")

    # Validate copy
    import pandas as pd
    df = pd.read_csv(MERGED_CSV, encoding='utf-8')
    print(f"[OK]    {len(df):,} records ready for pipeline.")
    print(f"        Columns: {list(df.columns)}")

    # ── Step 2: Run each stage ────────────────────────────────
    total_start = time.time()
    for label, script in STAGES:
        run_stage(label, script)

    total_elapsed = time.time() - total_start
    banner(f"ALL STAGES COMPLETE  ({total_elapsed:.0f}s total)")
    print("Outputs updated:")
    outputs = [
        'train_converted_merged.csv',
        'train_categorized.csv',
        'train_converted_final.csv',
        'train_converted_intelligence.csv',
        'backend_processed.csv',
        'recurring_clusters_summary.csv',
        'train_converted_intelligence_labeled.csv',
        'cluster_summary.csv',
        'train_converted_intelligence_risk_scored.csv',
    ]
    for f in outputs:
        path = os.path.join(_DATA_OUT, f)
        if os.path.exists(path):
            size_kb = os.path.getsize(path) / 1024
            print(f"  [OK]  {f:<52} {size_kb:>8.1f} KB")
        else:
            print(f"  [--]  {f} (not found)")
    print()


if __name__ == '__main__':
    main()
