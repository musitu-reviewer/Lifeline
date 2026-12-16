"""Fail closed on absent actual installed-package coverage and severe P0 findings.
Scope: package metadata snapshot from the native Ubuntu probe, never a full image.
"""
import json
from pathlib import Path
import sys

FAMILIES = {'libxml2', 'util-linux'}

def load(path):
    return json.loads(path.read_text())

def normal_name(name):
    return name.split(':', 1)[0]

def trivy_debian_version(package):
    """Reassemble Trivy's upstream version, Debian revision and epoch."""
    version = package['Version']
    release = package.get('Release') or ''
    epoch = package.get('Epoch') or 0
    if not isinstance(version, str) or not version or not isinstance(release, str):
        raise ValueError('Malformed Trivy package version')
    if release and not version.endswith('-'+release):
        version += '-'+release
    if ':' in version:
        found, _ = version.split(':',1)
        if epoch and str(epoch) != found:
            raise ValueError('Conflicting Trivy Debian epoch')
    elif epoch:
        version = f'{epoch}:{version}'
    return version

def evaluate(inventory, trivy, syft, grype):
    installed = {}
    for line in inventory.splitlines():
        name, version, source, status = line.split('\t')
        if status == 'installed':
            key = (normal_name(name), version)
            if key in installed and installed[key] != source:
                raise ValueError('Conflicting native package inventory')
            installed[key] = source
    if not installed or not FAMILIES.issubset(set(installed.values())):
        raise ValueError('Required P0 family inventory absent')
    osmeta = trivy.get('Metadata', {}).get('OS', {})
    if osmeta.get('Family') != 'ubuntu' or str(osmeta.get('Name')) != '26.04':
        raise ValueError('Unexpected Trivy OS detection')
    distro = syft.get('distro', {})
    if distro.get('id') != 'ubuntu' or str(distro.get('versionID')) != '26.04':
        raise ValueError('Unexpected Syft OS detection')
    tv = set()
    findings = {'trivy': [], 'grype': []}
    for result in trivy.get('Results', []):
        if result.get('Class') != 'os-pkgs':
            continue
        for pkg in result.get('Packages', []):
            name = normal_name(pkg['Name'])
            tv.add((name, trivy_debian_version(pkg)))
        for item in result.get('Vulnerabilities', []):
            key = (normal_name(item['PkgName']), item['InstalledVersion'])
            if item.get('Severity', '').upper() in {'CRITICAL', 'HIGH'}:
                findings['trivy'].append({'id':item['VulnerabilityID'],'package':key[0],'version':key[1],'severity':item['Severity'],'source':installed.get(key,'UNMAPPED')})
    sy = {(normal_name(x['name']), x['version']) for x in syft.get('artifacts', []) if x.get('type') == 'deb'}
    if not isinstance(grype.get('matches'), list):
        raise ValueError('Missing actual Grype matches array')
    for match in grype['matches']:
        a, v = match['artifact'], match['vulnerability']
        if a.get('type') != 'deb' or v.get('severity','').upper() not in {'CRITICAL','HIGH'}:
            continue
        key = (normal_name(a['name']), a['version'])
        findings['grype'].append({'id':v['id'],'package':key[0],'version':key[1],'severity':v['severity'],'source':installed.get(key,'UNMAPPED')})
    missing = {'trivy': sorted(set(installed)-tv), 'syft_grype_input': sorted(set(installed)-sy)}
    severe_p0 = {name:[x for x in items if x['source'] in FAMILIES or x['source']=='UNMAPPED'] for name,items in findings.items()}
    ignored = len(grype.get('ignoredMatches') or [])
    if any(result.get('ModifiedFindings') for result in trivy.get('Results', [])):
        ignored += 1
    counts = {name:{'critical':sum(x['severity'].upper()=='CRITICAL' for x in items),'high':sum(x['severity'].upper()=='HIGH' for x in items)} for name,items in findings.items()}
    passed = not any(missing.values()) and not any(severe_p0.values()) and ignored == 0
    return {'classification':'SCOPED_UBUNTU_INSTALLED_PACKAGE_METADATA_DUAL_SCAN','installed_packages':len(installed),'missing':missing,'trivy_inventory_count':len(tv),'syft_inventory_count':len(sy),'severe_os_counts':counts,'p0_severe_findings':severe_p0,'ignored_records':ignored,'scope_pass':passed,'full_runtime_scan':'NOT_RUN','secret_scan':'NOT_RUN','legacy_pam_mount_lastlog':'NOT_RUN','release_authorized':False}

def main():
    out=Path(sys.argv[1])
    report=evaluate((out/'dpkg-inventory.tsv').read_text(),load(out/'trivy-p0.json'),load(out/'syft-p0.json'),load(out/'grype-p0.json'))
    functions=load(out/'native-system'/'report.json')
    required=('filesystem_metadata_uuid','filesystem_consistency','pam_correct_password','pam_wrong_password_rejected','account_transition','mount_namespace')
    functions_pass=all(functions.get(name)=='PASS' for name in required) and functions.get('lastlog2_equivalence')=='PASS_PAM_SESSION_AND_LIBRARY_READ_WRITE'
    report['native_functions']=functions
    report['native_functions_pass']=functions_pass
    report['legacy_pam_mount_lastlog']='PASS_SCOPED' if functions_pass else 'FAIL'
    report['scope_pass']=report['scope_pass'] and functions_pass
    (out/'p0-dual-scan-summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
    raise SystemExit(0 if report['scope_pass'] else 1)
if __name__ == '__main__':
    main()
