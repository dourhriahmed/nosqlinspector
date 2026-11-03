"""Smoke test of the paper's benchmark (no database needed).

It regenerates a small version of the benchmark (seed 42, 2 % of the documents) and checks that the
inspection modules give the values reported in Section 4 of the paper for the same collections:
    products  : 24 field paths, security score 93 (1 MEDIUM, 1 INFO)       (Tables 4 and 5)
    customers : 17 field paths, security score 35 (1 CRITICAL, 4 HIGH, 1 MEDIUM)

Run from the repository root:   python -m unittest discover -s tests -v
"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "benchmark"))

from drift_detector import compare_snapshots  # noqa: E402
from load_mongodb import read_documents  # noqa: E402
from schema_inferrer import infer_schema  # noqa: E402
from security_auditor import run_audit  # noqa: E402


class BenchmarkReproduction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.data = os.path.join(cls.tmp.name, "dataset")
        subprocess.run(
            [sys.executable, os.path.join(ROOT, "benchmark", "generate_dataset.py"),
             "--seed", "42", "--scale", "0.02", "--out", cls.data],
            check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def load(self, name):
        docs = list(read_documents(os.path.join(self.data, name + ".json")))
        return docs, infer_schema(docs)

    def test_products(self):
        docs, schema = self.load("products")
        audit = run_audit(docs, schema)
        self.assertEqual(len(schema), 24)
        self.assertEqual(audit["score"], 93)
        self.assertEqual(audit["summary"], {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 1, "INFO": 1})

    def test_customers(self):
        docs, schema = self.load("customers")
        audit = run_audit(docs, schema)
        self.assertEqual(len(schema), 17)
        self.assertEqual(audit["score"], 35)
        self.assertEqual(audit["summary"], {"CRITICAL": 1, "HIGH": 4, "MEDIUM": 1, "INFO": 0})

    @staticmethod
    def snapshot(schema):
        return {"schema": [{"field_path": k,
                            "types": [{"type": t, "frequency": c} for t, c in v["types"].items()],
                            "presence_percentage": v["presence"],
                            "occurrences": v["count"]} for k, v in schema.items()]}

    def test_drift(self):
        _, schema = self.load("products")
        base = self.snapshot(schema)
        self.assertEqual(compare_snapshots(base, base)["stability_score"], 100)

        changed = dict(schema)
        del changed["supplier"]  # present in ~90 % of the documents: removing it is a HIGH drift
        result = compare_snapshots(base, self.snapshot(changed))
        self.assertLess(result["stability_score"], 100)


if __name__ == "__main__":
    unittest.main()
