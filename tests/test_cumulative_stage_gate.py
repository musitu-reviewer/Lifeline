"""Exercise actual cumulative workflow stage gate with synthetic exit codes."""
import pathlib
import subprocess
import tempfile
import unittest

NAMES = ("flow", "pdfkit", "pip_coverage", "pebble_coverage", "desk_probe",
         "media", "esbuild", "scan", "coverage", "native", "scheduler",
         "banking", "browser", "tari")
WORKFLOW = pathlib.Path(__file__).resolve().parents[1] / ".github/workflows/hospitality-v4-ubuntu-patched-image.yml"


class CumulativeStageGate(unittest.TestCase):
    def run_gate(self, bad=None):
        source = WORKFLOW.read_text()
        start = source.index('          tari_rc=0\n')
        start = source.index('\n', source.index('bash ci/qualify_combined_tari.sh', start)) + 1
        stop = source.index('          # Export rehearsal runs only after ALL current-image gates pass.', start)
        gate = source[start:stop]
        with tempfile.TemporaryDirectory() as folder:
            statuses = '\n'.join(f'{name}_rc={int(name == bad)}' for name in NAMES)
            script = 'set -euo pipefail\n' + statuses + '\nout="$1"\n' + gate + '\necho ARCHIVE_STARTED\n'
            result = subprocess.run(['bash', '-c', script, 'gate', folder],
                                    capture_output=True, text=True, timeout=10)
            evidence = pathlib.Path(folder) / 'cumulative-stage-exits.txt'
            return result, evidence.read_text() if evidence.is_file() else None

    def test_all_success_admits_archive(self):
        result, evidence = self.run_gate()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('ARCHIVE_STARTED', result.stdout)
        self.assertEqual(evidence, ''.join(f'{name}=0\n' for name in NAMES))

    def test_every_failure_blocks_archive(self):
        for stage in NAMES:
            with self.subTest(stage=stage):
                result, evidence = self.run_gate(stage)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn('ARCHIVE_STARTED', result.stdout)
                self.assertEqual(evidence, ''.join(f'{name}={int(name == stage)}\n' for name in NAMES))


if __name__ == '__main__':
    unittest.main()
