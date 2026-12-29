"""Read-only checks. Never rewrite benchmark fixtures or echo matched strings."""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SENSITIVE = re.compile(r"(?i)token|secret|api.?key|password|auth.?key|userprofile|computername")
SIGNATURES = {
    "home path": rb"(?i)/mnt/[a-z]/users/|[a-z]:[\\/]+users[\\/]+",
    "bearer credential": rb"(?i)\bbearer [\w.+/=-]{16,}",
    "private key body": rb"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----[\\nr\s]{1,12}[A-Za-z0-9+/]{32,}",
    "key prefix": rb"\b(?:sk-|github_pat_|glpat-|xox[baprs]-)[A-Za-z0-9_-]{20,}",
}


def screen(data):
    # These tests complement a local review. Generic secret scanners may flag
    # synthetic credentials in sanitize-git-repo or examples from tool help.
    for label, pattern in SIGNATURES.items():
        if re.search(pattern, data):
            return label
    for name, value in os.environ.items():
        if SENSITIVE.search(name) and len(value) >= 12 and value.encode("utf-8") in data:
            return "local environment match"
    return None

