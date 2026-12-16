"""Strict financial renderer parity: actual PDF text per page and page dimensions.
This is one scoped regression gate, not visual, encryption, or renderer-security approval.
"""
import argparse
import hashlib
import json
import math
import pathlib
import re
import subprocess
import unicodedata

PAGE_TOLERANCE_PT=3.0
MAX_PAGES=100


def text_norm(value):
    return ' '.join(unicodedata.normalize('NFC',value).split())


def extract(path):
    path=pathlib.Path(path).resolve()
    if not path.is_file() or path.stat().st_size>50*1024*1024: raise ValueError('Bounded actual PDF required')
    info=subprocess.check_output(['pdfinfo',str(path)],text=True,timeout=30)
    match=re.search(r'^Pages:\s+(\d+)\s*$',info,re.M)
    if not match or not 1<=int(match[1])<=MAX_PAGES: raise ValueError('Invalid PDF page count')
    count=int(match[1]);sizes=[];pages=[]
    for i in range(1,count+1):
        meta=subprocess.check_output(['pdfinfo','-f',str(i),'-l',str(i),str(path)],text=True,timeout=30)
        m=re.search(r'^Page(?:\s+\d+)?\s+size:\s+([0-9.]+)\s+x\s+([0-9.]+)\s+pts',meta,re.M)
        if not m: raise ValueError(f'Missing page size {i}')
        sizes.append((float(m[1]),float(m[2])))
        raw=subprocess.check_output(['pdftotext','-f',str(i),'-l',str(i),'-layout','-enc','UTF-8',str(path),'-'],timeout=30).decode('utf-8','strict')
        pages.append(text_norm(raw))
    return {'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'sizes':sizes,'pages':pages}


def compare(reference,candidate,required):
    if not isinstance(required,list) or not required or any(not isinstance(t,str) or not text_norm(t) for t in required):
        raise ValueError('Independent financial identifiers and amounts required')
    for doc in (reference,candidate):
        if not 1<=len(doc['pages'])==len(doc['sizes'])<=MAX_PAGES or not any(doc['pages']):
            raise ValueError('Invalid or text-empty document')
        for size in doc['sizes']:
            if len(size)!=2 or any(not math.isfinite(v) or v<=0 for v in size): raise ValueError('Invalid PDF dimensions')
    failures=[]
    if len(reference['pages'])!=len(candidate['pages']): failures.append('page_count')
    for i,(left,right) in enumerate(zip(reference['pages'],candidate['pages']),1):
        if text_norm(left)!=text_norm(right): failures.append(f'page_{i}_text')
    for i,(left,right) in enumerate(zip(reference['sizes'],candidate['sizes']),1):
        if any(abs(a-b)>PAGE_TOLERANCE_PT for a,b in zip(left,right)): failures.append(f'page_{i}_size')
    for label,doc in (('reference',reference),('candidate',candidate)):
        # Require whole whitespace-delimited phrases on one actual page.
        # Equal but wrong amounts (115.00, -15.00) and longer invoice IDs
        # must not satisfy the independent oracle by substring alone.
        pages=[text_norm(x) for x in doc['pages']]
        for i,term in enumerate(required,1):
            pattern=r'(?<!\S)'+re.escape(text_norm(term))+r'(?!\S)'
            if not any(re.search(pattern,page) for page in pages):
                failures.append(f'{label}_required_term_{i}')
    return {'classification':'FINANCIAL_PDF_TEXT_PAGINATION_SCOPE','reference_sha256':reference.get('sha256'),'candidate_sha256':candidate.get('sha256'),
            'reference_pages':len(reference['pages']),'candidate_pages':len(candidate['pages']),'failures':failures,'pass':not failures,
            'visual_layout':'NOT_RUN','renderer_security':'NOT_RUN','release_authorized':False}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('reference',type=pathlib.Path);p.add_argument('candidate',type=pathlib.Path);p.add_argument('--required',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
    report=compare(extract(a.reference),extract(a.candidate),json.loads(a.required.read_text()));a.output.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report));raise SystemExit(0 if report['pass'] else 1)

if __name__=='__main__':main()
