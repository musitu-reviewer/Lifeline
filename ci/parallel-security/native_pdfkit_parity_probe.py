"""Compare real publisher PDFKit/wkhtmltopdf with the offline financial candidate.

Synthetic HTML only; no site, customer data, application migration, or release.
Do not mistake this renderer parity test for native print-format acceptance.
"""
import hashlib
import importlib.metadata as md
import io
import json
import pathlib
import subprocess
import sys

import pdfkit
from pypdf import PdfReader
from financial_pdf_candidate import render_financial_html

OUT=pathlib.Path(sys.argv[1])
assert OUT.is_dir()
assert md.version("frappe")=="16.65.0" and md.version("erpnext")=="16.63.0"
assert md.version("pdfkit")=="1.0.0" and md.version("weasyprint")=="70.0"
wk=subprocess.check_output(["wkhtmltopdf","--version"],text=True,timeout=15).strip()
# Import the publisher's actual Frappe PDF module. Its PDFKit subclass disables
# HTML meta tag option extraction. This test uses that class, not a fake module.
from frappe.utils import pdf as native
assert pdfkit.PDFKit is native.FrappePDFKit
CASES={
    "invoice":("INVOICE INV-001","Room charge USD 15.00","Balance USD 15.00"),
    "receipt":("RECEIPT PAY-001","Cash payment USD 15.00","Balance USD 0.00"),
    "folio":("GUEST FOLIO STAY-001","Room charge USD 15.00","Cash paid USD 10.00","Balance USD 5.00"),
    "statement":("FINANCIAL STATEMENT GL-001","Debit USD 15.00","Credit USD 15.00"),
}
def html(lines):
    return ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            '<style>html,body{margin:0;padding:0}body{font-family:"DejaVu Sans",sans-serif;font-size:12pt;line-height:1.3}p{margin:0 0 8pt}.next{page-break-before:always;break-before:page}</style></head><body>'
            +"".join("<p>"+line+"</p>" for line in lines)+"</body></html>")
def render(source):
    opts={"page-size":"A4","orientation":"Portrait","margin-top":"15mm",
          "margin-bottom":"15mm","margin-left":"15mm","margin-right":"15mm",
          "encoding":"UTF-8","disable-javascript":"","disable-local-file-access":"",
          "disable-smart-shrinking":"","print-media-type":"","quiet":""}
    return pdfkit.from_string(source,options=opts),render_financial_html(source)
def write_case(name,source,expected_pages):
    old,new=render(source)
    docs={}
    for label,data in (("publisher",old),("candidate",new)):
        p=OUT/(name+"-"+label+".pdf")
        assert isinstance(data,bytes) and data.startswith(b"%PDF-") and len(data)<10*1024*1024
        r=PdfReader(io.BytesIO(data),strict=True)
        assert len(r.pages)==len(expected_pages)
        for page,terms in zip(r.pages,expected_pages):
            text=" ".join(page.extract_text().split())
            assert all(term in text for term in terms),(name,label)
            assert abs(float(page.mediabox.width)-595.28)<3 and abs(float(page.mediabox.height)-841.89)<3
        p.write_bytes(data)
        docs[label]={"sha256":hashlib.sha256(data).hexdigest(),"pages":len(r.pages)}
    return {"expected_pages":expected_pages,"outputs":docs}
rows={n:write_case(n,html(lines),[list(lines)]) for n,lines in CASES.items()}
first="INVOICE PAGE ONE USD 15.00"
second="INVOICE PAGE TWO USD 5.00"
rows["pagination"]=write_case("pagination",html([first]).replace("</body>",'<p class="next">'+second+"</p></body>"),[[first],[second]])
report={"classification":"ACTUAL_PINNED_PUBLISHER_LEGACY_RENDERER_COMPARISON",
        "publisher_versions":{n:md.version(n) for n in ("frappe","erpnext","pdfkit","weasyprint","pypdf")},
        "wkhtmltopdf_version":wk,"frappe_pdfkit_override":"PASS","documents":rows,
        "native_site":"NOT_RUN","native_print_templates":"NOT_RUN","release_authorized":False}
(OUT/"renderer-probe.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report))
