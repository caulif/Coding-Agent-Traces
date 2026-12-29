"""Read the redacted client streams. Nested Qwen tool metadata comes from telemetry."""
from collections import defaultdict


def events(stream, run):
    children = defaultdict(list)
    for item in run["nested"]:
        children[item["parent"]].append(item)
    seen = set()
    for line, e in enumerate(stream, 1):
        if run["agent"] == "kimi":
            if e["role"] == "tool":
                yield line, "result", e["tool_call_id"], e["content"]
            if e["role"] != "assistant":
                continue
            if e.get("content"):
                yield line, "text", None, e["content"]
            for c in e.get("tool_calls", []):
                key = c["id"]
                if key not in seen:
                    seen.add(key)
                    fn = c["function"]
                    yield line, "call", key, (fn["name"], fn["arguments"], None)
        elif e["type"] in ("assistant", "user"):
            for c in e["message"]["content"]:
                kind = c["type"]
                if kind == "tool_use":
                    key = c["id"]
                    yield line, "call", key, (c["name"], c["input"], None)
                    for child in children.pop(key, []):
                        yield line, "call", child["id"], (child["tool"], None, key)
                        yield line, "result", child["id"], {"telemetry_success": child["success"]}
                elif kind == "tool_result":
                    yield line, "result", c["tool_use_id"], c["content"]
                elif kind in ("thinking", "text"):
                    yield line, kind, None, c[kind]
    if children:
        raise ValueError("Missing parent call")
