"""Read-only release checks. Never print credentials or matching snippets."""
import csv
import hashlib
import re
from collections import Counter
from pathlib import Path
from datetime import date

from privacy import screen

ROOT = Path(__file__).resolve().parents[1]
EXTRA = re.compile(
    rb"(?P<github>gh[pousr]_[a-z0-9]{32,})|(?P<aws>(?:AKIA|ASIA)[A-Z0-9]{16})|"
    rb"(?P<jwt>eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,})|(?P<home>/home/[\w.-]+/)|"
    rb"(?P<url>https?://[^\s/]{1,80}:[^\s/]{1,80}@)|"
    rb"(?P<signed>[?&](?:token|api_key|sig)=[\w%-]{12,})|"
    rb"(?P<image>data[:]image/)|(?P<long>[a-zA-Z0-9+/]{256,})", re.I)
REVIEW_FILE = "evidence/privacy-reviews.csv"
FIELDS = ["trace", "sha256", "reviewed_on", "decision", "reason", "findings"]


def findings(raw):
    hits = Counter(m.lastgroup for m in EXTRA.finditer(raw))
    return " ".join(f"{k}:{hits[k]}" for k in sorted(hits))


def records(root):
    result = {}
    for path in (root/"batches").glob("*/"+REVIEW_FILE):
        if path.resolve() != path or not path.is_file():
            raise ValueError("invalid review file")
        base = path.parents[1]
        with path.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != FIELDS:
                raise ValueError("invalid review columns")
            for number, row in enumerate(reader, 2):
                trace = row["trace"]
                rel = base.relative_to(root)/trace
                if (None in row or not all(row.values()) or rel in result or
                        not re.fullmatch(r"traces/(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_.-]+\.jsonl", trace) or
                        not re.fullmatch("[0-9a-f]{64}", row["sha256"]) or
                        not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["reviewed_on"]) or
                        row["decision"] != "no_user_data_found"):
                    raise ValueError(("invalid review", base.name, number))
                date.fromisoformat(row["reviewed_on"])
                result[rel] = row
    return result


def check_native(raw, record):
    # Always run high-risk and local credential checks, even with a matching hash.
    if screen(raw):
        return "BLOCK"
    if record and hashlib.sha256(raw).hexdigest() != record["sha256"]:
        return "CHANGED"
    hits = findings(raw)
    if record:
        return "REVIEWED" if hits and hits == record["findings"] else "STALE"
    return "REVIEW" if hits else "CLEAR"


TOP = set("README.md README.zh-CN.md NOTICE LICENSE LICENSE-DATA CITATION.cff THIRD_PARTY_NOTICES.md "
          "CONTRIBUTING.md SECURITY.md .gitignore .gitattributes RELEASE-SHA256SUMS".split())


def audit(root=ROOT):
    count = 0
    pending = records(root)
    totals = Counter()
    failures = []
    derived = {}
    if (root/"standardized").exists():
        from release import views
        bases = sorted(p for p in (root/"batches").iterdir() if p.is_dir())
        for path, data in views(bases):
            derived[path] = hashlib.sha256(data).digest()
    for f in root.rglob("*"):
        rel = f.relative_to(root)
        if rel.parts[0] == ".git":
            continue
        if f.is_symlink() or f.resolve() != f:
            raise ValueError(rel)
        if not f.is_file() or "__pycache__" in rel.parts:
            continue
        if rel in derived:
            if hashlib.sha256(f.read_bytes()).digest() != derived.pop(rel):
                failures.append(("STALE", rel))
            count += 1
            continue
        if not (str(rel) in TOP or rel.parts[0] == "batches" or
                (f.parent == root/"docs" and f.suffix == ".md") or
                (f.parent == root/"docs/figures" and f.suffix in (".svg",".csv")) or
                (f.parent == root/"scripts" and f.suffix == ".py")):
            raise ValueError(rel)
        raw = f.read_bytes()
        text = raw.decode("utf8")
        native = (len(rel.parts) >= 4 and rel.parts[0] == "batches"
                  and rel.parts[2] == "traces" and f.suffix == ".jsonl")
        if native:
            status = check_native(raw, pending.pop(rel, None))
            totals[status] += 1
            if status not in ("CLEAR", "REVIEWED"):
                failures.append((status, rel))
        elif screen(raw) or EXTRA.search(raw):
            failures.append(("BLOCK", rel))
        if f.suffix == ".md":
            for link in re.findall(r"\]\(([^)]+)\)", text):
                if link.startswith("https://"):
                    continue
                dest = (f.parent/link.split("#")[0]).resolve()
                if not dest.is_relative_to(root) or not dest.exists():
                    raise ValueError(("link", rel))
        if f.suffix == ".csv":
            for row in csv.reader(text.splitlines()):
                for cell in row:
                    if cell.lstrip().startswith(("=", "+", "-", "@")) and not re.fullmatch(r"-?\d+", cell):
                        raise ValueError(("formula", rel))
        count += 1
    failures.extend(("MISSING", rel) for rel in pending)
    failures.extend(("MISSING", rel) for rel in derived)
    for status, rel in failures:
        print(status, rel.as_posix())
    print("Files", count, "Native", sum(totals.values()), "Clear", totals["CLEAR"],
          "Reviewed", totals["REVIEWED"], "Unresolved", len(failures))
    if failures:
        raise ValueError("Unresolved privacy checks. Review locally before release.")


if __name__ == "__main__":
    audit()
