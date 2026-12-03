"""Validate and summarize the four annotated decision results."""
import sys
from pathlib import Path

from prepare_annotated_decide import FIELDS, check_keys, index, jsonl

root = Path(sys.argv[1])
reference = index(jsonl(Path("results/test100/mainprompt_v3.jsonl")), ("qid",))
for condition in ("supported_only", "labeled"):
    for prompt in ("decide", "d4_both_orders"):
        path = root / "decide" / f"v3_{condition}__{prompt}.jsonl"
        results = index(jsonl(path), ("qid",))
        check_keys(reference, results)
        if any(row[field] != reference[key][field]
               for key, row in results.items() for field in FIELDS):
            raise ValueError(f"Question fields changed in {path}")
        correct = sum(row["correct"] for row in results.values())
        unparsed = sum(row["pred"] is None for row in results.values())
        changed = sum(row["pred"] != reference[key]["pred"] for key, row in results.items())
        print(f"{condition} / {prompt}: {correct}/{len(results)}, {unparsed} unparseable, {changed} changed vs original v3")
