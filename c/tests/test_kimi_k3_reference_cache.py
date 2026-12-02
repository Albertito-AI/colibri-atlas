"""Exercise the vendor cache without downloading or running model code."""
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


class ReferenceCacheTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import numpy
        except ImportError:
            raise unittest.SkipTest("the reference generator requires numpy")
        source = Path(__file__).resolve().parents[1] / "tools" / "make_kimi_k3_ref.py"
        spec = importlib.util.spec_from_file_location("kimi_reference", source)
        cls.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.tool)

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.cache = Path(self.directory.name) / "vendor"
        self.sample = b"# reference fixture\n"
        self.filename = "model.py"
        digest = hashlib.sha256(self.sample).hexdigest()
        pins = patch.object(self.tool, "VENDOR_FILES", {self.filename: digest})
        pins.start()
        self.addCleanup(pins.stop)

    def test_missing_cache_never_requests_a_file(self):
        with patch.object(self.tool.urllib.request, "urlopen") as request:
            with self.assertRaisesRegex(SystemExit, "--fetch-vendor"):
                self.tool.prepare_vendor(self.cache)
            request.assert_not_called()

    def test_explicit_fetch_verifies_and_exits_before_model_import(self):
        argv = ["make_kimi_k3_ref.py", "--vendor-dir", str(self.cache), "--fetch-vendor"]
        with patch.object(sys, "argv", argv), patch.object(self.tool, "load_vendor") as load:
            with patch.object(self.tool.urllib.request, "urlopen", return_value=io.BytesIO(self.sample)):
                self.assertEqual(self.tool.main(), 0)
            load.assert_not_called()
        self.assertEqual((self.cache / self.filename).read_bytes(), self.sample)
        with patch.object(self.tool.urllib.request, "urlopen") as request:
            self.tool.prepare_vendor(self.cache)
            request.assert_not_called()

    def test_digest_mismatch_leaves_no_downloaded_file(self):
        with patch.object(self.tool.urllib.request, "urlopen", return_value=io.BytesIO(b"different")):
            with self.assertRaisesRegex(SystemExit, "sha256"):
                self.tool.prepare_vendor(self.cache, fetch=True)
        self.assertFalse((self.cache / self.filename).exists())

    def test_reference_run_sets_hub_offline_before_loading_inputs(self):
        self.cache.mkdir()
        (self.cache / self.filename).write_bytes(self.sample)
        argv = ["make_kimi_k3_ref.py", "--vendor-dir", str(self.cache), "--fixture", str(self.cache)]
        with patch.object(sys, "argv", argv), patch.dict(os.environ, {"HF_HUB_OFFLINE": "0"}):
            with self.assertRaises(FileNotFoundError):
                self.tool.main()
            self.assertEqual(os.environ["HF_HUB_OFFLINE"], "1")


if __name__ == "__main__":
    unittest.main()
