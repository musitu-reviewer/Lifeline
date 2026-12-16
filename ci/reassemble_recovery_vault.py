"""Reassemble and verify the retained Actions artifact vault; never run it."""
import hashlib,json,pathlib,sys,zipfile
root=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else ".")
m=json.loads((root/"vault-manifest.json").read_text())
target=root/"ALL_RETAINED_ACTIONS_ARTIFACTS.zip"
assert not target.exists(),"Refuse to overwrite existing archive"
digest=hashlib.sha256()
with target.open("xb") as out:
    for item in m["parts"]:
        p=root/item["file"]
        raw=p.read_bytes()
        assert len(raw)==item["bytes"] and hashlib.sha256(raw).hexdigest()==item["sha256"],p.name
        digest.update(raw);out.write(raw)
assert target.stat().st_size==m["archive_bytes"] and digest.hexdigest()==m["archive_sha256"]
with zipfile.ZipFile(target) as z:
    inventory=json.loads(z.read("artifact-inventory.json"))
    results=json.loads(z.read("artifact-transfer-results.json"))
    expected={a["id"]:a for a in inventory["artifacts"]}
    for result in results:
        if result["status"]!="VERIFIED":continue
        aid=result["id"]
        with z.open(f"artifacts/{aid}.zip") as f:
            h=hashlib.sha256();count=0
            while data:=f.read(1024*1024):h.update(data);count+=len(data)
        assert count==expected[aid]["size"] and "sha256:"+h.hexdigest()==expected[aid]["digest"]
print("Verified",m["verified_count"],"of",m["inventory_count"],"artifact ZIPs")
if m["unrecovered"]:raise SystemExit("Incomplete inventory: consult vault-manifest.json")
