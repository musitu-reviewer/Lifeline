"""Rebuild all Desk bundles with scoped publisher-compatible WebSocket parents."""
import json,sys
import ubuntu_node_bench as original
import ubuntu_node_bench_obsolete_trial as previous
OUT=original.OUT
# No mutation to the banking graph: it requires a separate higher-level repair.
EXPECTED={
 "apps/frappe":{"engine.io-client":"6.6.9","socket.io-adapter":"2.5.9"},
 "apps/erpnext/islands":{"engine.io-client":"6.6.9"},
 "apps/frappe/island-toolchain":{"engine.io-client":"6.6.9"},
 "apps/frappe/studio/frontend":{"engine.io-client":"6.6.9"},
 "apps/frappe/flow":{"engine.io-client":"6.6.9"},
}
INTEGRITY={
 "engine.io-client":"sha512-SW56tqPLLcpG30Jgq0wWmVrV7RPNmREu7H4u0OAxU8XBcuZW8QAZdILWX/tJlX1QrfzhbSU5Zdk5QQEuwuTqOQ==",
 "socket.io-adapter":"sha512-SEuWaysGaqPiGApa6nvwVI5u/7k0U6em6XF4A4RbR8GY1kZUbNDAzw6v9HK/cZ0UQFcdayjLjBYxKjaB1/yPQw==",
}
def verify(stage):
    overlay=json.loads((OUT/"security-overlay.json").read_text())
    rows=[]
    for directory,parents in EXPECTED.items():
        folder=original.BENCH/directory
        for name,version in parents.items():
            approved=[r for r in overlay["changes"] if r["directory"]==directory and r["name"]==name and r["to"]==version and r["integrity"]==INTEGRITY[name]]
            previous.require(approved,"Parent provenance not found: "+directory+" "+name)
            # Use Node's actual resolution from the installed parent's directory.
            js="""const fs=require('node:fs'),path=require('node:path'),{createRequire}=require('node:module');
const root=process.argv[1],name=process.argv[2],version=process.argv[3];
const base=createRequire(path.join(root,'package.json'));
const parent=base.resolve(name+'/package.json');
const pkg=JSON.parse(fs.readFileSync(parent,'utf8'));
if(pkg.name!==name||pkg.version!==version)throw Error('Unexpected parent bytes');
const resolve=createRequire(parent);
const ws=JSON.parse(fs.readFileSync(resolve.resolve('ws/package.json'),'utf8'));
const semver=require('/opt/node/lib/node_modules/npm/node_modules/semver');
const range=pkg.dependencies.ws;
if(ws.name!=='ws'||!semver.satisfies(ws.version,range)||!semver.satisfies(ws.version,'^8.23.0'))throw Error('WebSocket target not installed within publisher range');
console.log(JSON.stringify({parent:name,parent_version:pkg.version,ws_version:ws.version,ws_range:range}));"""
            # original.run logs a stage and returns no parsed result; write
            # the actual package resolution into an evidence file directly.
            import subprocess
            p=subprocess.run(["/opt/node/bin/node","-e",js,str(folder),name,version],cwd=folder,env=original.env(True),capture_output=True,text=True,timeout=60)
            previous.require(p.returncode==0,"Installed parent/child readback failed: "+directory+" "+name+" "+p.stderr[-500:])
            rows.append({"directory":directory,**json.loads(p.stdout)})
    previous.require(len(rows)==6,"Expected six compatible parent constraints")
    report={"classification":"SCOPED_WS_PARENT_RUNTIME_READBACK","stage":stage,"parents":rows,"banking":"UNRESOLVED_HIGHER_LEVEL_PARENT","full_image_scan":"NOT_RUN","release_authorized":False}
    (OUT/f"ws-parent-{stage}.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report),flush=True)
if __name__=="__main__":
    previous.require(original.os.getuid()!=0 and original.os.getgid()!=0,"Nonroot trial required")
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:]==["acquire"]:
        previous.acquire();verify("acquired")
    elif sys.argv[1:]==["build"]:
        previous.build();verify("offline-built")
    else:raise SystemExit("Exact stage required")
