"""Cumulative composition of independently qualified Studio and Lodash trials."""
import json,os,sys
import ubuntu_node_bench as original
import ubuntu_node_bench_studio_family_trial as studio
import ubuntu_node_bench_lodash_family_trial as lodash
import ubuntu_node_bench_vite_root_trial as vite

def compare_approved_lodash():
    approved=json.loads((original.ROOT/"approved-lodash-family-plan.json").read_text())
    actual=json.loads((original.OUT/"lodash-family-plan.json").read_text())
    vite.require(approved["classification"]==actual["classification"]=="SCOPED_LODASH_FAMILY_PLAN","Unexpected plan classification")
    for key in ("version","approved","affected"):
        vite.require(approved[key]==actual[key],"Cumulative Lodash qualification differs from verified candidate: "+key)

def acquire():
    studio.acquire()
    original.run("cumulative-lodash-derive",["node","/probe/lodash-family-update.cjs","apply"],env=original.env(),timeout=1800)
    compare_approved_lodash()
    plan=json.loads((original.OUT/"lodash-family-plan.json").read_text())
    affected={r["directory"] for r in plan["affected"]}
    for i,p in enumerate(original.DIRS):
        if str(p.relative_to(original.BENCH)) in affected:
            original.run(f"cumulative-lodash-resolve-{i}",["yarn","install","--ignore-scripts","--non-interactive","--production=false"],p,original.env(),timeout=1200)
        (original.OUT/f"derived-yarn-{i}.lock").write_bytes((p/"yarn.lock").read_bytes())
        (original.OUT/f"derived-package-{i}.json").write_bytes((p/"package.json").read_bytes())
    vite.write("yarn-locks.json",[original.lock_check(p) for p in original.DIRS])
    studio.verify()
    lodash.verify()
def build():
    compare_approved_lodash()
    studio.build()
    lodash.verify()
    r=json.loads((original.OUT/"report.json").read_text())
    vite.require(r["bundles"]==86 and not r["missing_publisher_bundle_names"],"Cumulative bundle regression")
    r.update(studio_family="PASS_SCOPED",lodash_family="PASS_SCOPED",full_candidate_scan="NOT_RUN",release_authorized=False)
    vite.write("report.json",r)
if __name__=="__main__":
    vite.require(os.getuid()!=0 and os.getgid()!=0,"Nonroot qualification required")
    original.OUT.mkdir(exist_ok=True)
    if sys.argv[1:]==["acquire"]:acquire()
    elif sys.argv[1:]==["build"]:build()
    else:raise SystemExit("Exact stage required")
