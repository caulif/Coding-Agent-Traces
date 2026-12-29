"""Build the README figures and their small, independently readable CSV sources."""
import argparse
import csv
import io
from pathlib import Path
from html import escape

ROOT = Path(__file__).resolve().parents[1]
PRIMARY = "terminal-bench-2.1-deepseek-v4.1-flash"
PI = "terminal-bench-2.1-pi-desktop-4227ff8"
LABELS = {"claude":"Claude Code", "dsh":"DSH", "mcode":"MiniMax Code",
          "codex":"Codex", "pi-desktop":"PI-Desktop"}
INK, MUTED, RULE = "#162e43", "#486075", "#d7e2e7"
BLUE, GREEN, COPPER = "#4065aa", "#00766d", "#b64923"


def read(base, table):
    with (ROOT/"batches"/base/"data"/(table+".csv")).open(encoding="utf8",newline="") as f:
        return list(csv.DictReader(f))


def sources():
    all_rows = []
    for batch in (PRIMARY, PI):
        for row in read(batch,"summary"):
            all_rows.append(dict(batch=batch,**row))
    tools = {(r["run_id"],r["visible_round"]): r for r in read(PRIMARY,"tools")
             if not r["parent_id"] and r["run_id"].startswith("sanitize-git-repo/mcode-programmatic-")}
    case = []
    for r in read(PRIMARY,"responses"):
        rid, n = r["run_id"], r["response"]
        if rid.startswith("sanitize-git-repo/mcode-programmatic-"):
            t = tools.get((rid,n),{})
            case.append(dict(run_id=rid,response=n,input_tokens=r["input_tokens"],
                             cache_read=r["cache_read"],output_tokens=r["output_tokens"],
                             total_tokens=r["total_tokens"],reply_bytes=t.get("reply_bytes",""),
                             reply_line=t.get("reply_line","")))
    return all_rows, case, [dict(batch=batch,**row) for batch in (PRIMARY,PI) for row in read(batch,"by_task")]


def csv_text(rows):
    out=io.StringIO()
    writer=csv.DictWriter(out,fieldnames=list(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


class Chart:
    def __init__(self,h,title,description):
        self.lines=[f'<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="{h}" viewBox="0 0 1040 {h}" role="img" aria-labelledby="title desc">',
                    f'<title id="title">{escape(title)}</title><desc id="desc">{escape(description)}</desc>',
                    '<style>text{font-family:Arial,"Microsoft YaHei","Noto Sans CJK SC",sans-serif;font-variant-numeric:tabular-nums}</style>',
                    f'<rect width="1040" height="{h}" rx="16" fill="#fff"/>']
        self.text(34,48,title,28,INK,700)
        self.text(35,80,description,18,MUTED)

    def text(self,x,y,value,size=18,color=INK,weight=400,anchor="start"):
        self.lines.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="{color}">{escape(str(value))}</text>')

    def line(self,x,y,u,v,color=RULE,width=1,dash="none"):
        self.lines.append(f'<line x1="{x}" y1="{y}" x2="{u}" y2="{v}" stroke="{color}" stroke-width="{width}" stroke-dasharray="{dash}"/>')

    def rect(self,x,y,w,h,color,r=4):
        self.lines.append(f'<rect x="{x}" y="{y}" width="{w:.2f}" height="{h}" rx="{r}" fill="{color}"/>')

    def render(self):
        return "\n".join(self.lines+["</svg>",""])


def comparison(rows,zh):
    c=Chart(632, "不同工具调用模式下的用量与通过次数" if zh else "Token use and task outcomes by harness",
            "每行 30 次运行，含失败与超时。总量包括缓存读取。" if zh else "30 runs per row, including failures and timeouts. Token totals include cache reads.")
    headings=["客户端","模式","总 Token（百万）","相对 Direct","响应数","通过"] if zh else [
        "Harness","Mode","Total tokens (millions)","vs. Direct","Responses","Passed"]
    for x,label in zip([34,212,368,787,904,1004],headings):
        c.text(x,125,label,17,MUTED,700,"end" if x>700 else "start")
    c.line(32,140,1008,140)
    key={(r["agent"],r["mode"]):r for r in rows}
    order=["dsh","mcode","codex","claude","pi-desktop"]
    y=173
    for agent in order:
        if agent=="pi-desktop":
            c.rect(24,y-28,992,35,"#edf3f5")
            c.text(34,y-4,"独立加测 · 本批次没有 Direct 对照" if zh else
                   "Separate batch · no Direct comparison for PI-Desktop",17,MUTED,600)
            y+=39
        first=True
        for mode in ["direct","programmatic"]:
            if (agent,mode) not in key:
                continue
            r=key[agent,mode]
            value=int(r["total_tokens"])
            direct=mode=="direct"
            color=BLUE if direct else GREEN
            if first:
                c.text(34,y,LABELS[agent],20,INK,700)
                first=False
            label="Direct" if direct else {"codex":"Code Mode","pi-desktop":"Native PTC"}.get(agent,"PTC")
            c.text(212,y,label,19,color,600)
            c.rect(368,y-15,255,16,"#eaf0f4")
            c.rect(368,y-15,255*value/50e6,16,color)
            c.text(696,y,f"{value/1e6:.2f}",19,INK,600,"end")
            base=key.get((agent,"direct"))
            delta=f'{value/int(base["total_tokens"])-1:+.1%}' if base and not direct else "—"
            c.text(787,y,delta,18,INK if delta!="—" else MUTED,500,"end")
            c.text(904,y,r["visible_rounds"],19,INK,400,"end")
            c.text(1004,y,r["passed"]+"/"+r["runs"],19,INK,600,"end")
            y+=48
        if agent!="pi-desktop":
            c.line(34,y-28,1006,y-28)
    c.text(34,606,"DeepSeek V4.1 Flash   /   Terminal-Bench 2.1   /   "+("10 题 × 3 次" if zh else "10 tasks × 3 repeats"),17,MUTED)
    return c.render()


def trajectory(rows,zh):
    c=Chart(583,"同样 11 轮，输入量从第 2 轮开始分开" if zh else "Eleven responses each. Input sizes diverge on the second call.",
            "MiniMax Code · 仓库脱敏 · PTC · 两次均通过，每次 10 个外层调用" if zh else
            "MiniMax Code · sanitize-git-repo · PTC · Both runs passed with 10 outer tool calls each.")
    points=lambda n: [int(r["input_tokens"]) for r in rows if r["run_id"].endswith("-"+str(n))]
    x=lambda i:103+76*i
    y=lambda t:460-round(t/130000*322)
    c.text(35,119,"每轮输入 Token（含缓存）" if zh else "Input tokens per response, including cache reads",17,MUTED,600)
    c.rect(x(1)-24,138,48,322,"#f9eee4")
    for t in range(0,120001,30000):
        c.text(81,y(t)+6,f"{t:,}",16,MUTED,400,"end")
        c.line(94,y(t),880,y(t))
    for i in range(11):
        c.text(x(i),490,i+1,17,INK,600 if i==1 else 400,"middle")
    c.text(483,520,"响应轮次" if zh else "Response number",16,MUTED,400,"middle")
    for n,color in [(1,COPPER),(3,BLUE)]:
        a=points(n)
        if len(a)!=11:
            raise ValueError("check MiniMax example")
        for i,v in enumerate(a[1:],1):
            c.line(x(i-1),y(a[i-1]),x(i),y(v),color,4,"none" if n==1 else "10 5")
        for i,t in enumerate(a):
            c.lines.append(f'<circle cx="{x(i)}" cy="{y(t)}" r="5" stroke="{color}" stroke-width="3" fill="white"/>')
        c.text(893,y(a[-1])-5,"第 "+str(n)+" 次" if zh else "Run "+str(n),19,color,700)
        c.text(893,y(a[-1])+19,f"{a[-1]:,}",19,color,600)
        c.text(x(1)-12,y(a[1])+(-33 if n==1 else 27),f"{a[1]:,}",18,color,700,"middle")
    c.text(103,553,"首轮外层回执大小" if zh else "First outer reply",18,INK,600)
    for n,pos,col in [(1,352,COPPER),(3,652,BLUE)]:
        v=next(int(r["reply_bytes"]) for r in rows if r["run_id"].endswith("-"+str(n)) and r["response"]=="1")
        c.text(pos,553,f"第 {n} 次   {v:,} 字节" if zh else f"Run {n}   {v:,} bytes",18,col,600)
    return c.render()


def build(check=True):
    target=ROOT/"docs/figures"
    if not check:
        target.mkdir(exist_ok=True)
    if (ROOT/"batches").exists():
        rows,case,by_task=sources()
    else:
        with (target/"results.csv").open(encoding="utf8") as f:
            rows=list(csv.DictReader(f))
        with (target/"minimax.csv").open(encoding="utf8") as f:
            case=list(csv.DictReader(f))
        with (target/"by-task.csv").open(encoding="utf8") as f:
            by_task=list(csv.DictReader(f))
    for group in rows:
        subset=[r for r in by_task if (r["batch"],r["agent"],r["mode"])==
                (group["batch"],group["agent"],group["mode"])]
        for key in ("total_tokens","passed","runs","visible_rounds"):
            if sum(int(r[key]) for r in subset)!=int(group[key]):
                raise ValueError("inconsistent task totals: "+key)
    for n,total in enumerate((955890,1167344,473533),1):
        selected=[r for r in case if r["run_id"].endswith("-"+str(n))]
        if sum(int(r["total_tokens"]) for r in selected)!=total:
            raise ValueError("review MiniMax case text")
    outputs={"results.csv":csv_text(rows),"minimax.csv":csv_text(case),"by-task.csv":csv_text(by_task)}
    for lang in ("en","zh-CN"):
        outputs[f"results.{lang}.svg"]=comparison(rows,lang=="zh-CN")
        outputs[f"minimax.{lang}.svg"]=trajectory(case,lang=="zh-CN")
    for name,content in outputs.items():
        path=target/name
        if check:
            if path.read_bytes()!=content.encode():
                raise ValueError("stale figure or source: "+name)
        else:
            path.write_bytes(content.encode())
    print("Checked" if check else "Generated",len(outputs),"figure files")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    build(parser.parse_args().check)
