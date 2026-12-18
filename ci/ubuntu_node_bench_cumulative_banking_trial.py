"""Compose owner-approved banking dependency candidate with qualified frontend families."""
import json,os,shutil,sys
import ubuntu_node_bench as original
import ubuntu_node_bench_cumulative_family_trial as prior
import ubuntu_node_bench_banking_downstream_trial as banking
import ubuntu_node_bench_vite_root_trial as vite
OUT=original.OUT
ROOT=banking.ROOT
APPROVED=original.ROOT/"approved-banking-transfer"
EXPECTED={"frappe-react-sdk":"1.17.1-lifeline.1","socket.io-client":"4.8.4","engine.io-client":"6.6.9","ws":"8.23.3"}

def load(p):return json.loads(p.read_text())
def compare(stage):
    for name in ("banking-sdk-downstream.json","banking-downstream-chain-plan.json"):
        vite.require(load(OUT/name)==load(APPROVED/name),"Banking candidate provenance differs: "+name)
    actual=load(OUT/("banking-downstream-"+stage+".json"))
    expected=load(APPROVED/"banking-downstream-offline.json")
    vite.require(actual["chain"]==expected["chain"],"Banking dependency chain differs from reviewed evidence")
    vite.require({x["name"]:x["version"] for x in actual["chain"]}==EXPECTED,"Banking versions differ")
    vite.require(original.sha(OUT/"banking-sdk-original.tgz")==original.sha(APPROVED/"banking-sdk-original.tgz"),"Banking archive changed")

def acquire():
    prior.acquire()
    original.run("cumulative-banking-source",[sys.executable,"/probe/banking_sdk_downstream.py"],ROOT,original.env(),timeout=180)
    modules=ROOT/"node_modules"
    vite.require(modules.is_dir() and not modules.is_symlink(),"Expected local banking dependency tree")
    shutil.rmtree(modules)
    original.run("cumulative-banking-install",["yarn","install","--force","--ignore-scripts","--non-interactive","--production=false"],ROOT,original.env(),timeout=1200)
    original.run("cumulative-banking-derive",["node","/probe/banking-downstream-chain.cjs"],ROOT,original.env(),timeout=600)
    original.run("cumulative-banking-resolve",["yarn","install","--ignore-scripts","--non-interactive","--production=false"],ROOT,original.env(),timeout=1200)
    banking.verify("acquired")
    compare("acquired")
    for i,p in enumerate(original.DIRS):
        (OUT/f"derived-yarn-{i}.lock").write_bytes((p/"yarn.lock").read_bytes())
        (OUT/f"derived-package-{i}.json").write_bytes((p/"package.json").read_bytes())
    vite.write("yarn-locks.json",[original.lock_check(p) for p in original.DIRS])
    prior.studio.verify()
    prior.lodash.verify()

def build_banking():
    # Recovered public source may omit the dotfile Vite reads for this value.
    # The asset prefix is separate from React Router's deployment basename.
    env={**original.env(True),"VITE_BASE_NAME":"banking"}
    original.run("cumulative-banking-offline-build",["yarn","build"],ROOT,env,timeout=900)

def build():
    prior.build()
    banking.verify("offline")
    compare("offline")
    build_banking()
    original.verify_locks(load(OUT/"yarn-locks.json"))
    html=original.ERPNEXT/"erpnext/public/banking/index.html"
    vite.require(html.is_file() and html.stat().st_size>0,"Banking output absent")
    r=load(OUT/"report.json")
    vite.require(r["bundles"]==86 and not r["missing_publisher_bundle_names"],"Desk regression")
    r.update(banking_family="PASS_SCOPED",banking_entry_sha256=original.sha(html),banking_owner_approval="RECORDED",native_banking_acceptance="NOT_RUN",release_authorized=False)
    vite.write("report.json",r)
if __name__=="__main__":
    vite.require(os.getuid()!=0 and os.getgid()!=0,"Nonroot qualification required")
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:]==["acquire"]:acquire()
    elif sys.argv[1:]==["build"]:build()
    else:raise SystemExit("Exact stage required")
