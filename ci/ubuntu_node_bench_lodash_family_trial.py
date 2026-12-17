"""Qualify Lodash package family without changing publisher constraints."""
import json,os,sys
import ubuntu_node_bench as original
import ubuntu_node_bench_vite_root_trial as previous
def verify():
    original.run("lodash-family-readback",["node","/probe/lodash-family-update.cjs","verify"],env=original.env(True))
    original.run("preserve-prior-overlay",["node","/probe/yarn_security_overlay.cjs","verify"],env=original.env(True))
    previous.readback("lodash-family")
def acquire():
    previous.acquire()
    original.run("lodash-family-derive",["node","/probe/lodash-family-update.cjs","apply"],env=original.env(),timeout=1800)
    plan=json.loads((original.OUT/"lodash-family-plan.json").read_text())
    affected={r["directory"] for r in plan["affected"]}
    for i,p in enumerate(original.DIRS):
        if str(p.relative_to(original.BENCH)) in affected:
            original.run(f"lodash-family-resolve-{i}",["yarn","install","--ignore-scripts","--non-interactive","--production=false"],p,original.env(),timeout=1200)
        (original.OUT/f"derived-yarn-{i}.lock").write_bytes((p/"yarn.lock").read_bytes())
        (original.OUT/f"derived-package-{i}.json").write_bytes((p/"package.json").read_bytes())
    previous.write("yarn-locks.json",[original.lock_check(p) for p in original.DIRS])
    verify()
def build():
    previous.build()
    verify()
    r=json.loads((original.OUT/"report.json").read_text())
    previous.require(r["bundles"]==86 and not r["missing_publisher_bundle_names"],"Bundle regression")
    r.update(lodash_family="PASS_SCOPED",full_candidate_scan="NOT_RUN",release_authorized=False)
    previous.write("report.json",r)
if __name__=="__main__":
    previous.require(os.getuid()!=0 and os.getgid()!=0,"Nonroot qualification required")
    original.OUT.mkdir(exist_ok=True)
    if sys.argv[1:]==["acquire"]:acquire()
    elif sys.argv[1:]==["build"]:build()
    else:raise SystemExit("Exact stage required")
