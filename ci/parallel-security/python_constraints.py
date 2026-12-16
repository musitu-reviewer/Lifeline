"""Review exact installed public publisher Python constraints; qualify setuptools wheel independently."""
import importlib.metadata as md,json,pathlib,re,sys
from packaging.requirements import Requirement
from packaging.version import Version
from packaging.utils import canonicalize_name
targets={"setuptools":"78.1.1","pdfkit":None}
rows=[]
for name,target in targets.items():
    try: installed=md.version(name)
    except md.PackageNotFoundError: installed=None
    consumers=[]
    for dist in md.distributions():
        for raw in dist.requires or []:
            req=Requirement(raw)
            if canonicalize_name(req.name)!=name:continue
            active=req.marker is None or req.marker.evaluate({"extra":""})
            consumers.append({"consumer":dist.metadata["Name"],"range":str(req.specifier),"active":active,"target_compatible":None if target is None else req.specifier.contains(Version(target),prereleases=True)})
    rows.append({"package":name,"installed":installed,"target":target,"consumers":consumers,"compatible":None if target is None else all(x["target_compatible"] for x in consumers if x["active"]),"scope":"PUBLISHER_APPLICATION_VENV_ONLY"})
report={"classification":"SCOPED_PUBLISHER_PYTHON_REMEDIATION_CONSTRAINTS","packages":rows,"pdfkit":"NO_FIXED_VERSION_REPORTED_REQUIRES_SUPPORTED_REPLACEMENT","release_authorized":False}
print(json.dumps(report))
