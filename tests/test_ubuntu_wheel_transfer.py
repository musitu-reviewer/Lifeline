"""Exact wheel transfer regression: only the network boundary is simulated."""
import hashlib
import http.client
import importlib.util
import io
import pathlib
import sys
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load_resolver():
    # The Ubuntu builder installs packaging explicitly. The bootstrap runner
    # may supply it through pip's own vendor directory; use it only for tests.
    try:
        import packaging
    except ModuleNotFoundError:
        import pip._vendor
        sys.path.insert(0, str(pathlib.Path(pip._vendor.__file__).parent))
    spec = importlib.util.spec_from_file_location("wheel_resolution", ROOT / "ci/ubuntu_wheel_resolution.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BrokenStream(io.BytesIO):
    def read(self, size=-1):
        if self.tell():
            raise http.client.IncompleteRead(b"partial")
        return super().read(3)


class WheelTransfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resolver = load_resolver()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.wheels = self.root / "wheels"
        self.wheels.mkdir()
        self.payload = b"synthetic verified wheel bytes"
        self.row = {
            "status": "SELECTED", "filename": "fixture-1.0-py3-none-any.whl",
            "url": "https://files.pythonhosted.org/packages/fixture.whl",
            "size": len(self.payload), "sha256": hashlib.sha256(self.payload).hexdigest(),
        }
        self.target = self.wheels / self.row["filename"]
        out = patch.object(self.resolver, "OUT", self.root)
        out.start()
        self.addCleanup(out.stop)
        sleep = patch.object(self.resolver.time, "sleep")
        sleep.start()
        self.addCleanup(sleep.stop)

    def test_interrupted_stream_restarts_cleanly(self):
        with patch.object(self.resolver, "request", side_effect=[
            BrokenStream(self.payload), urllib.error.URLError("temporary"), io.BytesIO(self.payload)
        ]) as request:
            result = self.resolver.verify(self.row)
        self.assertEqual(result["status"], "WHEEL_BYTES_VERIFIED")
        self.assertEqual(result["download_attempts"], 3)
        self.assertEqual(request.call_count, 3)
        self.assertEqual(self.target.read_bytes(), self.payload)
        self.assertEqual(list(self.wheels.iterdir()), [self.target])

    def test_wrong_digest_fails_without_retry_or_published_bytes(self):
        with patch.object(self.resolver, "request", return_value=io.BytesIO(b"x" * len(self.payload))) as request:
            result = self.resolver.verify(self.row)
        self.assertEqual(result["status"], "WHEEL_VERIFICATION_FAILED")
        self.assertEqual(request.call_count, 1)
        self.assertEqual(list(self.wheels.iterdir()), [])

    def test_retry_limit_leaves_no_partial_files(self):
        with patch.object(self.resolver, "request", side_effect=urllib.error.URLError("unavailable")) as request:
            result = self.resolver.verify(self.row)
        self.assertEqual(result["status"], "WHEEL_VERIFICATION_FAILED")
        self.assertEqual(request.call_count, 4)
        self.assertEqual(list(self.wheels.iterdir()), [])

    def test_existing_target_is_not_overwritten(self):
        self.target.write_bytes(b"existing")
        with patch.object(self.resolver, "request") as request:
            result = self.resolver.verify(self.row)
        self.assertEqual(result["status"], "WHEEL_VERIFICATION_FAILED")
        request.assert_not_called()
        self.assertEqual(self.target.read_bytes(), b"existing")

    def test_permanent_http_error_is_not_retried(self):
        error = urllib.error.HTTPError(self.row["url"], 404, "missing", None, None)
        with patch.object(self.resolver, "request", side_effect=error) as request:
            result = self.resolver.verify(self.row)
        self.assertEqual(result["status"], "WHEEL_VERIFICATION_FAILED")
        self.assertEqual(request.call_count, 1)
        self.assertEqual(list(self.wheels.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
