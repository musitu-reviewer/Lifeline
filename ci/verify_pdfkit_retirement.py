"""Fail-closed package-evidence gate for PDFKit retirement; not a renderer test."""
import argparse
import json
import re
from pathlib import Path


def retirement_report(*, image_id, expected_image, python_inventory, trivy, syft, grype):
    def canon(name):
        return re.sub(r'[-_.]+', '-', name).lower()
    def names(rows, key):
        if not isinstance(rows, list):
            raise ValueError('Missing scanner records')
        return {canon(row[key]) for row in rows}
    installed = {canon(n) for n in python_inventory}
    results = trivy['Results']
    trivy_names = set().union(*(names(r.get('Packages', []), 'Name') for r in results))
    syft_names = names(syft['artifacts'], 'name')
    matches = grype['matches']
    ignored = grype.get('ignoredMatches', [])
    if not isinstance(matches, list) or not isinstance(ignored, list):
        raise ValueError('Invalid Grype records')
    grype_names = names([m['artifact'] for m in matches + ignored], 'name')
    trivy_findings = names([v for r in results for v in (r.get('Vulnerabilities') or [])], 'PkgName')
    inventories = {'installed': installed, 'trivy': trivy_names, 'syft_grype_input': syft_names}
    def versions(rows, name_key, version_key):
        return {(canon(r[name_key]), r[version_key]) for r in rows}
    expected_versions = {(canon(k), v) for k, v in python_inventory.items()}
    trivy_versions = versions([p for r in results if r.get('Type') == 'python-pkg' for p in r.get('Packages', [])], 'Name', 'Version')
    syft_versions = versions([p for p in syft['artifacts'] if p.get('type') == 'python'], 'name', 'version')
    missing_versions = {'trivy': sorted(expected_versions-trivy_versions), 'syft_grype_input': sorted(expected_versions-syft_versions)}
    positive_controls = {'frappe', 'plutoprint'}
    missing_controls = {k: sorted(positive_controls-v) for k, v in inventories.items()}
    presence = {k: bool({'pdfkit','python-pdfkit','python3-pdfkit'} & v) for k, v in {**inventories, 'trivy_findings': trivy_findings, 'grype_matches': grype_names}.items()}
    identity = isinstance(image_id, str) and bool(re.fullmatch(r'sha256:[a-f0-9]{64}', image_id)) and image_id == expected_image
    ignored_count = len(ignored) + sum(len(r.get('ModifiedFindings') or []) for r in results)
    passed = identity and not any(missing_controls.values()) and not any(presence.values()) and not any(missing_versions.values()) and ignored_count == 0
    return {'classification': 'SCOPED_PDFKIT_PACKAGE_EVIDENCE', 'image_id': image_id,
            'expected_image': expected_image, 'identity_match': identity,
            'missing_positive_controls': missing_controls, 'missing_installed_versions': missing_versions, 'pdfkit_presence': presence,
            'ignored_count': ignored_count, 'retired_from_package_evidence': passed,
            'native_renderer_acceptance': 'NOT_RUN', 'release_authorized': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scan_dir', type=Path)
    parser.add_argument('expected_image')
    args = parser.parse_args()
    root = args.scan_dir
    def load(name):
        return json.loads((root/name).read_text())
    report = retirement_report(image_id=(root/'image-id.txt').read_text().strip(),
        expected_image=args.expected_image, python_inventory=load('python-inventory.json'),
        trivy=load('trivy.json'), syft=load('syft.json'), grype=load('grype.json'))
    print(json.dumps(report, indent=2))
    return 0 if report['retired_from_package_evidence'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
