"""Bind application and model license declarations to verified same-image evidence.

This inventories declarations, not redistribution rights. Model weights and the
native model server require their own source-license and notice review.
"""
import json,pathlib,re,sys
from collect_release_dossier import inventory,read,require
from runtime_license_inventory import summarize


def review_queue(application, model_sidecar):
    """Group review work by exact reported identity, without erasing occurrences."""
    grouped={}
    for scope, report in (("application",application),("model_sidecar",model_sidecar)):
        for row in report["packages"]:
            key=(row["ecosystem"],row["name"],row["version"])
            group=grouped.setdefault(key,{"records_by_image":{},"variants":{}})
            group["records_by_image"][scope]=group["records_by_image"].get(scope,0)+1
            variant_key=(tuple(row["declared_licenses"]),row["review_status"])
            variant=group["variants"].setdefault(variant_key,{"records":0,"records_by_image":{}})
            variant["records"]+=1
            variant["records_by_image"][scope]=variant["records_by_image"].get(scope,0)+1
    groups=[]
    for (ecosystem,name,version),group in sorted(grouped.items()):
        variants=[{"declared_licenses":list(licenses),"review_status":status,**value}
                  for (licenses,status),value in sorted(group["variants"].items())]
        disagreement=len({tuple(v["declared_licenses"]) for v in variants})>1
        statuses={v["review_status"] for v in variants}
        if disagreement or "DECLARATION_MISSING_OR_INCOMPLETE" in statuses:
            priority="MISSING_OR_CONFLICTING_DECLARATIONS"
        elif statuses=={"COMMON_PERMISSIVE_DECLARATION_NOTICE_REVIEW_REQUIRED"}:
            priority="NOTICE_REVIEW_REQUIRED"
        else:
            priority="TERMS_REVIEW_REQUIRED"
        groups.append({"ecosystem":ecosystem,"name":name,"version":version,
                       "records_by_image":group["records_by_image"],
                       "variants":variants,"declaration_disagreement":disagreement,
                       "priority":priority,"source_license_text_review":"NOT_RUN"})
    counts={}
    for group in groups:
        counts[group["priority"]]=counts.get(group["priority"],0)+1
    total=sum(sum(g["records_by_image"].values()) for g in groups)
    require(total==application["package_records"]+model_sidecar["package_records"],
            "Review queue lost package occurrences")
    return {"total_records":total,"unique_review_groups":len(groups),
            "priority_counts":dict(sorted(counts.items())),"groups":groups,
            "identity_scope":"REPORTED_ECOSYSTEM_NAME_VERSION_NOT_PROOF_OF_BYTE_EQUIVALENCE",
            "redistribution_approved":False}


def review_pair(root,app_image,model_image):
    root=pathlib.Path(root)
    require(all(re.fullmatch(r"sha256:[0-9a-f]{64}",v) for v in (app_image,model_image)) and app_image!=model_image,"Invalid runtime identities")
    files=inventory(root)
    model_dir="native-tari/model-runtime/"
    required=("runtime-image/image-id.txt","runtime-image/syft.json","native-tari/image-identity.json",model_dir+"image-id.txt",model_dir+"report.json",model_dir+"syft.json")
    require(all(p in files for p in required),"Incomplete paired runtime evidence")
    gateway=read(root,"native-tari/image-identity.json")
    model=read(root,model_dir+"report.json")
    require((root/required[0]).read_text().strip()==gateway.get("app_image_id")==app_image,"Application image identity differs")
    require((root/(model_dir+"image-id.txt")).read_text().strip()==gateway.get("model_sidecar_image_id")==model.get("image_id")==model_image,"Model image identity differs")
    require(all(isinstance(model.get(k),str) and re.fullmatch(r"[0-9a-f]{64}",model[k]) for k in ("model_sha256","server_sha256")),"Missing model payload identity")
    def describe(path,image):
        return {**summarize(read(root,path)),"source_sbom_sha256":files[path],"image_id":image}
    application=describe(required[1],app_image)
    model_sidecar=describe(model_dir+"syft.json",model_image)
    return {"classification":"SCOPED_PAIRED_RUNTIME_LICENSE_INVENTORY_NOT_LEGAL_APPROVAL",
            "application":application,"model_sidecar":model_sidecar,
            "review_queue":review_queue(application,model_sidecar),
            "model_payload_sha256":model["model_sha256"],"model_server_sha256":model["server_sha256"],
            "source_license_text_review":"NOT_RUN","model_and_voice_terms_review":"NOT_RUN",
            "redistribution_approved":False,"release_authorized":False}

if __name__=="__main__":
    root,app,model,target=sys.argv[1:]
    result=review_pair(pathlib.Path(root),app,model)
    pathlib.Path(target).write_text(json.dumps(result,indent=2)+"\n")
