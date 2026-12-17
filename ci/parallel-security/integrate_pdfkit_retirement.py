"""Integrate the exact scoped PDFKit retirement source delta before image layering.

Only invoked in the existing credential-free, network-none Ubuntu Python builder.
The publisher lock remains unchanged; the runtime wheel and Bench source are
derived from the exact verified preimage, not from a changed dependency index.
"""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

from pdfkit_source_migration import VERSION, pdf, print_utils, builder, once, require

ROOT=Path("/work")
FILES={
    "frappe/utils/pdf.py":pdf,
    "frappe/utils/print_utils.py":print_utils,
    "frappe/utils/print_format_generator.py":builder,
    "pyproject.toml":lambda s:once(s,'    "pdfkit~=1.0.0",\n',''),
    "frappe/__init__.py":lambda s:once(s,'__version__ = "16.65.0"','__version__ = "'+VERSION+'"'),
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def derive(root, changes):
    require(set(changes)==set(FILES),"Unexpected scoped source delta")
    result={}
    for name,fn in FILES.items():
        p=root/name
        require(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root.resolve()),"Invalid source preimage")
        old=p.read_bytes()
        require(sha(old)==changes[name]["before_sha256"],"Source preimage differs: "+name)
        new=fn(old.decode("utf-8")).encode("utf-8")
        require(sha(new)==changes[name]["after_sha256"],"Scoped source delta differs: "+name)
        result[name]=new
    return result

def wheel_payload(path):
    with zipfile.ZipFile(path) as z:
        require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),"Invalid wheel")
        return {n:sha(z.read(n)) for n in z.namelist()
                if not n.endswith("/") and not n.split("/")[0].endswith(".dist-info")}

def inventory(py):
    code="import importlib.metadata as m,json;print(json.dumps(sorted((d.metadata['Name'].lower(),d.version) for d in m.distributions())))"
    rows=json.loads(subprocess.check_output([str(py),"-c",code],text=True))
    require(len(rows)==len(dict(rows)),"Duplicate installed distribution identity")
    return dict(rows)

def run(args,cwd=ROOT):
    env={**os.environ,"PIP_NO_INDEX":"1","PIP_DISABLE_PIP_VERSION_CHECK":"1","PYTHONNOUSERSITE":"1"}
    subprocess.run([str(x) for x in args],cwd=cwd,env=env,check=True,timeout=900)

def main():
    require(os.getuid()!=0 and os.getgid()!=0 and Path.cwd()==ROOT,"Restricted offline builder required")
    source=ROOT/"publisher-lock/apps/frappe"
    bench=ROOT/"bench/apps/frappe"
    require(not (ROOT/"bench/sites/lifeline-v4.test").exists(),"Fresh scratch Bench required")
    evidence=ROOT/"qualified-pdfkit-transfer"
    report=json.loads((evidence/"pdfkit-source-migration.json").read_text())
    native=json.loads((evidence/"pdfkit-free-native-report.json").read_text())
    require(report["classification"]=="SCOPED_SOURCE_DERIVED_PDFKIT_REMOVAL_CANDIDATE" and report["upstream_version"]=="16.65.0" and report["derived_version"]==VERSION and report["other_runtime_imports"]==[] and report["release_authorized"] is False,"Unqualified source derivation")
    require(native["classification"]=="SCOPED_NATIVE_PDFKIT_FREE_FINANCIAL_PRINT" and native["pdfkit_distribution_absent"] is native["pdfkit_module_absent"] is native["guest_denied"] is native["unsupported_renderer_denied"] is True and native["financial_mutations"]==0 and native["release_authorized"] is False,"Native scoped evidence incomplete")
    require(set(native["documents"])=={"invoice","invoice_encrypted","payment","payment_encrypted","merged","folio","attached_invoice"} and all(row["text_readback"]==row["geometry"]=="PASS" for row in native["documents"].values()),"Native document evidence incomplete")
    changes=report["changes"]
    expected=derive(source,changes)
    require(derive(bench,changes)==expected,"Bench source preimage differs")
    scratch=ROOT/"pdfkit-derived-source"
    require(not scratch.exists(),"Scratch already exists")
    shutil.copytree(source,scratch,symlinks=True)
    for name,data in expected.items():
        (scratch/name).write_bytes(data)
    out=ROOT/"pdfkit-derived-wheel"
    out.mkdir()
    run([sys.executable,"-m","pip","--isolated","wheel","--no-deps","--no-index","--no-build-isolation","--wheel-dir",out,scratch],scratch)
    candidates=list(out.glob("*.whl"))
    require(len(candidates)==1 and candidates[0].name.startswith("frappe-"+VERSION+"-"),"Unexpected derived wheel identity")
    wheel=candidates[0]
    original=list((ROOT/"wheel-frappe").glob("frappe-16.65.0-*.whl"))
    require(len(original)==1,"Original exact wheel absent")
    old,new=wheel_payload(original[0]),wheel_payload(wheel)
    expected_payload={**old}
    for name,data in expected.items():
        if name.startswith("frappe/"):
            require(name in old and old[name]==changes[name]["before_sha256"],"Original wheel source differs")
            expected_payload[name]=sha(data)
    require(new==expected_payload,"Unrelated wheel payload change")
    py=ROOT/"qualified-venv/bin/python"
    before=inventory(py)
    require(before["frappe"]=="16.65.0" and before["pdfkit"]=="1.0.0","Original installed closure differs")
    digest=sha(wheel.read_bytes())
    req=ROOT/"pdfkit-derived-requirements.txt"
    req.write_text(wheel.as_uri()+" --hash=sha256:"+digest+"\n")
    run([py,"-m","pip","--isolated","install","--no-index","--no-deps","--force-reinstall","--require-hashes","-r",req])
    run([py,"-m","pip","--isolated","uninstall","-y","pdfkit"])
    want={**before,"frappe":VERSION}
    del want["pdfkit"]
    require(inventory(py)==want,"Unapproved distribution drift")
    run([py,"-m","pip","check"])
    run([py,"-c",'''import hashlib,importlib.metadata as m,importlib.util as u,json,pathlib,sys
assert u.find_spec("pdfkit") is None
assert m.version("frappe")==sys.argv[1]
assert not any(r.lower().startswith("pdfkit") for r in m.distribution("frappe").requires)
root=pathlib.Path(u.find_spec("frappe").origin).parent
for name,digest in json.loads(sys.argv[2]).items():
    if name.startswith("frappe/"):
        assert hashlib.sha256((root/name.removeprefix("frappe/")).read_bytes()).hexdigest()==digest
import frappe,erpnext,plutoprint
''',VERSION,json.dumps({k:sha(v) for k,v in expected.items()})])
    for name,data in expected.items():
        (bench/name).write_bytes(data)
    (ROOT/"pdfkit-runtime-integration.json").write_text(json.dumps({
        "classification":"SCOPED_CUMULATIVE_PDFKIT_SOURCE_INTEGRATION",
        "frappe_version":VERSION,"source_delta":changes,"wheel_sha256":digest,
        "original_wheel_sha256":sha(original[0].read_bytes()),"scoped_evidence_run":50014372779,
        "source_preimages_and_postimages":"PASS","wheel_payload_delta":"PASS",
        "pdfkit_module_absent":True,"pdfkit_distribution_absent":True,
        "other_distributions_unchanged":True,"pip_check":"PASS",
        "whole_image_scan":"NOT_RUN","combined_native_print":"NOT_RUN",
        "release_authorized":False},indent=2)+"\n")
    print((ROOT/"pdfkit-runtime-integration.json").read_text())

if __name__=="__main__":
    main()
