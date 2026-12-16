"""Read-only byte identity check for the installed synthetic application."""
import hashlib, importlib, json, pathlib, sys, os

def require(ok,message):
    if not ok:raise ValueError(message)

def package_inventory(root):
    root=pathlib.Path(root)
    require(root.is_dir() and not root.is_symlink(),"Missing regular package root")
    files={}
    for path in root.rglob("*"):
        relative=path.relative_to(root)
        require(not path.is_symlink(),"Unexpected symlink in application package")
        if path.is_dir():continue
        if "__pycache__" in relative.parts and path.suffix==".pyc":continue
        require(path.is_file(),"Unexpected application package entry")
        files[relative.as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
    require(files,"Empty application package")
    return files

def verify_package_files(source,installed):
    expected=package_inventory(source)
    actual=package_inventory(installed)
    require(actual.keys()==expected.keys(),"Installed application file set differs from checked-out source")
    for name,digest in expected.items():
        require(actual[name]==digest,"Installed application bytes differ: "+name)
    return actual

def main():
    source=pathlib.Path(sys.argv[1]).resolve()
    bench=pathlib.Path("/home/frappe/frappe-bench")
    if os.environ.get("LIFELINE_RUNTIME_MODE")=="ubuntu-combined":
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY_ID")=="1498891738" and os.environ.get("GITHUB_JOB")=="exact_python_install" and os.environ.get("GITHUB_WORKFLOW")=="Hospitality V4 Ubuntu patched service image integration","Exact combined qualification context required")
        bench=pathlib.Path("/work/bench")
    require(source==bench/"apps/lifeline_hospitality/lifeline_hospitality","Wrong application source root")
    package=importlib.import_module("lifeline_hospitality")
    installed=pathlib.Path(package.__file__).resolve().parent
    require(installed!=source,"Expected independently installed package, not source-tree import")
    files=verify_package_files(source,installed)
    modules=("api","accounting","shifts","command_claim","finance_guard","qualification","tariff","tari","offline_intent","local_model")
    results={}
    for name in modules:
        mod=importlib.import_module("lifeline_hospitality."+name)
        path=pathlib.Path(mod.__file__).resolve()
        require(path==installed/(name+".py"),"Imported module outside verified application package")
        results[name]=files[name+".py"]
    print(json.dumps({"classification":"NATIVE_INSTALLED_SOURCE_IDENTITY","verified_modules":results,
                      "verified_package_files":files,"file_count":len(files),"release_authorized":False},sort_keys=True))

if __name__=="__main__":main()
