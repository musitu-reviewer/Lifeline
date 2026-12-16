"""Review bounded, synthetic browser diagnostics from one preserved run."""
import hashlib
import json
import pathlib
import re
import sys
root=pathlib.Path(sys.argv[1]).resolve()
manifest=root/"SHA256SUMS"
verified=set()
for line in manifest.read_text().splitlines():
    digest,name=line.split("  ",1)
    rel=pathlib.PurePosixPath(name)
    assert not rel.is_absolute() and ".." not in rel.parts
    path=root/rel
    assert path.is_file() and not path.is_symlink()
    assert hashlib.sha256(path.read_bytes()).hexdigest()==digest
    verified.add(str(rel))
assert "browser-result.json" in verified
rows=json.loads((root/"browser-result.json").read_text())
assert isinstance(rows,list)
reports={r["classification"]:r for r in rows}
identity=reports["NATIVE_BROWSER_SERVER_IDENTITY"]
assert identity["verified_tls"]=="PASS" and identity["authenticated_actor"]=="PASS"
desk=reports.get("SYNTHETIC_DESK_DIAGNOSTICS",{})
preflight=reports.get("NATIVE_PAGE_BROWSER_PREFLIGHT",{})
boot=preflight.get("boot",{})
endpoint=preflight.get("page_endpoint",{})
assert desk or preflight, "No observed browser preflight or Desk evidence"
page=desk.get("page",{})
board=desk.get("read_only_room_board",{})
# Do not republish console messages, raw document text or arbitrary URL strings.
console=desk.get("console",[])
markers={"missing_asset":("404","failed to load resource"),"script_error":("referenceerror","typeerror","syntaxerror"),"route_error":("not permitted","not found","permissionerror"),"network_error":("net::","failed to fetch"),"socket_error":("socket.io","websocket")}
categories={k:sum(any(v in str(x.get("message","")).lower() for v in vals) for x in console if isinstance(x,dict)) for k,vals in markers.items()}
route=page.get("route")
route_type="lifeline-reception" if isinstance(route,list) and "lifeline-reception" in route else "OTHER_OR_MISSING"
exc=board.get("exception_type")
if not isinstance(exc,str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,100}",exc):exc=None
report={"classification":"PRESERVED_NATIVE_BROWSER_DIAGNOSTICS_ONLY","source_run":int(sys.argv[3]) if len(sys.argv)>3 else 49775775487,"source_artifact":int(sys.argv[4]) if len(sys.argv)>4 else 16987951224,"verified_manifest_entries":len(verified),"verified_tls":"PASS","authenticated_actor":"PASS","preflight_present":bool(preflight),"boot_page_admitted":boot.get("page_admitted"),"boot_router_ready":boot.get("router_ready"),"boot_container_ready":boot.get("container_ready"),"page_endpoint_status":endpoint.get("status"),"page_endpoint_present":endpoint.get("page_present"),"page_endpoint_script_present":endpoint.get("script_present"),"desk_diagnostics_present":bool(desk),"desk_frappe_loaded":page.get("frappe_loaded"),"desk_page_registered":page.get("page_registered"),"desk_route":route_type,"desk_article_count":page.get("articles"),"room_board_http_status":board.get("status"),"room_board_array":board.get("has_room_array"),"room_board_exception_type":exc,"console_categories":categories,"native_reception_acceptance":"FAIL","release_authorized":False}
pathlib.Path(sys.argv[2]).write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report,sort_keys=True))
