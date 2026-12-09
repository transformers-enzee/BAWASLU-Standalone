"""Evaluate saved predictions against an authorized local benchmark JSON file.

Usage from backend: python -m app.assessment_eval_cli_v13 labels.json predictions.json
No network, database, secrets or model invocation. Reports contain aggregate metrics
and case IDs only; keep source data and labels outside version control.
"""
import argparse
import json
from pathlib import Path
from .assessment_dimensions_v13 import evaluate_dimensions

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('labels',type=Path);p.add_argument('predictions',type=Path)
    p.add_argument('--split',choices=['refine','holdout'],default='holdout')
    args=p.parse_args()
    labels=json.loads(args.labels.read_text(encoding='utf-8'))
    predictions=json.loads(args.predictions.read_text(encoding='utf-8'))
    print(json.dumps(evaluate_dimensions(labels,predictions,args.split),indent=2,ensure_ascii=False))

if __name__=='__main__':main()
