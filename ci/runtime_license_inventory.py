"""Inventory license declarations in a preserved synthetic-runtime SBOM.

Scanner metadata is not legal approval. Missing or custom declarations stay open.
No artifacts other than the metadata report are redistributed by this workflow.
"""
import json,re,sys
from collections import Counter
from pathlib import Path
from collect_release_dossier import inventory

def require(v,m):
    if not v:raise ValueError(m)

def classify(artifact):
    values=set()
    for license in artifact.get("licenses") or []:
        if isinstance(license,str):
            if license.strip():values.add(license.strip())
        elif isinstance(license,dict):
            v=license.get("spdxExpression") or license.get("value")
            if isinstance(v,str) and v.strip():values.add(v.strip())
    declared=sorted(values)
    if not declared or any(v.upper() in ("NONE","NOASSERTION","UNKNOWN","UNLICENSED") for v in declared):
        status="DECLARATION_MISSING_OR_INCOMPLETE"
    elif any(re.search(r"(?i)(AGPL|GPL|LGPL|MPL-|EPL-|CDDL|OSL-|SSPL|EUPL|RPL|CECILL|CPAL)",v) for v in declared):
        status="RECIPROCAL_TERMS_REVIEW_REQUIRED"
    elif all(re.fullmatch(r"(?:MIT|ISC|Apache-2\.0|BSD-[234]-Clause|0BSD|Zlib|Unlicense|CC0-1\.0|Python-2\.0|PSF-2\.0)(?:\s+(?:OR|AND)\s+(?:MIT|ISC|Apache-2\.0|BSD-[234]-Clause|0BSD|Zlib|Unlicense|CC0-1\.0|Python-2\.0|PSF-2\.0))*",v) for v in declared):
        status="COMMON_PERMISSIVE_DECLARATION_NOTICE_REVIEW_REQUIRED"
    else:status="OTHER_OR_CUSTOM_TERMS_REVIEW_REQUIRED"
    return declared,status

def summarize(sbom):
    artifacts=sbom.get("artifacts")
    require(isinstance(artifacts,list) and artifacts,"Missing scanner package inventory")
    packages=[]
    for a in artifacts:
        require(isinstance(a,dict) and all(isinstance(a.get(k),str) and a[k] for k in ("name","version","type")),"Incomplete scanner package metadata")
        licenses,status=classify(a)
        packages.append({"name":a["name"],"version":a["version"],"ecosystem":a["type"],"declared_licenses":licenses,"review_status":status})
    packages.sort(key=lambda x:(x["ecosystem"],x["name"],x["version"],x["declared_licenses"]))
    return {"classification":"SCOPED_SBOM_LICENSE_INVENTORY_NOT_LEGAL_APPROVAL","package_records":len(packages),"review_counts":dict(sorted(Counter(x["review_status"] for x in packages).items())),"ecosystem_counts":dict(sorted(Counter(x["ecosystem"] for x in packages).items())),"packages":packages,"source_license_text_review":"NOT_RUN","redistribution_approved":False,"model_and_voice_terms_review":"NOT_RUN","final_image_requalification":"REQUIRED","release_authorized":False}

if __name__=="__main__":
    root=Path(sys.argv[1]);files=inventory(root)
    require("runtime-image/syft.json" in files,"SBOM missing from verified manifest")
    data=summarize(json.loads((root/"runtime-image/syft.json").read_text()))
    data.update(source_run=49785449942,source_artifact=16994066300,source_sbom_sha256=files["runtime-image/syft.json"],verified_evidence_files=len(files))
    Path(sys.argv[2]).write_text(json.dumps(data,indent=2)+"\n")
    print(json.dumps({k:v for k,v in data.items() if k!="packages"},sort_keys=True))
