"""Actual financial candidate render, readback, and resource-policy qualification.

All fixtures are synthetic. No native Frappe installation or PDFKit baseline
is claimed by this test.
"""
from __future__ import annotations
import io
import json
import pathlib
import subprocess
import sys

from PIL import Image
from pypdf import PdfReader, PdfWriter
from weasyprint import __version__ as renderer_version

from financial_pdf_candidate import ResourceDenied, render_financial_html

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from verify_financial_pdf import compare, extract

out = pathlib.Path(sys.argv[1]).resolve()
out.mkdir(exist_ok=True)
assert renderer_version == "70.0"
cases = {
    "invoice": ("INVOICE INV-001", "Room charge USD 15.00", "Balance USD 15.00"),
    "receipt": ("RECEIPT PAY-001", "Cash payment USD 15.00", "Balance USD 0.00"),
    "folio": ("GUEST FOLIO STAY-001", "Room charge USD 15.00", "Cash paid USD 10.00", "Balance USD 5.00"),
    "statement": ("FINANCIAL STATEMENT GL-001", "Debit USD 15.00", "Credit USD 15.00"),
}
report = {"classification":"SCOPED_ACTUAL_WEASYPRINT_FINANCIAL_RENDERER",
          "renderer_version": renderer_version, "documents": {},
          "native_frappe_contract":"NOT_RUN", "pdfkit_visual_parity":"NOT_RUN",
          "release_authorized":False}

def html_for(lines):
    return '<!doctype html><html lang="en"><head><meta charset="utf-8"><style>body{font-family:DejaVu Sans;font-size:12pt}p{margin:0 0 8pt} .next{break-before:page}</style></head><body>' + "".join(f"<p>{line}</p>" for line in lines) + "</body></html>"

def inspect_pdf(name, raw, terms, count=1):
    p = out / (name+".pdf")
    p.write_bytes(raw)
    d = extract(p)
    assert len(d["pages"]) == count
    assert all(abs(w-595.28)<1 and abs(h-841.89)<1 for w,h in d["sizes"])
    # Expected content is independent of renderer extraction.
    assert all(term in "\n".join(d["pages"]) for term in terms)
    fonts = subprocess.check_output(["pdffonts",str(p)],text=True,timeout=30)
    # Poppler preserves the actual font PostScript spelling (DejaVu-Sans).
    # Read the emb/sub/uni fields from the right rather than matching any "yes".
    rows=[line.split() for line in fonts.splitlines()[2:] if line.strip()]
    assert rows and all(len(row)>=8 and row[-5]=="yes" and row[-3]=="yes" for row in rows), fonts
    assert any("DejaVuSans" in row[0].replace("-","") for row in rows), fonts
    # Render to an image and confirm the actual output is neither blank nor clipped
    # to the paper edge. This is a bounded raster check, not visual parity approval.
    prefix = out / (name+"-raster")
    subprocess.run(["pdftoppm","-f","1","-l","1","-r","72","-png","-singlefile",str(p),str(prefix)],check=True,timeout=30)
    with Image.open(str(prefix)+".png") as page:
        gray=page.convert("L")
        bounds=gray.point(lambda p:255 if p<180 else 0).getbbox()
        assert bounds and 5<bounds[0]<bounds[2]<page.width-5 and 5<bounds[1]<bounds[3]<page.height-5
    report["documents"][name]={"sha256":d["sha256"],"pages":count,"expected_terms":list(terms),"font_embedding":"PASS","bounded_raster":"PASS"}
    return d

for name,lines in cases.items():
    raw=render_financial_html(html_for(lines))
    d=inspect_pdf(name,raw,lines)
    # Independent expected page text and dimensions, not a self-comparison.
    ref={"pages":[" ".join(lines)],"sizes":[(595.28,841.89)]}
    assert compare(ref,d,list(lines))["pass"]

multi=html_for(["INVOICE PAGE ONE USD 15.00"]).replace("</body>",'<p class="next">INVOICE PAGE TWO USD 5.00</p></body>')
raw=render_financial_html(multi,header_html="<p>REDSUN SYNTHETIC HEADER</p>",footer_html="<p>SYNTHETIC FOOTER</p>",margins=("25mm","15mm","25mm","15mm"))
d=inspect_pdf("pagination",raw,["INVOICE PAGE ONE USD 15.00","INVOICE PAGE TWO USD 5.00"],2)
assert "INVOICE PAGE ONE USD 15.00" in d["pages"][0] and "INVOICE PAGE TWO USD 5.00" in d["pages"][1]
assert all("REDSUN SYNTHETIC HEADER" in p and "SYNTHETIC FOOTER" in p for p in d["pages"])
report["headers_footers"]="PASS"
# Merge two independently rendered docs and verify counts/content via pypdf.
writer=PdfWriter()
assert render_financial_html(html_for(cases["invoice"]),output=writer) is writer
assert render_financial_html(html_for(cases["receipt"]),output=writer) is writer
buf=io.BytesIO();writer.write(buf)
r=PdfReader(io.BytesIO(buf.getvalue()))
assert len(r.pages)==2 and "INV-001" in r.pages[0].extract_text() and "PAY-001" in r.pages[1].extract_text()
report["writer_append"]="PASS"
password="synthetic-test-password"
r=PdfReader(io.BytesIO(render_financial_html(html_for(cases["folio"]),password=password)))
assert r.is_encrypted and not r.decrypt("different-password") and r.decrypt(password)
assert "STAY-001" in r.pages[0].extract_text()
report["password_encryption"]="PASS"
# A benign explicit CSS resource is allowed only when supplied as bytes.
r=render_financial_html('<html><head><link rel="stylesheet" href="/print.css"></head><body><p>APPROVED RESOURCE</p></body></html>',assets={"https://lifeline.invalid/print.css":("text/css",b"p { font-family: DejaVu Sans; }")})
assert "APPROVED RESOURCE" in PdfReader(io.BytesIO(r)).pages[0].extract_text()
for url in ("file:///nonexistent/lifeline-fixture.png","https://example.invalid/lifeline-fixture.png","https://lifeline.invalid/not-approved.png"):
    try: render_financial_html(f'<html><body><img src="{url}"><p>TEST</p></body></html>')
    except ResourceDenied: pass
    else: raise AssertionError("Unapproved resource not rejected")
for opts in ({"page_size":"Unknown"},{"orientation":"unknown"},{"margins":("invalid","15mm","15mm","15mm")},{"password":""}):
    try:render_financial_html(html_for(cases["invoice"]),**opts)
    except ValueError:pass
    else:raise AssertionError("Invalid options accepted")
report["resource_policy"]="PASS"
report["unsupported_options_rejected"]=True
(out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report))
