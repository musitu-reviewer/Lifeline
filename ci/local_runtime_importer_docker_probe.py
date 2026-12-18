"""Real Docker-save/load integration using only tiny, synthetic fixture images.
Run on a dedicated hosted runner; never on an existing deployment host.
"""
import hashlib,io,json,os,pathlib,subprocess,tarfile,tempfile
from local_runtime_importer import docker,inventory,import_pair,load
from stage_delivery_candidate import stage
from test_delivery_archive_gate import DeliveryArchiveGate

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(*args,**kwargs):return subprocess.run(docker(*args),check=True,**kwargs)
def main():
    assert os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
    assert os.environ.get("GITHUB_REPOSITORY")=="musitu-reviewer/Lifeline" and os.environ.get("GITHUB_REF")=="refs/heads/qualification/phase1-local-runtime-importer-20261218"
    tags=["lifeline-import-probe-app:qualification","lifeline-import-probe-model:qualification"]
    before=inventory()
    assert before["containers"]==before["volumes"]==0 and not set(tags)&before["tags"]
    created=[]
    try:
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);source=root/"source";source.mkdir()
            DeliveryArchiveGate().inputs(source)
            for tag,name in zip(tags,("runtime-image.tar.gz","tari-image.tar.gz"),strict=True):
                buf=io.BytesIO()
                with tarfile.open(fileobj=buf,mode="w") as t:
                    b=("disposable importer probe "+tag).encode();info=tarfile.TarInfo("fixture.txt");info.size=len(b);t.addfile(info,io.BytesIO(b))
                p=run("image","import","--platform","linux/amd64","-",tag,input=buf.getvalue(),stdout=subprocess.PIPE)
                image=p.stdout.decode().strip();assert image.startswith("sha256:") and image not in before["images"]
                created.append(image)
                import gzip
                with gzip.open(source/name,"wb") as out:
                    with subprocess.Popen(docker("image","save",tag),stdout=subprocess.PIPE) as proc:
                        import shutil
                        shutil.copyfileobj(proc.stdout,out);assert proc.wait()==0
            report_path=source/"runtime-package-rehearsal.json";r=json.loads(report_path.read_text())
            r.update(image_id=created[0],model_image_id=created[1],archive_sha256=sha(source/"runtime-image.tar.gz"),archive_bytes=(source/"runtime-image.tar.gz").stat().st_size,model_archive_sha256=sha(source/"tari-image.tar.gz"),model_archive_bytes=(source/"tari-image.tar.gz").stat().st_size)
            r["phase1_residual_risk"]["image_id"]=created[0];report_path.write_text(json.dumps(r))
            package=root/"internal-pair.zip";m=stage(source,package);package.chmod(0o600)
            receipt={"classification":"SCOPED_ENCRYPTED_B2_RUNTIME_PAIR_NOT_RELEASE","snapshot_id":"a"*64,"encrypted_backup":"PASS","remote_archive_readback":"PASS","package_bytes":package.stat().st_size,"package_sha256":sha(package),"app_image_id":created[0],"model_image_id":created[1],"archive_files":{n:m["files"][n] for n in ("runtime-image.tar.gz","tari-image.tar.gz")},"release_authorized":False}
            for tag in tags:run("image","rm",tag,stdout=subprocess.DEVNULL)
            assert inventory()==before
            result=import_pair(package,receipt,inventory,load)
            assert result["exact_reimport"]=="PASS_SCOPED" and inventory()["images"]==before["images"]|set(created)
            print(json.dumps({"classification":"ACTUAL_DOCKER_SYNTHETIC_IMPORTER_REGRESSION_NOT_RELEASE","fixture_images":2,"archive_identity":"PASS","local_reimport":"PASS","original_images_absent":True,"production_runtime_used":False,"release_authorized":False},sort_keys=True))
    finally:
        for tag in tags:
            if tag in inventory()["tags"]:run("image","rm",tag,stdout=subprocess.DEVNULL)
        assert inventory()==before
if __name__=="__main__":main()
