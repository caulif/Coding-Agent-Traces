"""Offline cross-checks for one independent dataset or the entire repository."""
import argparse
import hashlib
import sys
from collections import Counter
sys.dont_write_bytecode = True
import calibrate
from privacy import screen
from rebuild import ROOT, directory, load, require, settings, write_tables


def manifest(base):
    result = []
    for f in sorted(base.rglob("*"), key=lambda p:p.relative_to(base).as_posix()):
        rel = f.relative_to(base)
        if "__pycache__" in rel.parts:
            continue
        require(not f.is_symlink(), str(f))
        if f.is_file() and f != base/"SHA256SUMS":
            result.append(hashlib.sha256(f.read_bytes()).hexdigest()+"  "+rel.as_posix())
    return ("\n".join(result)+"\n").encode("utf-8")


def load_results(base):
    import json
    rows = json.loads((base/"evidence/results.json").read_text(encoding="utf-8"))
    result = {r["run_id"]:r for r in rows}
    require(len(result)==len(rows), "duplicate evidence")
    return result


def verify(base, seal=False):
    cfg = settings(base)
    tables = write_tables(base, check=True)
    runs = load(base/"evidence/runs.jsonl")
    if cfg.get("calibration"):
        calibrate.recover(base, runs, check=True)
    for r in runs:
        raw = (base/r["trace"]).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == r["trace_sha256"], r["run_id"])
        warning = screen(raw)
        require(not warning, (r["run_id"], warning))
    totals, ends = Counter(), Counter()
    measured, estimates, spans = set(), set(), set()
    for row in tables["responses"]:
        rid, n = row["run_id"], row["response"]
        require(n == ends[rid]+1 == row["response_end"], rid)
        ends[rid] = n
        totals[rid] += row["total_tokens"]
        if row["ttft_ms"] is not None:
            measured.add((rid,n))
        if row["estimated_ttft_ms"] is not None:
            require(0 <= row["estimated_ttft_ms"] <= row["estimated_latency_ms"], rid)
            estimates.add((rid,n))
    for w in tables["timing_windows"]:
        for n in range(w["response"], w["response_end"]+1):
            key = (w["run_id"], n)
            require(key not in spans and 1 <= n <= ends[key[0]], key)
            spans.add(key)
    require(not (measured & estimates or (measured | estimates) & spans), "duplicate timing")
    for t in tables["trials"]:
        rid = t["run_id"]
        require(totals[rid] == t["total_tokens"] and ends[rid] == t["visible_rounds"], rid)
    actual = dict(runs=len(runs), selected_updates=sum(r["selected_update"] for r in runs),
                  events=sum(r["event_count"] for r in runs),
                  passed=sum(t["passed"] for t in tables["trials"]),
                  responses=sum(ends.values()), tokens=sum(totals.values()),
                  pairs=len(tables["pairs"]), tools=len(tables["tools"]), timed=len(measured),
                  estimated=len(estimates), windows=len(tables["timing_windows"]),
                  window_rounds=len(spans), errors_timed=sum(bool(u["gateway_failed"]) for u in tables["responses"]),
                  timed_runs=sum(t["gateway_matched"] for t in tables["trials"]))
    if cfg.get("client_metrics"):
        evidence = load_results(base)
        actual["client_durations"] = sum(u["client_duration_ms"] is not None for u in tables["responses"])
        actual["client_first_tokens"] = sum(u["client_first_token_ms"] is not None for u in tables["responses"])
        require(set(evidence) == set(ends), "client evidence")
        require(all(t["reply_line"] is not None for t in tables["tools"]), "unpaired PI tool")
        for t in tables["trials"]:
            rid = t["run_id"]
            row = evidence[rid]
            require((row["requests"],row["outer"],row["nested"]) ==
                    (t["responses"],t["outer_calls"],t["nested_recorded"]), rid)
            require(sum(u["reasoning_tokens"] for u in tables["responses"] if u["run_id"]==rid)
                    == row["reasoning_tokens"], rid)
    for k,v in cfg["expected"].items():
        require(actual[k] == v, (k, actual[k], v))
    digest = manifest(base)
    dest = base/"SHA256SUMS"
    if seal:
        dest.write_bytes(digest)
    require(dest.read_bytes() == digest, "File list or SHA-256 mismatch")
    print("Verified", cfg["id"], actual)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--batch")
    group.add_argument("--all", action="store_true")
    parser.add_argument("--seal", action="store_true", help="write checksum list after validation")
    args = parser.parse_args()
    if args.batch:
        verify(directory(args.batch), args.seal)
    else:
        if args.seal:
            parser.error("--seal requires --batch")
        batches = sorted(p.name for p in (ROOT/"batches").iterdir() if p.is_dir())
        require(batches, "no batches found")
        for name in batches:
            verify(directory(name))
