"""Restore the publisher's built-asset link in an isolated CI bench."""
import argparse,hashlib,json,os,pathlib,shutil,urllib.parse
def main():
    p=argparse.ArgumentParser();p.add_argument("--bench",type=pathlib.Path,required=True);p.add_argument("--work",type=pathlib.Path,required=True);p.add_argument("--financial-pdf-reference",action="store_true");a=p.parse_args()
    if a.financial_pdf_reference:
        from github_qualification_context import validate
        validate(os.environ,"native_erpnext_baseline")
        if os.environ.get("GITHUB_REPOSITORY_ID")!="1498891738" or os.environ.get("GITHUB_WORKFLOW")!="Hospitality V4 native financial PDF reference":raise ValueError("Dedicated synthetic PDF context required")
    else:
        from github_browser_context import validate
        validate(os.environ)
    bench=a.bench.resolve()
    if bench!=pathlib.Path("/home/frappe/frappe-bench") or not a.work.name.startswith("lifeline-native."):raise ValueError("Exact disposable bench required")
    cfg=json.loads((bench/"sites/lifeline-v4.test/site_config.json").read_text())
    if type(cfg.get("lifeline_synthetic_demo")) is not int or cfg["lifeline_synthetic_demo"]!=1 or cfg.get("db_host")!="127.0.0.1":raise ValueError("Synthetic local site only")
    publisher=bench/"assets";site=bench/"sites/assets"
    if (publisher/"assets.json").is_file():
        source=publisher.resolve()
        if site.resolve()!=source:
            if site.exists() or site.is_symlink():
                previous=a.work/"original-sites-assets"
                if previous.exists() or previous.is_symlink():raise ValueError("Previous assets path already present")
                shutil.move(str(site),str(previous))
            site.symlink_to(source,target_is_directory=True)
    elif (site/"assets.json").is_file():
        source=site.resolve()
    else:raise ValueError("Pinned publisher contains no built assets manifest")
    if not source.is_relative_to(bench):raise ValueError("Publisher assets outside bench")
    manifest=site/"assets.json";raw=manifest.read_bytes()
    data=json.loads(raw)
    if not isinstance(data,dict) or not data:raise ValueError("Invalid publisher asset manifest")
    if not all(key in data for key in ("website.bundle.css","desk.bundle.js")):raise ValueError("Required publisher login/Desk bundle names missing")
    missing=[]
    for name,url in data.items():
        if not isinstance(name,str) or not isinstance(url,str):raise ValueError("Unexpected publisher manifest entry")
        u=urllib.parse.urlsplit(url)
        if u.scheme or u.netloc or not u.path.startswith("/assets/"):raise ValueError("Unexpected publisher asset location")
        path=(site/u.path.removeprefix("/assets/")).resolve()
        if not(path.is_relative_to(source) or path.is_relative_to(bench/"apps")):raise ValueError("Asset outside approved publisher tree")
        if not path.is_file():missing.append(name)
    if missing:raise ValueError("Missing actual publisher bundles: "+str(missing[:20]))
    print(json.dumps({"classification":"ACTUAL_PUBLISHER_ASSET_MANIFEST","manifest_sha256":hashlib.sha256(raw).hexdigest(),"bundle_count":len(data),"missing_bundles":0,"source":str(source),"release_authorized":False}))
if __name__=="__main__":main()
