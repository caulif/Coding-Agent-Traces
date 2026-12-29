"""Exercise adding a batch in a throwaway directory. No changes to research data."""
import csv
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def test_extension():
    with TemporaryDirectory() as temp:
        root = Path(temp)
        scripts = root/"scripts"
        shutil.copytree(Path(__file__).resolve().parent, scripts)
        base = root/"batches"/"sample"
        (base/"evidence").mkdir(parents=True)
        (base/"traces").mkdir()
        cfg = dict(schema_version=1, id="sample", benchmark="demo", model="example",
                   timeout_ms=3000, baseline="plain",
                   expected=dict(runs=3, responses=3, tokens=36, pairs=1, tools=0, timed=0))
        (base/"batch.json").write_text(json.dumps(cfg), encoding="utf-8")
        runs = []
        for mode, repeat in [("plain",1), ("plain",2), ("alternate",1)]:
            rid = f"task/{mode}-{repeat}"
            raw = b'{"type":"response","total_tokens":12,"output_tokens":2,"cache_read":3}\n'
            path = "traces/"+mode+str(repeat)+".jsonl"
            (base/path).write_bytes(raw)
            runs.append(dict(run_id=rid, agent="new-client", format="standard", version="1",
                             mode=mode, repeat=repeat, task="task", task_hash="example",
                             trace=path, trace_sha256=hashlib.sha256(raw).hexdigest(), event_count=1,
                             started_ms=1000, agent_ms=20, timeout=False, selected_update=False,
                             reward=1, expected_pass=1, expected_total=12, expected_cache=3,
                             expected_output=2, gateway=[]))
        source = base/"evidence/runs.jsonl"
        source.write_text("".join(json.dumps(r)+"\n" for r in runs), encoding="utf-8")

        def run(script, *args, fail=False):
            p = subprocess.run([sys.executable, "-B", str(scripts/script), "--batch", "sample", *args],
                               capture_output=True, text=True)
            if (p.returncode != 0) != fail:
                raise RuntimeError(p.stdout+p.stderr)

        run("rebuild.py")
        run("verify.py", "--seal")
        run("verify.py")
        with (base/"data/pairs.csv").open(encoding="utf-8") as f:
            pair, = csv.DictReader(f)
            if pair["comparison_run"] != "task/alternate-1":
                raise ValueError(pair)
        second = base.with_name("sample-v2.1")
        shutil.copytree(base, second)
        cfg["id"] = second.name
        (second/"batch.json").write_text(json.dumps(cfg), encoding="utf-8")
        subprocess.run([sys.executable, "-B", str(scripts/"verify.py"), "--batch",
                        second.name, "--seal"], check=True, capture_output=True)
        checked = subprocess.run([sys.executable, "-B", str(scripts/"verify.py"), "--all"],
                                 check=True, capture_output=True, text=True)
        if checked.stdout.count("Verified ") != 2:
            raise RuntimeError("batch discovery")
        source.write_text(source.read_text(encoding="utf-8").replace('"expected_total": 12',
                          '"expected_total": 11'), encoding="utf-8")
        run("verify.py", fail=True)
        if (root/"data").exists():
            raise RuntimeError("Unexpected write outside sample")


if __name__ == "__main__":
    test_extension()
    print("Extension test passed")
