"""Local command for the fixed neutral fictional first-pass worksheet only."""
import argparse
import csv
import json
import sys
from pathlib import Path
from .assessment_neutral_notice_worksheet_20261207 import compare_worksheet

def main(argv=None, *, stdout=None, stderr=None):
    parser=argparse.ArgumentParser(description="Validate and compare a returned fictional neutral notice worksheet. No approval or model execution.")
    parser.add_argument("worksheet",type=Path,help="Completed first-pass CSV")
    args=parser.parse_args(argv)
    stdout=sys.stdout if stdout is None else stdout
    stderr=sys.stderr if stderr is None else stderr
    try:
        with args.worksheet.open("rb") as handle:
            raw=handle.read(64001)
        if len(raw)>64000:raise ValueError("Size limit")
        result=compare_worksheet(raw.decode("utf-8"))
    except (OSError,UnicodeError,ValueError,csv.Error):
        print("Worksheet rejected: check file encoding, size, exact columns, all 12 IDs, provenance and review declarations.",file=stderr)
        return 2
    print(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True),file=stdout)
    return 0

if __name__=="__main__":
    raise SystemExit(main())
