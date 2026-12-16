"""Reconcile exact preserved combined-image scanner metadata; no exclusions."""
import json,sys
from pathlib import Path
from collect_release_dossier import inventory
from review_patched_image_findings import main
root,out=map(Path,sys.argv[1:])
files=inventory(root)
for name in ('runtime-image/summary.json','runtime-image/trivy.json','runtime-image/syft.json','runtime-image/grype.json'):
    if name not in files:raise ValueError('Missing verified scanner input')
summary=json.loads((root/'runtime-image/summary.json').read_text())
if summary['severe_counts']!={'trivy':{'critical':10,'high':180},'grype':{'critical':13,'high':190}}:raise ValueError('Unexpected combined baseline')
main(root,out,source_run=49792819758,source_artifact=16996479327)
