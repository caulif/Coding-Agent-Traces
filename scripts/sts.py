"""Convert native events into HF Session Trace Simple Format without changing inputs."""
from collections import Counter
from datetime import datetime
import json
import re
import qk

from rebuild import load, require


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def display(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(display(v) for v in value)
    if isinstance(value, dict):
        if value.get("type") in ("input_image","image"):
            return "[image in original JSONL]"
        if value.get("isError") and "content" in value:
            return "[tool error] " + display(value["content"])
        if isinstance(value.get("text"), str):
            return value["text"]
        if "content" in value:
            return display(value["content"])
    return compact(value)


def messages(path, agent, run=None):
    events = load(path)
    # MiniMax completes an entire block together. Order by start, read final values.
    completed = {e["item"]["id"]: (n,e["item"]) for n,e in enumerate(events,1)
                 if e.get("type")=="item.completed" and agent=="mcode"}
    by_line = {}
    if agent in ("kimi", "qwen"):
        for line, kind, key, value in qk.events(events, run):
            by_line.setdefault(line, []).append((kind, key, value))
    replies = {}
    for n,e in enumerate(events,1):
        stamp = e.get("timestampMs")
        ts = e.get("occurredAt") or e.get("timestamp")
        if ts:
            stamp = round(datetime.fromisoformat(ts.replace("Z","+00:00")).timestamp()*1000)

        def msg(role, content="", **fields):
            m = dict(role=role,content=display(content),**fields)
            if stamp is not None:
                m["timestamp"] = stamp
            return dict(type="message",message=m,sourceLine=n)

        def call(key, name, value, parent=None):
            if agent=="codex" and isinstance(value,str):
                try:
                    value = json.loads(value)
                except json.JSONDecodeError:
                    value = {"input": value}
            fn = dict(name=name,arguments=compact(value))
            out = msg("assistant",toolCalls=[dict(id=key,function=fn)])
            if parent:
                out["parentToolCallId"] = parent
            return out

        def result(key,value):
            return msg("tool",value,toolCallId=key)

        kind = e.get("type")
        if agent in ("kimi", "qwen"):
            for event, key, value in by_line.get(n, []):
                if event == "call":
                    yield call(key, *value)
                elif event == "result":
                    yield result(key, value)
                elif event == "thinking":
                    yield msg("assistant", reasoningContent=value)
                else:
                    yield msg("assistant", value)
            continue
        if agent == "dsh":
            if kind=="thinking":
                yield msg("assistant",reasoningContent=e["text"])
            elif kind=="text":
                yield msg("assistant",e["text"])
            elif kind=="tool_call":
                yield call(e["callId"],e["tool"],e["input"])
            elif kind=="tool_result":
                yield result(e["callId"],e["result"])
        elif agent=="mcode":
            if kind=="item.started":
                end, item = completed[e["item"]["id"]]
                if item["type"]=="reasoning":
                    out = msg("assistant",reasoningContent=item["content"])
                elif item["type"]=="agent_message":
                    out = msg("assistant",item["content"])
                else:
                    t = item["toolCall"]
                    out = call(t["id"],t["name"],t["input"],t.get("parentToolCallId"))
                    replies[end] = t
                out["completedLine"] = end
                yield out
            elif n in replies:
                t = replies.pop(n)
                yield result(t["id"],t["output"])
        elif agent=="pi-desktop":
            v = e["payload"].get("event",{})
            if v.get("type")=="message_end":
                m=v["message"]
                if m["role"]=="assistant":
                    yield msg("assistant",m["content"] or m.get("error",""),
                              reasoningContent=m.get("thinking") or "")
                elif m["role"]=="user":
                    yield msg("user",m["content"])
            elif v.get("type")=="tool_start":
                yield call(v["toolCallId"],v["toolName"],v["args"],e.get("nestedParentToolCallId"))
            elif v.get("type")=="tool_end":
                yield result(v["toolCallId"],v["result"])
        elif agent=="codex":
            if kind!="response_item":
                continue
            v=e["payload"]
            k=v["type"]
            if k=="message":
                yield msg("system" if v["role"]=="developer" else v["role"],v["content"])
            elif k=="reasoning":
                yield msg("assistant",reasoningContent=display(v["summary"]))
            elif k in ("function_call","custom_tool_call"):
                yield call(v["call_id"],v["name"],v.get("arguments",v.get("input")))
            elif k in ("function_call_output","custom_tool_call_output"):
                yield result(v["call_id"],v["output"])
        elif agent=="claude":
            if kind not in ("assistant","user"):
                continue
            content=e["message"]["content"]
            if isinstance(content,str):
                yield msg(kind,content)
                continue
            for v in content:
                k=v["type"]
                if k=="tool_use":
                    yield call(v["id"],v["name"],v["input"])
                elif k=="tool_result":
                    yield result(v["tool_use_id"],v.get("content",""))
                elif k=="thinking":
                    yield msg("assistant",reasoningContent=v["thinking"])
                elif k=="text":
                    yield msg(kind,v["text"])
        else:
            raise ValueError("unsupported harness")
    require(not replies,"unfinished MiniMax events")


def session(base, run):
    rid=run["run_id"]
    header=dict(type="session",harness=run["agent"],id=base.name+"/"+rid,
                name=rid,source=run["trace"],sha256=run["trace_sha256"])
    lines=[compact(header)]
    for item in messages(base/run["trace"],run["agent"],run):
        stamp=item["message"].get("timestamp")
        if run["timeout"] and stamp is not None and stamp > run["started_ms"]+run["agent_ms"]:
            item["afterDeadline"]=True
        # Only the viewer copy omits inline image binaries.
        text=compact(item)
        lines.append(re.sub(r"(?:/9j/|iVBORw0KGgo)[A-Za-z0-9+/=]{256,}", "[image in original JSONL]",text))
    return ("\n".join(lines)+"\n").encode("utf8")


def inspect(data, expected_id):
    lines=data.splitlines()
    head=json.loads(lines[0])
    require(head["type"]=="session" and head["id"]==expected_id and head["harness"],expected_id)
    calls,results={},set()
    metrics=Counter()
    for line in lines[1:]:
        entry=json.loads(line)
        m=entry["message"]
        require(entry["type"]=="message" and isinstance(m["content"],str),expected_id)
        require(m["role"] in ("user","assistant","system","tool"),expected_id)
        require(isinstance(m.get("reasoningContent",""),str) and isinstance(m.get("timestamp",0),int),expected_id)
        metrics["messages"]+=1
        metrics["reasoning"]+=bool(m.get("reasoningContent"))
        for c in m.get("toolCalls",[]):
            fn=c["function"]
            json.loads(fn["arguments"])
            require(c["id"] not in calls and fn["name"] and m["role"]=="assistant",expected_id)
            calls[c["id"]]=(fn["name"],entry.get("parentToolCallId",""))
        if m["role"]=="tool":
            key=m["toolCallId"]
            require(key in calls and key not in results,expected_id)
            results.add(key)
    require(calls.keys()==results and metrics["messages"],expected_id)
    require(all(not parent or parent in calls for name,parent in calls.values()),expected_id)
    metrics["calls"]=len(calls)
    return metrics,calls
