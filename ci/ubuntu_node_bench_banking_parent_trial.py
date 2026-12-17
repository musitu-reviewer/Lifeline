"""Qualify synchronized banking SDK and WebSocket dependencies on the successful Vite base."""
import json,os,sys
import ubuntu_node_bench as original
import ubuntu_node_bench_vite_root_trial as previous
ROOT=original.BENCH/"apps/erpnext/banking"
def verify():
    original.run("banking-parent-readback",["node","/probe/banking-parent-update.cjs","verify"],ROOT,original.env(True))
    original.run("preserve-prior-overlay",["node","/probe/yarn_security_overlay.cjs","verify"],env=original.env(True))
    previous.readback("banking-parent")
def acquire():
    previous.acquire()
    original.run("banking-parent-derive",["node","/probe/banking-parent-update.cjs","apply"],ROOT,original.env(),timeout=1800)
    original.run("banking-parent-resolve",["yarn","install","--ignore-scripts","--non-interactive","--production=false"],ROOT,original.env(),timeout=1200)
    for i,p in enumerate(original.DIRS):
        (original.OUT/f"derived-yarn-{i}.lock").write_bytes((p/"yarn.lock").read_bytes())
        (original.OUT/f"derived-package-{i}.json").write_bytes((p/"package.json").read_bytes())
    previous.write("yarn-locks.json",[original.lock_check(p) for p in original.DIRS])
    verify()
def build():
    previous.build()
    verify()
    r=json.loads((original.OUT/"report.json").read_text())
    previous.require(r["bundles"]==86 and not r["missing_publisher_bundle_names"],"Bundle regression")
    r.update(banking_parent="PASS_SCOPED",full_candidate_scan="NOT_RUN",release_authorized=False)
    previous.write("report.json",r)
if __name__=="__main__":
    previous.require(os.getuid()!=0 and os.getgid()!=0,"Nonroot qualification required")
    original.OUT.mkdir(exist_ok=True)
    if sys.argv[1:]==["acquire"]:acquire()
    elif sys.argv[1:]==["build"]:build()
    else:raise SystemExit("Exact stage required")
