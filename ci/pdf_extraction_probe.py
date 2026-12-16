"""Test actual Poppler PDF extraction and strict parity on synthetic PDF files.
Not acceptance of any production renderer or ERPNext document template.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from verify_financial_pdf import compare, extract


def pdf_bytes(pages, width=595, height=842):
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>', b'', b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    kids = []
    for text in pages:
        page_id = len(objects) + 1
        stream_id = page_id + 1
        kids.append(f'{page_id} 0 R')
        objects.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] /Resources << /Font << /F1 3 0 R >> >> /Contents {stream_id} 0 R >>'.encode('ascii'))
        escaped = text.replace(chr(92), chr(92)*2).replace('(', chr(92)+'(').replace(')', chr(92)+')')
        stream = f'BT /F1 12 Tf 36 800 Td ({escaped}) Tj ET'.encode('ascii')
        objects.append(f'<< /Length {len(stream)} >>\nstream\n'.encode('ascii') + stream + b'\nendstream')
    objects[1] = ('<< /Type /Pages /Count '+str(len(kids))+' /Kids ['+' '.join(kids)+'] >>').encode('ascii')
    data = bytearray(b'%PDF-1.4\n')
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(f'{i} 0 obj\n'.encode('ascii')+obj+b'\nendobj\n')
    start = len(data)
    data.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode('ascii'))
    for offset in offsets[1:]:
        data.extend(f'{offset:010d} 00000 n \n'.encode('ascii'))
    data.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode('ascii'))
    return bytes(data)


def main():
    out = Path('pdf-evidence')
    out.mkdir(exist_ok=True)
    variants = {
        'reference': (['INVOICE TEST-01 USD 15.00', 'PAYMENT TEST-02 USD 15.00'], 595),
        'equal': (['INVOICE TEST-01 USD 15.00', 'PAYMENT TEST-02 USD 15.00'], 595),
        'amount_changed': (['INVOICE TEST-01 USD 15.01', 'PAYMENT TEST-02 USD 15.00'], 595),
        'page_missing': (['INVOICE TEST-01 USD 15.00'], 595),
        'page_order_changed': (['PAYMENT TEST-02 USD 15.00', 'INVOICE TEST-01 USD 15.00'], 595),
        'size_changed': (['INVOICE TEST-01 USD 15.00', 'PAYMENT TEST-02 USD 15.00'], 610),
    }
    expected = {'equal': [], 'amount_changed': ['page_1_text'], 'page_missing': ['page_count'], 'page_order_changed': ['page_1_text','page_2_text'], 'size_changed': ['page_1_size','page_2_size']}
    required = ['INVOICE TEST-01 USD 15.00','PAYMENT TEST-02 USD 15.00']
    manifest = {}
    for name, (pages, width) in variants.items():
        path = out / (name + '.pdf')
        path.write_bytes(pdf_bytes(pages,width))
        manifest[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    ref = extract(out/'reference.pdf')
    if ref['pages'] != variants['reference'][0] or ref['sizes'] != [(595.0,842.0)]*2:
        raise AssertionError('Actual PDF extraction disagrees with independent fixture oracle')
    result = {'classification':'ACTUAL_PDF_EXTRACTION_REGRESSION_ONLY','release_authorized':False,'production_renderer':'NOT_RUN','fixtures':manifest,'cases':{}}
    for name, failures in expected.items():
        report = compare(ref, extract(out/(name+'.pdf')), required)
        result['cases'][name] = report
        assert report['pass'] == (not failures), name
        assert set(failures).issubset(report['failures']), name
    # Both PDF generators can agree on the same incorrect value. Compare
    # actual extracted documents against independent fixture identifiers.
    oracle_cases = [
        ('larger_amount', 'USD 115.00', '15.00', False),
        ('negative_amount', 'USD -15.00', '15.00', False),
        ('accounting_negative', 'USD (15.00)', '15.00', False),
        ('excess_precision', 'USD 15.001', '15.00', False),
        ('grouped_amount', 'USD 1,015.00', '15.00', False),
        ('longer_invoice', 'Invoice ACC-SINV-00010', 'ACC-SINV-0001', False),
        ('suffixed_invoice', 'Invoice ACC-SINV-0001-extra', 'ACC-SINV-0001', False),
        ('exact_amount', 'Invoice ACC-SINV-0001 USD 15.00', '15.00', True),
    ]
    result['independent_oracle_cases'] = {}
    for name, actual, term, expected_pass in oracle_cases:
        path = out / ('oracle-' + name + '.pdf')
        path.write_bytes(pdf_bytes([actual]))
        manifest['oracle-' + name] = hashlib.sha256(path.read_bytes()).hexdigest()
        document = extract(path)
        assert document['pages'] == [actual], name
        report = compare(document, document, [term])
        assert report['pass'] == expected_pass, name
        assert set(report['failures']) == (set() if expected_pass else {'reference_required_term_1','candidate_required_term_1'}), name
        result['independent_oracle_cases'][name] = report
    (out/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
