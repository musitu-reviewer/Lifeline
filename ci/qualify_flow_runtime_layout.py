"""Verify Frappe's real bench-local state paths without starting its agent daemon."""
import json
import os
from pathlib import Path
import stat
import tempfile

def require(value,message):
    if not value:raise ValueError(message)

def check_layout(root,runtime,state,uid):
    root=Path(root)
    require(root.is_absolute() and uid!=0,"Restricted runtime identity required")
    require(runtime==root/"flow-server" and state==root/"sites/flow-server","Unexpected Flow lifecycle paths")
    for p in (runtime,state):
        require(p.is_dir() and not p.is_symlink() and p.resolve()==p,"Invalid state path")
        st=p.stat()
        require(st.st_uid==uid and stat.S_IMODE(st.st_mode)==0o700,"Incorrect Flow state ownership or mode")
        # Exercise the actual write boundary, not only a permission flag.
        with tempfile.NamedTemporaryFile(dir=p,prefix=".layout-check-") as f:
            f.write(b"synthetic layout check");f.flush()
            require(Path(f.name).read_bytes()==b"synthetic layout check","Flow state readback failed")
    require(not os.access(root/"apps",os.W_OK),"Application source tree must remain immutable")
    return {"classification":"SCOPED_NATIVE_FLOW_STATE_LAYOUT","runtime_dir":str(runtime),"state_dir":str(state),"nonroot_read_write":"PASS","source_tree_immutable":True,"daemon_started":False,"production_enablement":"NOT_RUN","release_authorized":False}

if __name__=="__main__":
    from frappe.flow.daemon.lifecycle import runtime_dir,state_dir
    from frappe.utils import get_bench_path
    print(json.dumps(check_layout(get_bench_path(),runtime_dir(),state_dir(),os.getuid()),sort_keys=True))
