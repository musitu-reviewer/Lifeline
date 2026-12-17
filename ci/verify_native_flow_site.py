"""Verify exact-image native authenticated Flow evidence independently."""
import json
import pathlib
import re
import sys
from collect_release_dossier import require,read

def check(identity,report,app,model):
    require(all(isinstance(x,str) and re.fullmatch(r'sha256:[0-9a-f]{64}',x) for x in (app,model)) and app!=model,'Exact app and model identities required')
    require(identity.get('classification')=='SCOPED_EXACT_PAIR_NATIVE_FLOW_NOT_RELEASE' and identity.get('app_image_id')==app and identity.get('model_image_id')==model and identity.get('app_network')==identity.get('model_network')=='none' and identity.get('runtime_packages_reinstalled') is False and identity.get('release_authorized') is False,'Native Flow pair identity differs')
    require(report.get('classification')=='SCOPED_NATIVE_FRAPPE_FLOW_SITE_QUALIFICATION_NOT_RELEASE' and report.get('release_authorized') is False,'Unexpected native Flow scope')
    keys=('native_http_authentication','server_authoritative_tenants','two_native_sites','native_lifeline_site','peer_frappe_erpnext_site','actual_local_model','native_session_owner','restart_session_persistence','post_restart_turn','tenant_delete_isolation')
    require(all(report.get(k)=='PASS' for k in keys),'Native Flow acceptance incomplete')
    require(all(report.get(k) is True for k in ('anonymous_denied','wrong_site_credential_denied','same_site_other_user_denied','cross_site_session_denied')),'Native Flow denial acceptance incomplete')
    require(all(type(report.get(k)) is int and report[k]==0 for k in ('tools_enabled','tools_executed','financial_mutations')) and report.get('external_network') is False,'Native Flow safety acceptance incomplete')
    require(report.get('financial_fixture')=='COMMITTED_NATIVE_PAYMENT' and isinstance(report.get('financial_snapshot_before_sha256'),str) and re.fullmatch(r'[0-9a-f]{64}',report['financial_snapshot_before_sha256']) and report.get('financial_snapshot_after_sha256')==report['financial_snapshot_before_sha256'],'Committed financial value reconciliation missing or changed')
    require(report.get('scheduler_integration')=='NOT_RUN','Unexpected native Flow scheduler scope')
    return report

def read_pair(root,app,model):
    root=pathlib.Path(root)
    return check(read(root,'native-flow-identity.json','SCOPED_EXACT_PAIR_NATIVE_FLOW_NOT_RELEASE'),read(root,'native-flow/native-flow-site.json','SCOPED_NATIVE_FRAPPE_FLOW_SITE_QUALIFICATION_NOT_RELEASE'),app,model)

if __name__=='__main__':
    if len(sys.argv)!=4:raise SystemExit('Expected evidence directory and exact image IDs')
    print(json.dumps(read_pair(*sys.argv[1:]),sort_keys=True))
