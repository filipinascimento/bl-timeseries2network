import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

MAIN = Path(__file__).resolve().parents[1] / "main.py"


class ConversionTest(unittest.TestCase):
    def convert(self, tsv, metadata, method):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "sample.tsv").write_text(tsv)
            (root / "sample.json").write_text(json.dumps(metadata))
            config = {"tsv": "sample.tsv", "json": "sample.json"}
            if method is not None:
                config["method"] = method
            (root / "config.json").write_text(json.dumps(config))
            result = subprocess.run(
                [sys.executable, str(MAIN)], cwd=root, capture_output=True, text=True,
                env=dict(os.environ, OPENBLAS_NUM_THREADS="1"),
            )
            if result.returncode:
                return result.stderr
            with gzip.open(root / "output/network.json.gz", "rt") as data:
                return json.load(data)["graph"]

    def test_supported_measures_and_default(self):
        for method in (None, "covariance", "partial correlation", "precision"):
            with self.subTest(method=method):
                graph = self.convert("A\tB\n1\t2\n2\t4\n4\t8\n8\t16\n", [{}, {}], method)
                self.assertEqual(graph["type"], method or "correlation")
                self.assertEqual(len(graph["nodes"]), 2)
                self.assertTrue(all(edge["source"] != edge["target"] for edge in graph["edges"]))
                self.assertTrue(graph["edges"])

    def test_tangent_needs_group_reference(self):
        self.assertIn("needs a group", self.convert("A\n1\n2\n", [{}], "tangent"))

    def test_metadata_count(self):
        self.assertIn("one JSON object per TSV column", self.convert("A\n1\n2\n", [], None))

    def test_edgeless_graph_and_header_label(self):
        graph = self.convert("A\n1\n2\n3\n", [{"label": "Atlas name"}], "covariance")
        self.assertFalse(graph.get("edges"))
        self.assertEqual(graph["nodes"]["0"]["label"], "A")
        self.assertEqual(graph["nodes"]["0"]["metadata"]["metadata_label"], "Atlas name")
