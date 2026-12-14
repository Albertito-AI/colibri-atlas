"""CLI process tests: offline demo, explicit sources and failed checks."""
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from examples.atlas_evidence.__main__ import main
from examples.atlas_evidence.core import MAX_RECORD_BYTES, validate_capture

ROOT = Path(__file__).resolve().parents[3]


class CLITests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "examples.atlas_evidence", *map(str, args)], cwd=ROOT, capture_output=True, text=True)

    def test_capture_preflight_and_final_size_check(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            sources = base / "sources.json"
            output = base / "capture.json"
            args = ["capture", "--model", "local", "--sources", str(sources),
                    "--engine-revision", "a1", "--out", str(output), "--model-revision"]
            small = [{"id": "policy", "text": "Example"}]
            large = [{"id": name, "text": "é" * 131072} for name in ("one", "two")]
            for data, revision, response, calls, reason in (
                (large, "v1", {}, 0, "1 MiB"),
                (small, " ", {}, 0, "model_revision"),
                (small, "v1", {"text": "a" * (MAX_RECORD_BYTES - 100)}, 1, "1 MiB"),
            ):
                with self.subTest(reason=reason, calls=calls):
                    sources.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                    with patch("examples.atlas_evidence.client.generate", return_value=response) as send, \
                            patch("sys.stderr", new_callable=io.StringIO) as errors:
                        self.assertEqual(main([*args, revision]), 2)
                    self.assertIn(reason, errors.getvalue())
                    self.assertEqual(send.call_count, calls)
                    self.assertFalse(output.exists())
            sources.write_text(json.dumps(small), encoding="utf-8")
            with patch("examples.atlas_evidence.client.generate", return_value={"choices": []}) as send, \
                    patch("sys.stdout"):
                self.assertEqual(main([*args, "v1"]), 0)
            send.assert_called_once()
            saved = validate_capture(json.loads(output.read_text(encoding="utf-8")))
            self.assertEqual(saved["response"], {"choices": []})
            self.assertEqual(saved["mode"], "live")

    @unittest.skipUnless(os.name == "posix", "POSIX file permissions")
    def test_plaintext_outputs_are_private_and_dangling_links_block_inference(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            demo = base / "demo"
            optional = ["--with-reweave"] if importlib.util.find_spec("reweave") else []
            run = self.run_cli("demo", "--out", demo, *optional)
            self.assertEqual(run.returncode, 0, run.stderr)
            for path in demo.rglob("*"):
                if path.is_file():
                    self.assertEqual(path.stat().st_mode & 0o077, 0, path)
            output = base / "capture.json"
            output.symlink_to(base / "missing")
            with patch("examples.atlas_evidence.client.generate") as send, patch("sys.stderr"):
                status = main(["capture", "--model", "local", "--sources", str(demo / "sources.json"),
                               "--model-revision", "v1", "--engine-revision", "a1", "--out", str(output)])
            self.assertEqual(status, 2)
            send.assert_not_called()
            self.assertTrue(output.is_symlink())
            self.assertFalse(output.exists())

    def test_offline_demo_and_nonzero_drift(self):
        with tempfile.TemporaryDirectory() as temporary:
            out = Path(temporary) / "demo"
            result = self.run_cli("demo", "--out", out)
            self.assertEqual(result.returncode, 0, result.stderr)
            summary = json.loads((out / "summary.json").read_text())
            self.assertTrue(all(summary["checks"].values()))
            self.assertEqual(summary["model_requests"], 0)
            check = self.run_cli("check", out / "capture.json", "--sources", out / "changed-sources.json", "--out", out / "recheck.json")
            self.assertEqual(check.returncode, 1, check.stderr)
            self.assertFalse(json.loads((out / "recheck.json").read_text())["passed"])
            self.assertTrue((out / "review.html").is_file())
            rendered = self.run_cli("render", out / "capture.json", "--sources", out / "changed-sources.json", "--out", out / "changed-review.html")
            self.assertEqual(rendered.returncode, 1, rendered.stderr)
            self.assertTrue((out / "changed-review.html").is_file())
            repeated = self.run_cli("demo", "--out", out)
            self.assertEqual(repeated.returncode, 2)

    def test_snapshot_hashes_exact_bytes_and_preserves_outputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            source = base / "policy.txt"
            source.write_bytes("Café policy.\r\nSecond line.".encode())
            output = base / "sources.json"
            result = self.run_cli("snapshot", "--id", "policy", "--file", source, "--out", output, "--path", "sources/policy.txt")
            self.assertEqual(result.returncode, 0, result.stderr)
            value = json.loads(output.read_text())
            self.assertEqual(value[0]["text"], "Café policy.\r\nSecond line.")
            prior = output.read_bytes()
            result = self.run_cli("snapshot", "--id", "policy", "--file", source, "--out", output)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(output.read_bytes(), prior)

    def test_tampered_capture_has_nonzero_exit(self):
        with tempfile.TemporaryDirectory() as temporary:
            out = Path(temporary) / "demo"
            self.assertEqual(self.run_cli("demo", "--out", out).returncode, 0)
            path = out / "capture.json"
            value = json.loads(path.read_text())
            value["response"]["choices"][0]["message"]["content"] = "{}"
            path.write_text(json.dumps(value))
            result = self.run_cli("check", path, "--out", out / "invalid.json")
            self.assertEqual(result.returncode, 2)
            self.assertFalse((out / "invalid.json").exists())


if __name__ == "__main__":
    unittest.main()
