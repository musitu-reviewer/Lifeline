"""Recovery CI tests use a separate temporary Git repository, not live data."""
import pathlib
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'ci/verify_recovered_source.py'

class SourceRecovery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = pathlib.Path(self.tmp.name)
        # Use actual recovered baseline, without depending on a tag on GitLab.
        import json
        manifest = json.loads(subprocess.check_output(['git','show','recovered-build03-20261213:TRANSFER_MANIFEST.json'], cwd=ROOT)) if self._has_local_tag() else json.loads(subprocess.check_output(['git','show','cf9e48b7747b942ba484e49430a1885cd28178cf:TRANSFER_MANIFEST.json'], cwd=ROOT))
        ref = 'recovered-build03-20261213' if self._has_local_tag() else 'cf9e48b7747b942ba484e49430a1885cd28178cf'
        for name in list(manifest['files']) + ['TRANSFER_MANIFEST.json']:
            p = self.repo / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(subprocess.check_output(['git','show',f'{ref}:{name}'], cwd=ROOT))
        (self.repo/'ci').mkdir()
        shutil.copyfile(SCRIPT,self.repo/'ci/verify_recovered_source.py')
        self.git('init','-q'); self.git('config','user.email','test@example.test'); self.git('config','user.name','Recovery test')
        self.git('add','--all'); self.git('commit','-qm','test baseline')
        # The verifier must allow precisely the source paths plus manifest; put
        # the CI program outside the source baseline in the next commit.
        self.git('rm','--cached','ci/verify_recovered_source.py'); self.git('commit','-qm','baseline source only')
        self.baseline=self.git('rev-parse','HEAD').strip()
    def _has_local_tag(self):
        return subprocess.run(['git','show-ref','--verify','--quiet','refs/tags/recovered-build03-20261213'],cwd=ROOT).returncode==0
    def git(self,*args):
        return subprocess.check_output(['git',*args],cwd=self.repo,text=True,stderr=subprocess.STDOUT)
    def run_verify(self,ref):
        import sys
        return subprocess.run([sys.executable,str(self.repo/'ci/verify_recovered_source.py'),'--baseline',ref],cwd=self.repo,text=True,capture_output=True)
    def test_explicit_immutable_commit_without_tag(self):
        result=self.run_verify(self.baseline)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('"source_files_verified": 68',result.stdout)
    def test_changed_source_rejected(self):
        p=self.repo/'START_HERE.md'; p.write_text('changed\n')
        self.git('add','START_HERE.md');self.git('commit','-qm','changed source')
        result=self.run_verify(self.git('rev-parse','HEAD').strip())
        self.assertNotEqual(result.returncode,0)
        self.assertIn('START_HERE.md',result.stderr)
