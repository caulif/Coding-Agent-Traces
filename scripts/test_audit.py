"""Regression tests on synthetic records only. Does not change release files."""
import csv
import hashlib
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import audit


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.base = self.root/"batches/demo"
        self.file = self.base/"traces/task/run.jsonl"
        self.file.parent.mkdir(parents=True)
        self.sheet = self.base/audit.REVIEW_FILE
        self.sheet.parent.mkdir()
        self.raw = b'{"test":"' + b"Z"*270 + b'"}\n'
        self.file.write_bytes(self.raw)
        self.row = ["traces/task/run.jsonl", hashlib.sha256(self.raw).hexdigest(),
                    "2026-12-28", "no_user_data_found", "example", "long:1"]
        self.save(self.row)

    def save(self, *rows):
        with self.sheet.open("w", encoding="utf8", newline="") as out:
            csv.writer(out).writerows([audit.FIELDS, *rows])

    def run_audit(self, expected=None):
        buf = io.StringIO()
        with redirect_stdout(buf):
            if expected:
                with self.assertRaises(ValueError):
                    audit.audit(self.root)
                self.assertIn(expected, buf.getvalue())
            else:
                audit.audit(self.root)
        self.assertNotIn("Z"*20, buf.getvalue())

    def test_exact(self):
        self.run_audit()

    def test_changed_even_if_pattern_gone(self):
        for raw in (self.raw+b"\n", b"{}\n"):
            self.file.write_bytes(raw)
            self.run_audit("CHANGED")

    def test_new_file_same_hash(self):
        (self.file.parent/"other.jsonl").write_bytes(self.raw)
        self.run_audit("REVIEW")

    def test_deleted(self):
        self.file.unlink()
        self.run_audit("MISSING")

    def test_changed_rule_matches(self):
        self.row[-1] = "long:2"
        self.save(self.row)
        self.run_audit("STALE")

    def test_environment_still_checked(self):
        with patch.dict(os.environ, {"DEMO_API_KEY": "Z"*25}):
            self.run_audit("BLOCK")

    def test_invalid_record(self):
        for rows in ([self.row,self.row], [["traces/../other.jsonl",*self.row[1:]]]):
            self.save(*rows)
            with self.assertRaises(ValueError):
                audit.records(self.root)


if __name__ == "__main__":
    unittest.main()
