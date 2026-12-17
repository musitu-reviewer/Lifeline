"""Read-only identity reconciliation for the owner-accepted Phase 1 residuals.

Not a release gate: exact-image signed package provenance, full coverage,
secret checks and independent review are separate mandatory preconditions.
"""
import json
import sys
from pathlib import Path

VERSION = '1:4.17.4-2ubuntu3.2'
CVE = 'CVE-2026-150246'
PACKAGES = {'passwd', 'login.defs'}

def _deb_version(p):
    v = p['Version']
    r = p.get('Release') or ''
    e = p.get('Epoch') or 0
    if r and not v.endswith('-' + r):
        v += '-' + r
    if e and ':' not in v:
        v = f'{e}:{v}'
    elif e and v.split(':', 1)[0] != str(e):
        raise ValueError('conflicting epoch')
    return v

def assess(trivy, syft, grype, inventory):
    report = {'classification': 'PHASE1_RESIDUAL_IDENTITY_REVIEW_ONLY', 'identity_match': False,
              'release_authorized': False, 'automated_gate_changed': False,
              'exception_needed': False, 'raw_counts': {}, 'matched_packages': {},
              'exact_image_signed_provenance': 'REQUIRED', 'independent_review': 'REQUIRED'}
    try:
        if not isinstance(trivy['Results'], list) or not trivy['Results'] or not isinstance(grype['matches'], list):
            raise ValueError('missing raw scanner results')
        trows = [(r, v) for r in trivy['Results'] for v in (r.get('Vulnerabilities') or [])]
        grows = grype['matches']
        ts = [v['Severity'].upper() for _, v in trows]
        gs = [m['vulnerability']['severity'].upper() for m in grows]
        report['raw_counts'] = {name: {s.lower(): rows.count(s) for s in ('CRITICAL', 'HIGH')} for name, rows in [('trivy', ts), ('grype', gs)]}
        report['exception_needed'] = any(x['high'] for x in report['raw_counts'].values())
        if trivy['Metadata']['OS'] != {'Family': 'ubuntu', 'Name': '26.04'}:
            # Allow unrelated OS metadata, but never an unknown family/version.
            o = trivy['Metadata']['OS']
            if o['Family'] != 'ubuntu' or str(o['Name']) != '26.04':
                raise ValueError('unexpected Trivy distro')
        if syft['distro']['id'] != 'ubuntu' or str(syft['distro']['versionID']) != '26.04':
            raise ValueError('unexpected Syft distro')
        if grype.get('ignoredMatches') or any(r.get('ModifiedFindings') for r in trivy['Results']):
            raise ValueError('suppressed findings')
        if any(x['critical'] for x in report['raw_counts'].values()):
            raise ValueError('critical finding present')
        if not report['exception_needed']:
            report['identity_match'] = True
            return report
        installed = [tuple(line.split('\t')) for line in inventory.splitlines()]
        for p in PACKAGES:
            rows = [(n, v, st) for n, v, st in installed if n.split(':', 1)[0] == p and st == 'installed']
            if len(rows) != 1 or rows[0][1] != VERSION:
                raise ValueError('exact installed package missing or ambiguous')
            if not any(a.get('Name') == p and a.get('SrcName') == 'shadow' and _deb_version(a) == VERSION for r in trivy['Results'] if r.get('Class') == 'os-pkgs' and r.get('Type') == 'ubuntu' for a in r.get('Packages') or []):
                raise ValueError('Trivy package source/version missing')
            if not any(a.get('name') == p and a.get('version') == VERSION and a.get('type') == 'deb' for a in syft['artifacts']):
                raise ValueError('Syft package/version missing')
        matched = {'trivy': [], 'grype': []}
        for r, v in trows:
            if v['Severity'].upper() != 'HIGH': continue
            p = v['PkgName']
            if r.get('Class') != 'os-pkgs' or r.get('Type') != 'ubuntu' or p not in PACKAGES or v['InstalledVersion'] != VERSION or v['VulnerabilityID'] != CVE:
                raise ValueError('unapproved Trivy finding')
            matched['trivy'].append(p)
        for m in grows:
            a, v = m['artifact'], m['vulnerability']
            if v['severity'].upper() != 'HIGH': continue
            p = a['name']
            if a['type'] != 'deb' or p not in PACKAGES or a['version'] != VERSION or v['id'] != CVE or v.get('namespace') != 'ubuntu:distro:ubuntu:26.04':
                raise ValueError('unapproved Grype finding')
            matched['grype'].append(p)
        for rows in matched.values():
            if len(rows) != len(set(rows)) or len(rows) > 2:
                raise ValueError('duplicate or excess findings')
        report['matched_packages'] = {k: sorted(v) for k, v in matched.items()}
        report['identity_match'] = True
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        report['reason'] = str(exc)
    return report

def main(root):
    load = lambda name: json.loads((root / name).read_text())
    report = assess(load('trivy.json'), load('syft.json'), load('grype.json'), (root / 'dpkg.tsv').read_text())
    print(json.dumps(report, indent=2))
    return 0 if report['identity_match'] else 1

if __name__ == '__main__':
    raise SystemExit(main(Path(sys.argv[1])))
