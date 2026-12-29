"""Build two independent offline release trees or compare them with the source."""
import argparse
import csv
from collections import Counter, defaultdict
import hashlib
import io
import json
from pathlib import Path
import re

import audit
import figures
import sts
import verify
from rebuild import ROOT, require, directory, load

COMMON = ["LICENSE", "LICENSE-DATA", "NOTICE", "SECURITY.md", "CITATION.cff",
          ".gitattributes", ".gitignore"]
TABLES = ["trials","responses","tools","summary","by_task","gaps","pairs","timing_windows"]


def card(bases):
    lines = ["---","pretty_name: Coding Agent Traces","license: other",
             "license_name: mixed-rights","license_link: https://huggingface.co/datasets/caulif-a/Coding-Agent-Traces/blob/main/docs/licensing.md",
             "tags:","- agent-traces","- code","- terminal-bench","configs:"]
    for seq, base in enumerate(bases):
        prefix = base.name.replace(".","-")
        for name in TABLES:
            table = base/"data"/(name+".csv")
            if len(table.read_bytes().splitlines()) < 2:
                continue
            lines.append("- config_name: "+prefix+"-"+name)
            if not seq and name=="trials":
                lines.append("  default: true")
            lines.extend(["  data_files:","  - split: test",
                          "    path: batches/"+base.name+"/data/"+name+".csv"])
    lines+=["---",""]
    body=(ROOT/"docs/dataset.md").read_text(encoding="utf8")
    body=body.replace("](../","](").replace("](licensing.md)","](docs/licensing.md)")
    sessions=sum(len(load(b/"evidence/runs.jsonl")) for b in bases)
    browse=f"[Browse all {sessions} sessions](standardized/README.md) · [Download the index](standardized/index.csv)"
    rid="sanitize-git-repo/mcode-programmatic-"
    example=" · ".join(
        f"[Run {n} STS](standardized/{figures.PRIMARY}/{rid}{n}.jsonl) · "
        f"[Run {n} native](batches/{figures.PRIMARY}/traces/{rid}{n}.jsonl)" for n in (1,3))
    body=body.replace("{{BROWSE}}",browse).replace("{{EXAMPLE}}",example)
    hub="https://huggingface.co/datasets/caulif-a/Coding-Agent-Traces"
    body=body.replace("](","]("+hub+"/blob/main/").replace(hub+"/blob/main/https://","https://")
    body=body.replace("/blob/main/standardized/index.csv)", "/resolve/main/standardized/index.csv?download=true)")
    return ("\n".join(lines)+"\n"+body).encode()


def views(bases):
    index=io.StringIO()
    writer=csv.writer(index,lineterminator="\n")
    writer.writerow("batch run_id agent mode task repeat passed total_tokens messages reasoning_blocks calls after_deadline_calls source_sha256 native sts".split())
    links=["# Browse the traces · 逐次浏览","","[Dataset card](../README.md) · [CSV index](index.csv)","","STS shows the conversation. Native files preserve all events, including those after the timeout."]
    total=Counter()
    for base in bases:
        with (base/"data/tools.csv").open(encoding="utf8",newline="") as f:
            expected=defaultdict(dict)
            for x in csv.DictReader(f):
                expected[x["run_id"]][x["call_id"]]=(x["name"],x["parent_id"])
        links.extend(["","## "+base.name,"","|Run|Passed|Tokens|Trace|","|---|---|---:|---|"])
        for run in sorted(load(base/"evidence/runs.jsonl"),key=lambda x:x["run_id"]):
            rid=run["run_id"]
            path=Path(base.name)/(rid+".jsonl")
            require(re.fullmatch(r"[a-zA-Z0-9_-]+/[a-zA-Z0-9_.-]+",rid), "unsafe run_id")
            data=sts.session(base,run)
            stats,calls=sts.inspect(data,base.name+"/"+rid)
            late={c["id"] for m in map(json.loads,data.splitlines()) if m.get("afterDeadline")
                  for c in m["message"].get("toolCalls",[])}
            require({k:v for k,v in calls.items() if k not in late}==expected[rid],rid)
            require(not audit.screen(data),rid)
            total.update(stats)
            total["after_deadline_calls"]+=len(late)
            total["sessions"]+=1
            raw="../batches/"+base.name+"/"+run["trace"]
            writer.writerow([base.name,rid,run["agent"],run["mode"],run["task"],run["repeat"],
                             run["expected_pass"],run["expected_total"],stats["messages"],
                             stats["reasoning"],stats["calls"],len(late),run["trace_sha256"],raw,path.as_posix()])
            links.append("|{}|{}|{:,}|[STS]({}) · [Native]({})|".format(
                rid,"Yes" if run["expected_pass"] else "No",run["expected_total"],path.as_posix(),raw))
            yield Path("standardized")/path,data
    yield Path("standardized/index.csv"),index.getvalue().encode()
    yield Path("standardized/README.md"),("\n".join(links)+"\n").encode()
    print("STS",dict(total))


def artifacts(bases):
    for path in sorted(ROOT.rglob("*")):
        rel=path.relative_to(ROOT)
        if rel.parts[0]==".git" or "__pycache__" in rel.parts or not path.is_file():
            continue
        if rel.as_posix() in ("docs/github.md","docs/github.zh-CN.md","docs/dataset.md"):
            continue
        if rel.parts[0]=="scripts" or rel.as_posix() in COMMON or rel.parent==Path("docs/figures") or rel.as_posix()=="docs/access.md":
            yield Path("github")/rel,path.read_bytes()
        if rel.as_posix()=="docs/distribution.md":
            body=re.sub(r"## 首页与图表.*?## 生成","## 生成",path.read_text(encoding="utf8"),flags=re.S)
            yield Path("huggingface")/rel,body.encode()
            continue
        if rel.as_posix()!="README.md":
            yield Path("huggingface")/rel,path.read_bytes()
    for name in ("THIRD_PARTY_NOTICES.md","CONTRIBUTING.md"):
        body=(ROOT/name).read_text(encoding="utf8")
        body=re.sub(r"\[([^]]+)\]\((?!https://)[^)]+\)",r"\1（见配套数据集）",body)
        yield Path("github")/name,body.encode()
    for name in ("distribution.md","licensing.md","data-format.md","batches.md","release-checklist.md"):
        body=(ROOT/"docs"/name).read_text(encoding="utf8")
        body=re.sub(r"\[([^]]+)\]\(\.\./batches/[^)]+\)",r"\1（见配套数据集）",body)
        body=re.sub(r"## 首页与图表.*?## 生成","## 生成",body,flags=re.S)
        yield Path("github/docs")/name,body.encode()
    for template,dest in [("github.md","README.md"),("github.zh-CN.md","README.zh-CN.md")]:
        page=(ROOT/"docs"/template).read_text(encoding="utf8")
        page=page.replace("](github.md)","](README.md)").replace("](github.zh-CN.md)","](README.zh-CN.md)")
        page=page.replace("](figures/","](docs/figures/").replace("](../","](")
        page=page.replace("](access.md)","](docs/access.md)").replace("](licensing.md)","](docs/licensing.md)")
        yield Path("github")/dest,page.encode()
    yield Path("huggingface/README.md"),card(bases)
    for path,data in views(bases):
        yield Path("huggingface")/path,data


def release(output,check):
    output=output.resolve()
    require(not output.is_relative_to(ROOT) and not ROOT.is_relative_to(output),"use a separate directory")
    if check:
        require(output.is_dir(),"missing release")
    else:
        require(not output.exists(),"choose a new output directory")
    bases=[directory(p.name) for p in sorted((ROOT/"batches").iterdir()) if p.is_dir()]
    require(bases,"no batches")
    for base in bases:
        verify.verify(base)
    figures.build(check=True)
    audit.audit()
    seen=set()
    sums=defaultdict(list)

    def emit(path,data):
        require(path not in seen and not path.is_absolute() and ".." not in path.parts,"invalid output")
        seen.add(path)
        f=output/path
        require(f.resolve()==f,"redirected output")
        if check:
            require(f.read_bytes()==data,path)
        else:
            f.parent.mkdir(parents=True,exist_ok=True)
            with f.open("xb") as stream:
                stream.write(data)

    for path,data in artifacts(bases):
        emit(path,data)
        sums[path.parts[0]].append(hashlib.sha256(data).hexdigest()+"  "+Path(*path.parts[1:]).as_posix())
    for site,entries in sums.items():
        emit(Path(site)/"RELEASE-SHA256SUMS",("\n".join(sorted(entries))+"\n").encode())
    actual=set()
    for f in output.rglob("*"):
        require(not f.is_symlink(),"unexpected symlink")
        if f.is_file():
            actual.add(f.relative_to(output))
    require(actual==seen,"unexpected release files")
    for rel in seen:
        if rel.suffix==".md":
            for link in re.findall(r"\]\(([^)]+)\)",(output/rel).read_text(encoding="utf8")):
                if link.startswith("https://"):
                    continue
                dest=(output/rel.parent/link.split("#")[0]).resolve()
                require(dest.is_relative_to(output/rel.parts[0]) and dest.exists(),(rel,link))
    print("Compared" if check else "Built",len(seen),"files")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    release(args.output,args.check)
