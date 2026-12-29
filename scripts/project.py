"""Project reviewed archive tables to a NEW empty directory. No native text is copied."""
import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

FIELDS = {
    "trials": "run_id task agent mode repeat version task_hash selected_update timeout reward agent_ms client_requests total_tokens cache_read output_tokens",
    "responses": "run_id response response_end line event_ms input_tokens cache_read uncached_input output_tokens total_tokens start_ms latency_ms ttft_ms gateway_failed http_status gateway_error estimated_ttft_ms estimated_latency_ms",
    "tools": "run_id visible_round line call_id parent_id name argument_bytes event_ms reply_line reply_bytes",
    "timing_windows": "run_id response response_end clock from_event to_event from_line to_line start_ms end_ms elapsed_ms",
}
LABELS = set("task agent mode version name clock from_event to_event".split())


def safe_id(value):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*", value):
        raise ValueError("invalid run_id")
    return value


def convert(key, value):
    if key == "run_id":
        return safe_id(value)
    if key in LABELS and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}", value):
        return value
    if key == "task_hash" and re.fullmatch("[a-f0-9]{64}", value):
        return value
    if key in ("selected_update","timeout"):
        return {"True":True, "False":False}[value]
    if key == "gateway_error":
        return {"":None, "unexpected EOF":"unexpected EOF"}[value]
    if key in ("call_id","parent_id"):
        return value  # replaced below before any output
    return int(value) if value else None


def project(source, target):
    events = defaultdict(list)
    ids = {}
    for kind, fields in FIELDS.items():
        with (source/"data"/(kind+".csv")).open(encoding="utf8", newline="") as f:
            for raw in csv.DictReader(f):
                row = {k:convert(k,raw[k]) for k in fields.split()}
                rid = row.pop("run_id")
                if kind == "tools":
                    key = rid, row["call_id"]
                    if not key[1] or key in ids:
                        raise ValueError("duplicate tool")
                    ids[key] = f"t{len(ids)+1}"
                events[rid].append(dict(kind=kind, **row))
    target.mkdir(parents=True, exist_ok=False)
    for rid, rows in events.items():
        path = target/(rid+".jsonl")
        path.parent.mkdir(exist_ok=True)
        with path.open("x", encoding="utf8", newline="\n") as f:
            for row in rows:
                if row["kind"] == "tools":
                    for field in ("call_id","parent_id"):
                        row[field] = ids[rid,row[field]] if row[field] else None
                print(json.dumps(row, separators=(",",":")), file=f)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    project(args.source, args.target)
