"""Keep gateway timings, client estimates and elapsed windows distinct."""
from bisect import bisect_left

FIELDS = ("run_id", "response", "response_end", "clock", "from_event", "to_event",
          "from_line", "to_line", "start_ms", "end_ms", "elapsed_ms")


def minimax(events):
    """Yield previous completion, first reasoning, first child start for each batch."""
    active = False
    previous = child = None
    for event in events:
        if event["type"] == "item.started":
            if not active:
                active = True
                first, child = event, None
            if child is None and event["item"].get("toolCall", {}).get("parentToolCallId"):
                child = event
        if event["type"] == "item.completed":
            if active:
                yield previous, first, child
            active = False
            previous = event


def annotate(r, events, usage):
    windows = []
    rid = r["run_id"]
    fmt = r.get("format", r["agent"])

    def window(first, last, clock, left, right, start, end, a=None, b=None):
        if start is not None and end is not None and end >= start:
            windows.append(dict(zip(FIELDS, (rid, first, last, clock, left, right,
                                            a, b, start, end, end-start), strict=True)))

    for u in usage:
        u.update(estimated_ttft_ms=None, estimated_latency_ms=None)
    if fmt == "mcode":
        for u, (prev, first, child) in zip(usage, minimax(events), strict=True):
            if (u["ttft_ms"] is None and prev and child and
                    first["item"]["type"] == "reasoning" and
                    prev["ms"] <= first["ms"] <= child["ms"]):
                u["estimated_ttft_ms"] = first["ms"] - prev["ms"]
                u["estimated_latency_ms"] = child["ms"] - prev["ms"]
    if fmt == "codex":
        replies = [e["line"] for e in events if e["type"] == "response_item"
                   and e["payload"]["type"] in ("function_call_output", "custom_tool_call_output")]
        for u in usage:
            pos = bisect_left(replies, u["line"])
            if u["ttft_ms"] is None and pos and u["response"] > 1:
                line = replies[pos-1]
                if line > usage[u["response"]-2]["line"]:
                    window(u["response"], u["response"], "client", "tool_output", "usage_record",
                           events[line-1]["ms"], u["event_ms"], line, u["line"])
    if fmt == "dsh":
        before = None
        for u in usage:
            if u["ttft_ms"] is None:
                continue
            if before and before["response"] + 1 < u["response"]:
                window(before["response"]+1, u["response"]-1, "gateway",
                       "previous_request_end", "next_request_start",
                       before["start_ms"]+before["latency_ms"], u["start_ms"])
            before = u
    return windows
