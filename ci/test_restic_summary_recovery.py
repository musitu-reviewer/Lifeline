"""A successful large backup cannot lose its receipt because progress is verbose."""
import json,os,pathlib,subprocess,tempfile,unittest
from b2_runtime_custody import restic_command
class BackupSummary(unittest.TestCase):
    def test_large_successful_progress_stream_retains_only_final_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            script=root/"restic"
            script.write_text("#!"+os.path.realpath(os.sys.executable)+"\nimport json\nfor _ in range(18000): print(json.dumps({'message_type':'status','bytes_done':123456789,'total_bytes':5000000000}))\nprint(json.dumps({'message_type':'summary','snapshot_id':'a'*64}))\n")
            script.chmod(0o700)
            env={"PATH":d,"HOME":d,"RESTIC_REPOSITORY":str(root/"repo")}
            raw=restic_command(env,"backup","--json","--tag","lifeline-runtime-pair","--","internal-pair.zip")
            self.assertEqual([json.loads(x) for x in raw.splitlines()],[{"message_type":"summary","snapshot_id":"a"*64}])
    def test_nonzero_or_ambiguous_backup_does_not_admit_summary(self):
        for tail in ("raise SystemExit(1)","print(json.dumps({'message_type':'summary','snapshot_id':'b'*64}))"):
            with self.subTest(tail=tail),tempfile.TemporaryDirectory() as d:
                root=pathlib.Path(d);script=root/"restic"
                script.write_text("#!"+os.path.realpath(os.sys.executable)+"\nimport json\nprint(json.dumps({'message_type':'summary','snapshot_id':'a'*64}))\n"+tail+"\n")
                script.chmod(0o700)
                env={"PATH":d,"HOME":d,"RESTIC_REPOSITORY":str(root/"repo")}
                with self.assertRaises(ValueError):restic_command(env,"backup","--json","--","internal-pair.zip")
if __name__=="__main__":unittest.main()
