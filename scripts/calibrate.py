"""Check MiniMax token counts. The optional tokenizer is only needed to recount text."""
import argparse
import hashlib
import json
from pathlib import Path

TOKENIZER_SHA = "4607b3d1929c5ca263a81d7153c6d6ecdbc71c9e933c0fb2df2abf181bf6df61"
TARGET = "log-summary-date-ranges/mcode-programmatic-3"


def require(test, label):
    if not test:
        raise ValueError(label)


def recount(base, runs, filename):
    from tokenizers import Tokenizer

    require(hashlib.sha256(filename.read_bytes()).hexdigest() == TOKENIZER_SHA, "tokenizer mismatch")
    tokenizer = Tokenizer.from_file(str(filename))

    def count(text):
        return len(tokenizer.encode(text, add_special_tokens=False).ids)

    counts = {}
    for r in runs:
        if r["agent"] != "mcode" or r["mode"] != "programmatic":
            continue
        groups = []
        active = False
        with (base / r["trace"]).open(encoding="utf-8") as f:
            for line in f:
                event = json.loads(line)
                if event["type"] == "item.started" and not active:
                    groups.append([])
                    active = True
                if event["type"] == "item.completed":
                    active = False
                    item = event["item"]
                    if "parentToolCallId" not in item.get("toolCall", {}):
                        groups[-1].append(item)
        require(len(groups) == len(r["gateway"]), r["run_id"])
        data = {}
        for n, group in enumerate(groups, 1):
            if len(group) != 2 or group[0]["type"] != "reasoning":
                continue
            call = group[1].get("toolCall", {})
            if call.get("name") != "run_code" or set(call["input"]) != {"code", "description"}:
                continue
            content = call["output"]["content"]
            if len(content) != 1 or content[0]["type"] != "text":
                continue
            generated = count(group[0]["content"]) + sum(count(s) for s in call["input"].values())
            data[str(n)] = [generated, count(content[0]["text"])]
        counts[r["run_id"]] = data
    return counts


def predict(before, after, features, input_sum, output_sum, floors):
    # Use only the adjacent inputs, text lengths, and sums across the two hidden responses.
    output_min, growth_min = floors
    (a, b), (c, d), (e, f) = features
    first = before + a + b + growth_min
    second = first + c + d + growth_min
    if (first + second != input_sum or second + e + f + growth_min != after
            or c + e + 2 * output_min != output_sum):
        return None
    return ((first, c + output_min), (second, e + output_min))


def recover(base, runs, counts=None, check=False):
    if counts is None:
        counts = json.loads((base/"evidence/minimax-counts.json").read_text(encoding="utf-8"))
    gateways = {r["run_id"]: r["gateway"] for r in runs if r["agent"] == "mcode"}
    observed = {}
    for rid, data in counts.items():
        g = gateways[rid]
        for n, (a, b) in data.items():
            i = int(n)-1
            if i+1 < len(g) and g[i] and g[i+1]:
                observed[rid, i] = (g[i]["output_tokens"] - a,
                                    g[i+1]["input_tokens"] - g[i]["input_tokens"] - a - b)

    def floors(rid):
        other = [v for (k, _), v in observed.items() if k.split("/")[0] != rid.split("/")[0]]
        return tuple(map(min, zip(*other)))

    def features(rid, i):
        return [counts[rid][str(j)] for j in (i, i+1, i+2)]

    if check:
        tested = solved = 0
        for rid, i in observed:
            if (rid, i-1) not in observed or (rid, i+1) not in observed:
                continue
            tested += 1
            p, t, v, y = gateways[rid][i-1:i+3]
            answer = predict(p["input_tokens"], y["input_tokens"], features(rid, i),
                             t["input_tokens"]+v["input_tokens"],
                             t["output_tokens"]+v["output_tokens"], floors(rid))
            if answer is not None:
                solved += 1
                require(answer == tuple((w["input_tokens"], w["output_tokens"]) for w in (t, v)), rid)
        pairs = [(a,b) for g in gateways.values() for a,b in zip(g,g[1:]) if a and b]
        require(all(b["cache_read"] <= a["total_tokens"]//128*128 for a,b in pairs), "cache bound")
        require((len(observed), tested, solved, len(pairs)) == (238,118,7,687), "calibration coverage")
        print("Calibration:", len(observed), "transitions,", solved, "exact splits of", tested,
              "masked pairs, cache bound checked on", len(pairs), "pairs")

    r = next(r for r in runs if r["run_id"] == TARGET)
    g = r["gateway"]
    require([i for i,v in enumerate(g) if not v] == [2,3], TARGET)
    total, cache, output = [r[ref] - sum(v[k] for v in g if v) for ref,k in
                            (("expected_total","total_tokens"), ("expected_cache","cache_read"),
                             ("expected_output","output_tokens"))]
    pred = predict(g[1]["input_tokens"], g[4]["input_tokens"], features(TARGET, 2),
                   total-output, output, floors(TARGET))
    require(pred is not None, "no unique split under calibrated limits")
    caps = (g[1]["total_tokens"]//128*128, sum(pred[0])//128*128)
    require(sum(caps) == cache, "cache split undetermined")
    return [(inp+out, cap, out) for (inp,out),cap in zip(pred,caps)]


if __name__ == "__main__":
    import sys
    sys.dont_write_bytecode = True
    from rebuild import directory, settings
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    parser.add_argument("--tokenizer", type=Path, help="path to the local deepseek_tokenizer.json")
    args = parser.parse_args()
    base = directory(args.batch)
    require(settings(base).get("calibration") == "minimax-log-v1", "unsupported calibration")
    with (base/"evidence/runs.jsonl").open(encoding="utf-8") as f:
        runs = [json.loads(line) for line in f]
    if args.tokenizer:
        require(recount(base, runs, args.tokenizer) == json.loads((base/"evidence/minimax-counts.json").read_text(encoding="utf-8")),
                "text counts differ")
        print("Tokenizer counts verified")
    print("Total, cache, output:", recover(base, runs, check=True))
