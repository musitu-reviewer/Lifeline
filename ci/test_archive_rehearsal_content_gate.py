"""Exercise the actual archive rehearsal function with a disposable Docker boundary."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_verify_delivery_image_archive import make_archive

ROOT=Path(__file__).resolve().parents[1]

class RehearsalContentGate(unittest.TestCase):
    def exercise(self, invalid):
        with tempfile.TemporaryDirectory() as d:
            tmp=Path(d); work=tmp/'work'; work.mkdir(); out=tmp/'out'; out.mkdir()
            archive=tmp/'fixture.tar.gz'
            image=make_archive(archive, wrong_layer=invalid)
            source=(ROOT/'ci/qualify_final_runtime_package.sh').read_text()
            function=source[source.index('rehearse_archive() {'):source.index('\nrehearse_archive "$expected"')]
            # Stub only Docker's registry and transport boundary. All gzip, SHA,
            # tar verification, exit handling and shell ordering remain real.
            shell=r'''
set -euo pipefail
work="$TEST_ROOT/work"; out="$TEST_ROOT/out"
docker() {
    case "$1 ${2:-}" in
        "image inspect")
            case "$3" in
                --format)
                    case "$4" in
                        "{{.Id}}") printf '%s\n' "$TEST_IMAGE";;
                        "{{json .RepoTags}}") printf '%s\n' '["source:qualification"]';;
                        "{{json .RepoDigests}}") printf '%s\n' '[]';;
                        *) return 1;;
                    esac;;
                *) return 1;;
            esac;;
        "ps -aq") :;;
        "tag "*) :;;
        "save "*) gzip -dc "$TEST_ROOT/fixture.tar.gz";;
        "image rm") touch "$TEST_ROOT/removed";;
        "info --format") printf '%s\n' 'fixture';;
        "load "*) cat >/dev/null; touch "$TEST_ROOT/loaded";;
        *) return 1;;
    esac
}
''' + function + '\nrehearse_archive "$TEST_IMAGE" restored:qualification runtime-image source:qualification\n'
            env=dict(os.environ,TEST_ROOT=str(tmp),TEST_IMAGE=image)
            result=subprocess.run(['bash','-c',shell],cwd=ROOT,env=env,capture_output=True,text=True)
            receipt=out/'runtime-image-content-identity.json'
            return (result.returncode,(tmp/'removed').exists(),(tmp/'loaded').exists(),json.loads(receipt.read_text()) if receipt.exists() and receipt.stat().st_size else None,image,result.stderr)
    def test_corrupt_layer_rejected_before_removing_image(self):
        rc,removed,loaded,receipt,image,err=self.exercise(True)
        self.assertNotEqual(rc,0,err)
        self.assertFalse(removed,'Invalid archive must not remove the original image')
        self.assertFalse(loaded,'Invalid archive must not be loaded')
    def test_valid_layer_checked_and_receipt_retained(self):
        rc,removed,loaded,receipt,image,err=self.exercise(False)
        self.assertEqual(rc,0,err)
        self.assertTrue(removed and loaded)
        self.assertIsNotNone(receipt,'Independent layer/config evidence missing')
        self.assertEqual(receipt['image_id'],image)
        self.assertEqual(receipt['layer_digests'],'PASS')
        self.assertIs(receipt['release_authorized'],False)
