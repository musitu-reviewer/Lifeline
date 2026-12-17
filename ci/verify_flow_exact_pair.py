"""Bind scoped tool-free Flow evidence to the exact scanned image pair."""
import json
import pathlib
import re


def check(identity, report, app, model):
    def require(ok, message):
        if not ok:
            raise ValueError(message)
    require(all(isinstance(v,str) and re.fullmatch(r'sha256:[a-f0-9]{64}',v) for v in (app,model)) and app!=model,'Invalid image identities')
    require(identity.get('classification')=='SCOPED_EXACT_IMAGE_PAIR_FLOW_NOT_RELEASE' and identity.get('app_image_id')==app and identity.get('model_image_id')==model and identity.get('app_network')==identity.get('model_network')=='none' and identity.get('runtime_packages_reinstalled') is False and identity.get('release_authorized') is False,'Exact pair admission differs')
    require(report.get('classification')=='SCOPED_FLOW_DAEMON_TENANT_SESSION_NOT_RELEASE' and report.get('model_mode')=='local' and all(report.get(k)=='PASS' for k in ('actual_model_execution','daemon','two_tenant_partition','restart_session_persistence','post_restart_turn','tenant_delete_isolation')),'Actual local Flow execution incomplete')
    require(report.get('wrong_token_denied') is True and report.get('anonymous_denied') is True and report.get('external_network') is False and all(type(report.get(k)) is int and report[k]==0 for k in ('tools_enabled','tools_executed','financial_mutations')),'Flow restricted fixture boundary differs')
    require(all(report.get(k)=='NOT_RUN' for k in ('native_frappe_site_integration','exact_final_app_image','model_sidecar_security')) and report.get('release_authorized') is False,'Scope overstated')
    return report


def read_pair(root, app, model):
    root=pathlib.Path(root)
    return check(json.loads((root/'flow-exact-pair.json').read_text()),json.loads((root/'flow-session-report.json').read_text()),app,model)
