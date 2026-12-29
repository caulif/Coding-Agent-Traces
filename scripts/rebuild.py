"""Rebuild public tables from the selected native runs. Python 3.10+."""
import argparse
import sys
sys.dont_write_bytecode = True
import calibrate
import qk
import timing
import re
from datetime import datetime
import csv
import io
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def directory(name):
    require(re.fullmatch(r"[a-z0-9](?:[a-z0-9_-]|\.[a-z0-9_-])*", name), "invalid batch name")
    path = ROOT/"batches"/name
    require(path.resolve() == path and path.is_dir(), "invalid batch path")
    return path


def load(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def size(value):
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return len(value.encode("utf-8"))


def extract(r, split, base, config):
    rid, agent = r["run_id"], r.get("format", r["agent"])
    require(agent in {"claude","mcode","dsh","codex","standard","pi-desktop","kimi","qwen"}, (rid, "unknown format"))
    events = load(base / r["trace"])
    require(len(events) == r["event_count"], rid)
    active = False
    usage, calls, outputs, starts, refs = [], {}, {}, [], {}
    client_requests = 0
    total = None

    def call(key, name, args, parent=None):
        require(key not in calls, (rid, key))
        number = len(starts) if agent == "mcode" else len(usage) + 1
        if agent == "claude":
            number = list(refs).index(e["requestRef"]) + 1
        if agent == "pi-desktop":
            number = len(usage)
        if agent == "standard":
            number = e["response"]
        calls[key] = dict(run_id=rid, visible_round=number, line=e["line"], call_id=key, parent_id=parent,
                          name=name, argument_bytes=size(args), event_ms=e.get("ms"))

    def result(key, value):
        require(key not in outputs, (rid, key))
        outputs[key] = (e["line"], size(value))

    def record(t, c, o, line=None, ms=None, first=None, last=None):
        require(t >= c + o and min(c, o) >= 0, rid)
        usage.append(dict(run_id=rid, response=first or len(usage)+1,
                          response_end=last or len(usage)+1, line=line, event_ms=ms,
                          input_tokens=t-o, cache_read=c,
                          uncached_input=t-o-c, output_tokens=o, total_tokens=t))

    if agent in ("kimi", "qwen"):
        # Request order is known. No timestamp or exact line for the model response.
        slots = []
        for i, item in enumerate(r["usage"], 1):
            record(item["total"], item["cache"], item["output"])
            usage[-1].update(auxiliary=item["aux"], reasoning_tokens=item["reasoning"])
            if not item["aux"]:
                slots.extend([i] * item["proposed"])
        pos = 0
        for line, kind, key, value in qk.events(events, r):
            e = {"line": line}
            if kind == "call":
                name, args, parent = value
                call(key, name, args, parent)
                calls[key]["visible_round"] = calls[parent]["visible_round"] if parent else slots[pos]
                pos += int(not parent)
                if parent or args == "[withheld]" or args == {"redacted": True}:
                    calls[key]["argument_bytes"] = None
            elif kind == "result":
                result(key, value)
                if value == "[tool output withheld]" or calls[key]["parent_id"]:
                    outputs[key] = (line, None)
        require(pos == len(slots) and set(outputs) == set(calls), rid)
        events = []

    for line, e in enumerate(events, 1):
        e["line"] = line
        if "timestampMs" in e:
            e["ms"] = e["timestampMs"] - r["started_ms"]
        elif agent == "pi-desktop":
            dt = datetime.fromisoformat(e["occurredAt"].replace("Z","+00:00"))
            e["ms"] = round(dt.timestamp()*1000) - r["started_ms"]
        elif e.get("timestamp"):
            dt = datetime.fromisoformat(e["timestamp"].replace("Z","+00:00"))
            e["ms"] = round(dt.timestamp()*1000) - r["started_ms"]
        if r["timeout"] and e.get("ms", 0) > r.get("timeout_ms", config["timeout_ms"]):
            continue
        typ = e.get("type") if agent=="pi-desktop" else e["type"]
        if agent == "pi-desktop":
            event = e["payload"].get("event", {})
            typ = event.get("type")
            if typ == "usage":
                u = event["usage"]
                require(not u["cacheWriteTokens"] and u["totalTokens"] ==
                        u["inputTokens"] + u["cacheReadTokens"] + u["outputTokens"], rid)
                record(u["totalTokens"], u["cacheReadTokens"], u["outputTokens"], line, e["ms"])
                timing_data = u["modelCall"]
                duration = timing_data["durationMs"]
                first = timing_data.get("firstTokenMs")
                require(duration >= 0 and (first is None or 0 <= first <= duration), rid)
                usage[-1].update(client_duration_ms=duration, client_first_token_ms=first,
                                 provider_wait_ms=None, reasoning_tokens=u["reasoningTokens"])
                client_requests += 1
            elif typ == "message_end":
                m = event["message"]
                if m["role"] == "assistant" and m.get("usage"):
                    require(usage and usage[-1]["provider_wait_ms"] is None, rid)
                    usage[-1]["provider_wait_ms"] = m.get("providerWaitMs")
            elif typ == "tool_start":
                call(event["toolCallId"], event["toolName"], event["args"], e.get("nestedParentToolCallId"))
            elif typ == "tool_end":
                result(event["toolCallId"], event["result"])
        elif agent == "standard":
            # Portable interchange when a new client's native schema has no parser yet.
            if typ == "response":
                record(e["total_tokens"], e["cache_read"], e["output_tokens"], line, e.get("ms"))
            elif typ == "tool_call":
                call(e["id"], e["name"], e["input"], e.get("parent_id"))
            elif typ == "tool_result":
                result(e["id"], e["output"])
            else:
                raise ValueError((rid, line, typ))
        elif agent == "dsh":
            if e.get("phase") == "step_end":
                u = e["usage"]
                cache = u["totalTokens"] - u["inputTokens"] - u["outputTokens"]
                require(cache == u.get("cacheReadTokens", cache), rid)
                record(u["totalTokens"], cache, u["outputTokens"], e["line"])
            elif typ == "tool_call":
                call(e["callId"], e["tool"], e["input"])
            elif typ == "tool_result":
                result(e["callId"], e["result"])
        elif agent == "mcode":
            if typ == "item.started" and not active:
                starts.append(e)
                active = True
            if typ == "item.completed":
                active = False
            if typ == "turn.completed":
                u = e["usage"]
                total = (u["totalTokens"], u.get("cacheReadTokens", 0), u["outputTokens"])
            if typ == "item.completed" and "toolCall" in e.get("item", {}):
                u = e["item"]["toolCall"]
                call(u["id"], u["name"], u["input"], u.get("parentToolCallId"))
                result(u["id"], u["output"])
        elif agent == "codex":
            if typ not in ("token_usage_record","response_item"):
                continue
            p = e["payload"]
            if typ == "token_usage_record":
                u = p["usage"]
                record(u["total_tokens"], u["cached_input_tokens"], u["output_tokens"],
                       e["line"], e["ms"])
            elif p["type"] in ("function_call", "custom_tool_call"):
                call(p["call_id"], p["name"], p.get("arguments", p.get("input")))
            elif p["type"] in ("function_call_output", "custom_tool_call_output"):
                result(p["call_id"], p["output"])
        elif agent == "claude":
            if typ not in ("user","assistant","api-request"):
                continue
            client_requests += typ == "api-request"
            if typ == "assistant":
                refs[e["requestRef"]] = e
            content = e.get("message", {}).get("content", [])
            if isinstance(content, list):
                for b in content:
                    if b["type"] == "tool_use":
                        call(b["id"], b["name"], b["input"])
                    if b["type"] == "tool_result":
                        result(b["tool_use_id"], b.get("content", ""))
    for e in refs.values():
        u = e["message"]["usage"]
        c, o = u["cache_read_input_tokens"], u["output_tokens"]
        record(u["input_tokens"] + u["cache_creation_input_tokens"] + c + o,
               c, o, e["line"], e["ms"])
    g = r["gateway"]
    if agent == "mcode":
        require(total and len(starts) > 0, rid)
        require(len(g) == len(starts), rid)
        missing = [i for i, v in enumerate(g) if not v]
        fields = ("total_tokens","cache_read","output_tokens")
        if missing:
            require(missing == list(range(missing[0], missing[-1]+1)), rid)
            balance = [s - sum(v[k] for v in g if v) for s,k in zip(total, fields)]
        for i, (item, v) in enumerate(zip(starts, g)):
            if v:
                require(-3500 <= item["ms"]-v["start_ms"]-v["ttft_ms"] <= 11000, rid)
                record(*(v[k] for k in fields), item["line"], item["ms"], i+1, i+1)
            elif len(missing) == 1:
                record(*balance, item["line"], item["ms"], i+1, i+1)
            else:
                require(split and rid == calibrate.TARGET and missing == [2,3], rid)
                record(*split[i-2], item["line"], item["ms"], i+1, i+1)
    if usage:
        sums = tuple(sum(x[k] for x in usage) for k in ("total_tokens", "cache_read", "output_tokens"))
        require(total is None or sums == total, (rid, sums, total))
        total = sums
    require(usage and total, (rid, "no usable responses"))
    t, c, o = total
    require(t == r["expected_total"] and c in range(t-o+1), rid)
    require(r["expected_cache"] in (None, c) and r["expected_output"] in (None, o), rid)
    require(not g or len(g) == (len(starts) or len(usage)), rid)
    for u in usage:
        i = u["response"] - 1
        v = (g[i] or {}) if g else {}
        if v:
            require(0 <= v["ttft_ms"] <= v["latency_ms"], rid)
            if v.get("failed"):
                require(agent != "mcode" and v.get("error"), (rid, "failed request lacks evidence"))
            else:
                require(all(u[k] == v[k] for k in ("input_tokens","cache_read","output_tokens","total_tokens")), rid)
        for k in ("start_ms", "latency_ms", "ttft_ms"):
            u[k] = v.get(k)
        u.update(gateway_failed=int(v.get("failed",False)) if v else None,
                 http_status=v.get("http_status"), gateway_error=v.get("error"))
    windows = timing.annotate(r, events, usage)
    require(set(outputs) <= set(calls), rid)
    for key, row in calls.items():
        require(not row["parent_id"] or row["parent_id"] in calls, (rid, key))
        row["reply_line"], row["reply_bytes"] = outputs.get(key, (None, None))
        require(1 <= row["visible_round"] <= (len(starts) or len(usage)), rid)
    passed = int(r["reward"] == 1 and not r["timeout"])
    require(passed == r["expected_pass"], rid)
    trial = {k:r[k] for k in ("run_id","task","agent","mode","repeat","version","trace",
                              "task_hash","selected_update","timeout","reward","agent_ms")}
    trial.update(passed=passed, total_tokens=t, input_tokens=t-o, cache_read=c,
                 uncached_input=t-o-c, output_tokens=o, visible_rounds=len(starts) or len(usage),
                 responses=len(starts) or len(usage), complete_rounds=int(len(usage)==(len(starts) or len(usage))), first_input=usage[0]["input_tokens"] if usage else None,
                 client_requests=client_requests or None, gateway_matched=int(bool(g) and all(g)), timed_responses=sum(map(bool, g)),
                 outer_calls=sum(not x["parent_id"] for x in calls.values()),
                 nested_recorded=sum(bool(x["parent_id"]) for x in calls.values()) if agent in ("mcode","pi-desktop","qwen") else None,
                 reply_bytes=sum(x["reply_bytes"] or 0 for x in calls.values() if not x["parent_id"]))
    trial["estimated_responses"] = sum(u["estimated_ttft_ms"] is not None for u in usage)
    return trial, usage, list(calls.values()), windows


def settings(base):
    config = json.loads((base/"batch.json").read_text(encoding="utf-8"))
    require(config["schema_version"] == 1 and config["timeout_ms"] > 0, "batch config")
    require(config["id"] == base.name, "batch ID")
    return config


def rebuild(base):
    config = settings(base)
    tables = defaultdict(list)
    runs = load(base/"evidence/runs.jsonl")
    require(len(runs) == len(set(r["run_id"] for r in runs)), "run IDs")
    require(len(runs) == config["expected"]["runs"] == len({r["trace"] for r in runs}), "run count")
    require({str(f.relative_to(base).as_posix()) for f in (base/"traces").rglob("*.jsonl") if f.resolve() == f}
            == {r["trace"] for r in runs}, "trace manifest")
    require(not config.get("calibration") or
            config["calibration"] == "minimax-log-v1", "unknown calibration")
    split = calibrate.recover(base, runs) if config.get("calibration") else None
    for name in ("tools","gaps","pairs","timing_windows"):
        tables[name] = []
    for r in sorted(runs, key=lambda x:x["run_id"]):
        t, u, c, windows = extract(r, split, base, config)
        tables["timing_windows"].extend(windows)
        tables["trials"].append(t)
        tables["responses"].extend(u)
        tables["tools"].extend(c)
        if not t["gateway_matched"]:
            tables["gaps"].append(dict(run_id=t["run_id"], missing_timing=t["visible_rounds"]-t["timed_responses"],
                estimated_timing=t["estimated_responses"],
                window_rounds=sum(w["response_end"]-w["response"]+1 for w in windows),
                missing_individual_usage=sum(v["response_end"]-v["response"]+1 for v in u if v["response_end"]!=v["response"])))
    groups = defaultdict(list)
    for t in tables["trials"]:
        groups[t["agent"], t["mode"]].append(t)

    for (agent, mode), group in sorted(groups.items()):
        require(len({(x["task"], x["repeat"]) for x in group}) == len(group), agent)
        for task in sorted({t["task"] for t in group}):
            part = [x for x in group if x["task"] == task]
            tables["by_task"].append(dict(task=task, agent=agent, mode=mode, runs=len(part),
                passed=sum(x["passed"] for x in part), total_tokens=sum(x["total_tokens"] for x in part),
                visible_rounds=sum(x["visible_rounds"] for x in part)))
        tables["summary"].append(dict(agent=agent, mode=mode, runs=len(group),
            passed=sum(x["passed"] for x in group), timeouts=sum(x["timeout"] for x in group),
            total_tokens=sum(x["total_tokens"] for x in group),
            visible_rounds=sum(x["visible_rounds"] for x in group),
            per_response_runs=sum(x["complete_rounds"] for x in group),
            timed_runs=sum(x["gateway_matched"] for x in group)))
    baseline = config.get("baseline")
    for (agent, mode), group in sorted(groups.items()):
        if not baseline or mode == baseline:
            continue
        refs = {(x["task"],x["repeat"]):x for x in groups.get((agent,baseline), [])}
        for t in group:
            b = refs.get((t["task"], t["repeat"]))
            if not b:
                continue
            tables["pairs"].append(dict(task=t["task"], agent=agent, repeat=t["repeat"],
                baseline_run=b["run_id"], comparison_run=t["run_id"], mode=mode,
                same_task_hash=int(b["task_hash"]==t["task_hash"]), both_passed=b["passed"]*t["passed"],
                both_response_usage=b["complete_rounds"]*t["complete_rounds"],
                both_timed=b["gateway_matched"]*t["gateway_matched"],
                delta_tokens=t["total_tokens"]-b["total_tokens"],
                delta_visible_rounds=t["visible_rounds"]-b["visible_rounds"]))
    return tables


EMPTY = {
    "timing_windows": timing.FIELDS,
    "tools": "run_id visible_round line call_id parent_id name argument_bytes event_ms reply_line reply_bytes".split(),
    "gaps": "run_id missing_timing estimated_timing window_rounds missing_individual_usage".split(),
    "pairs": "task agent repeat baseline_run comparison_run mode same_task_hash both_passed both_response_usage both_timed delta_tokens delta_visible_rounds".split(),
}


def write_tables(base, check=False):
    tables = rebuild(base)
    target = base/"data"
    require(target.resolve() == target, "invalid data directory")
    if not check:
        target.mkdir(exist_ok=True)
    for name, rows in tables.items():
        dest = target/(name+".csv")
        require(not dest.is_symlink(), "invalid destination")
        buf = io.StringIO(newline="")
        writer = csv.DictWriter(buf, list(rows[0]) if rows else EMPTY[name], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        raw = buf.getvalue().encode("utf-8")
        if check:
            require(dest.read_bytes() == raw, name)
        else:
            dest.write_bytes(raw)
        print(name, len(rows))
    return tables


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="compare without writing")
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    write_tables(directory(args.batch), args.check)
