"""Actual synthetic native ERPNext print-template qualification using publisher's alternative renderer.

No runtime package removal, no production document, no renderer fallback admission.
"""
import argparse,base64,hashlib,io,json,os,pathlib,re,mimetypes,threading
from contextlib import contextmanager, chdir
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import unquote,urlsplit
from github_qualification_context import native_runtime
from native_durability import SITE,COMPANY,ACTOR,count,verify

def require(ok,msg):
    if not ok:raise ValueError(msg)
@contextmanager
def native_asset_layout(sites):
    # The alternate renderer reads bench/sites/assets from disk, unlike
    # the legacy renderer. Bind only the pinned publisher public asset tree
    # in this disposable fixture and restore the original path on exit.
    bench=sites.parent.resolve()
    native=sites/"assets"
    candidates=[p.resolve() for p in (bench/"assets",native) if (p/"assets.json").is_file()]
    require(candidates and all(p.is_relative_to(bench) for p in candidates),"Invalid publisher asset roots")
    source=candidates[0]
    if native.resolve()==source:
        yield source
        return
    saved=sites/".renderer-original-assets"
    require(not saved.exists() and not saved.is_symlink(),"Unexpected prior fixture asset backup")
    had_native=native.exists() or native.is_symlink()
    if had_native:native.rename(saved)
    try:
        native.symlink_to(source,target_is_directory=True)
        require(native.resolve()==source,"Native asset binding failed")
        yield source
    finally:
        if native.is_symlink():native.unlink()
        if had_native:saved.rename(native)

@contextmanager
def native_print_workdir(sites):
    """Match the native Frappe web worker's sites-root relative asset lookup."""
    sites=pathlib.Path(sites).resolve(strict=True)
    with native_asset_layout(sites) as assets, chdir(sites):
        require(pathlib.Path("assets/assets.json").resolve(strict=True)==(assets/"assets.json").resolve(strict=True),"Native relative asset manifest differs")
        yield assets

def asset_server(sites):
    # Legacy renderer needs a reachable native asset origin. Serve only the
    # synthetic bench's public assets over loopback, never a site or DB file.
    bench=sites.parent.resolve()
    # The pinned publisher can keep its compiled bundles in bench/assets
    # rather than sites/assets. Use the same manifest-bound discovery as
    # recover_publisher_node.py, and admit only the actual public asset roots.
    candidates=[p.resolve() for p in (bench/"assets",sites/"assets") if (p/"assets.json").is_file()]
    require(candidates and all(p.is_relative_to(bench) for p in candidates),"Missing or invalid publisher asset root")
    assets=candidates[0]
    manifest=json.loads((assets/"assets.json").read_text())
    for name in ("print_format.bundle.css","print.bundle.css","print.bundle.js"):
        url=manifest.get(name)
        require(isinstance(url,str) and url.startswith("/assets/"),"Missing native print bundle declaration")
        target=(assets/url.removeprefix("/assets/")).resolve()
        require(target.is_relative_to(bench) and target.is_file(),"Missing exact publisher print bundle: "+name)
    public=[assets]+[(bench/"apps"/app/app/"public").resolve() for app in ("frappe","erpnext","lifeline_hospitality")]
    missing=[]
    served=[]
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            u=urlsplit(self.path);raw=unquote(u.path)
            if u.scheme or u.netloc or not raw.startswith("/assets/") or "\\" in raw or "\x00" in raw:
                self.send_error(404);return
            rel=pathlib.PurePosixPath(raw.removeprefix("/assets/"))
            if not rel.parts or rel.is_absolute() or ".." in rel.parts:
                self.send_error(404);return
            p=(assets/rel).resolve()
            if not p.is_file() or not any(p.is_relative_to(r) for r in public) or p.stat().st_size>16*1024*1024:
                missing.append({'asset':str(rel),'exists':p.is_file(),'within_public_root':any(p.is_relative_to(r) for r in public)})
                self.send_error(404);return
            data=p.read_bytes()
            served.append(str(rel))
            self.send_response(200)
            self.send_header("Content-Type",mimetypes.guess_type(p.name)[0] or "application/octet-stream")
            self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
        def log_message(self,*args):
            pass
    server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    return server,worker,missing,served
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--sites-path",type=pathlib.Path,required=True)
    p.add_argument("--state",type=pathlib.Path,required=True)
    p.add_argument("--out",type=pathlib.Path,required=True)
    args=p.parse_args()
    require(os.environ.get("GITHUB_WORKFLOW")=="Hospitality V4 native financial renderer migration trial" and os.environ.get("GITHUB_REPOSITORY_ID")=="1498891738","Exact disposable qualification workflow required")
    require(os.getuid()!=0 and os.getgid()!=0,"Restricted application identity required")
    require(args.sites_path.resolve()==pathlib.Path(native_runtime(os.environ))/"sites","Unexpected runtime")
    require(args.state.parent.name=="durable" and args.state.parent.parent.name.startswith("lifeline-native."),"Unexpected fixture state")
    require(args.out.parent==args.state.parent and args.out.name=="renderer-output","Unexpected evidence location")
    cfg=json.loads((args.sites_path/SITE/"site_config.json").read_text())
    require(cfg.get("lifeline_synthetic_demo")==1 and cfg.get("db_host")=="127.0.0.1" and int(cfg.get("db_port",0))==13306,"Synthetic local site required")
    import frappe
    from pypdf import PdfReader
    import pdfkit
    frappe.init(site=SITE,sites_path=str(args.sites_path));frappe.connect();frappe.set_user("Administrator")
    layout=native_asset_layout(args.sites_path)
    assets=layout.__enter__()
    server=worker=None
    missing=[];served=[]
    try:
        server,worker,missing,served=asset_server(args.sites_path)
        frappe.local.conf.host_name=f"http://127.0.0.1:{server.server_port}"
        require(frappe.db.count("Company")==1 and frappe.db.exists("Company",COMPANY),"Synthetic company required")
        from lifeline_hospitality import api
        api._gate()
        state=json.loads(args.state.read_text())
        before=count(frappe); ledger=verify(frappe,state)
        from frappe.utils import pdf
        from frappe.utils.pdf_generator import pluto
        from importlib.metadata import version
        docs={"invoice":("Sales Invoice",state["invoice"]["invoice_id"]),"payment":("Payment Entry",state["payment"]["payment_id"])}
        require(not pluto.plutoprint_blockers(),"Publisher native alternative renderer unavailable")
        # Fail explicitly on any legacy or browser fallback. This is test
        # instrumentation, not a production monkeypatch or scanner exclusion.
        old_pdfkit=pdfkit.from_string;old_chrome=pdf.get_chrome_pdf
        old_fetch=pluto.local_resource_fetcher
        calls={"pluto":0,"legacy":0,"chrome":0,"chrome_hook_declined":0}
        def legacy(*a,**k):
            calls["legacy"]+=1;raise AssertionError("Unexpected legacy renderer fallback")
        def chrome(print_format,html,options,output,pdf_generator=None):
            # Frappe dispatches every registered hook before the selected hook.
            # A non-Chrome selector must return None without rendering. The
            # actual PlutoPrint fallback explicitly selects chrome; reject it.
            if pdf_generator=="chrome":
                calls["chrome"]+=1;raise AssertionError("Unexpected browser renderer fallback")
            require(pdf_generator=="PlutoPrint","Unexpected renderer selector")
            result=old_chrome(print_format,html,options,output,pdf_generator=pdf_generator)
            require(result is None,"Non-selected browser hook returned a document")
            calls["chrome_hook_declined"]+=1
            return result
        def fetcher(*a,**k):
            require((a and a[0] is True) or k.get("block_external_requests") is True,"External renderer retrieval not blocked")
            calls["pluto"]+=1
            return old_fetch(*a,**k)
        # Existing native ERPNext permission machinery is authoritative.
        # Opt-in native Print Style, restricted to the payment document
        # under this disposable test. Preserve original default print style.
        style_name="LIFELINE Synthetic Payment Remarks Pagination"
        style_css='@media print { .section-break:has([data-fieldname="remarks"]) { break-before: page !important; page-break-before: always !important; } }'
        require(not frappe.db.exists("Print Style",style_name),"Unexpected fixture print style")
        frappe.get_doc({"doctype":"Print Style","print_style_name":style_name,"css":style_css,"disabled":0,"standard":0}).insert()
        frappe.db.commit()
        frappe.set_user(ACTOR)
        from frappe.utils.pdf_generator.page import read_local_resource
        asset_checks={}
        manifest=json.loads((assets/"assets.json").read_text())
        for bundle in ("print_format.bundle.css","print.bundle.css","print.bundle.js"):
            url=manifest[bundle];source=(assets/url.removeprefix("/assets/")).resolve()
            readback=read_local_resource(f"http://127.0.0.1:{server.server_port}"+url)
            require(readback is not None and base64.b64decode(readback[0])==source.read_bytes(),"Native filesystem asset readback differs: "+bundle)
            asset_checks[bundle]=hashlib.sha256(source.read_bytes()).hexdigest()
        (args.out/"native-asset-readback.json").write_text(json.dumps(asset_checks,indent=2)+"\n")
        rows={}
        render_settings={}
        for label,(doctype,name) in docs.items():
            doc=frappe.get_doc(doctype,name)
            require(frappe.has_permission(doctype,ptype="read",doc=doc),"Receptionist document permission denied")
            frappe.local.form_dict=frappe._dict()
            # Capture only the native baseline's actual layout settings, never
            # cookies, authorization, passwords, paths or rendered HTML.
            layout_keys=("page-size","page-width","page-height","orientation",
                         "margin-top","margin-bottom","margin-left","margin-right")
            baseline_options=[]
            def capture_baseline(html,*args,**kwargs):
                opts=kwargs.get("options") or {}
                selected={k:opts[k] for k in layout_keys if k in opts}
                require(all(isinstance(v,(str,int,float)) and not isinstance(v,bool) for v in selected.values()),"Unexpected native page option")
                baseline_options.append(selected)
                return old_pdfkit(html,*args,**kwargs)
            try:
                pdfkit.from_string=capture_baseline
                prior=frappe.get_print(doctype,name,as_pdf=True,no_letterhead=1,pdf_generator="wkhtmltopdf")
            finally:
                pdfkit.from_string=old_pdfkit
            require(len(baseline_options)==1,"Ambiguous legacy native render")
            baseline_layout=baseline_options[0]
            require("page-size" in baseline_layout or all(k in baseline_layout for k in ("page-width","page-height")),"Legacy paper geometry missing")
            # Align the supported alternative renderer with explicit actual
            # native paper choices. Do not invent margins or pad pages.
            candidate_options={**baseline_layout,"block-external-requests":True}
            (args.out/f"{label}-native-layout-options.json").write_text(json.dumps({"legacy_layout":baseline_layout,"candidate_layout":candidate_options,"release_authorized":False},indent=2)+"\n")
            selected_style=None
            reference=state["invoice"]["invoice_id"]
            if label=="payment":
                from bs4 import BeautifulSoup
                # Verify the legacy page boundary is the native remarks
                # section before applying the style. If not, stop rather
                # than invent a page or move unrelated financial fields.
                legacy_pages=PdfReader(io.BytesIO(prior),strict=True).pages
                pattern=r"(?<![A-Za-z0-9-])"+r"\s*".join(re.escape(c) for c in reference)+r"(?![A-Za-z0-9-])"
                membership=[bool(re.search(pattern," ".join(p.extract_text().split()))) for p in legacy_pages]
                # Preserve actual legacy pages and bounded, synthetic per-page
                # content before any candidate-layout assertion can stop the trial.
                (args.out/"payment-legacy.pdf").write_bytes(prior)
                page_evidence=[]
                for number,page in enumerate(legacy_pages,1):
                    extracted=" ".join((page.extract_text() or "").split())
                    page_evidence.append({"page":number,"text":extracted,"reference_present":membership[number-1],
                                          "text_sha256":hashlib.sha256(extracted.encode()).hexdigest()})
                (args.out/"payment-legacy-page-boundaries.json").write_text(json.dumps({"classification":"SYNTHETIC_NATIVE_PAYMENT_PAGE_BOUNDARY","pages":page_evidence,"release_authorized":False},indent=2)+"\n")
                print(json.dumps({"classification":"SYNTHETIC_NATIVE_PAYMENT_PAGE_BOUNDARY","pages":page_evidence,"release_authorized":False}),flush=True)
                require(membership==[True,True],"Unexpected legacy invoice reference placement")
                remarks_pattern=r"\bRemarks\s*:"
                remarks_membership=[bool(re.search(remarks_pattern," ".join((p.extract_text() or "").split()))) for p in legacy_pages]
                require(remarks_membership==[False,True],"Remarks section is not the observed legacy page boundary")
                frappe.local.form_dict=frappe._dict()
                html=frappe.get_print(doctype,name,as_pdf=False,no_letterhead=1,style=style_name,pdf_generator="PlutoPrint")
                soup=BeautifulSoup(html,"html.parser")
                sections=soup.select('.section-break:has([data-fieldname="remarks"])')
                require(len(sections)==1 and reference in sections[0].get_text(" ",strip=True),"Native remarks section not uniquely identified")
                require(style_css in html,"Native print style not applied")
                selected_style=style_name
                (args.out/"payment-pagination-style.json").write_text(json.dumps({"legacy_reference_pages":membership,"legacy_remarks_pages":remarks_membership,"css":style_css,"native_section_count":len(sections),"release_authorized":False},indent=2)+"\n")
            try:
                pdfkit.from_string=legacy;pdf.get_chrome_pdf=chrome;pluto.local_resource_fetcher=fetcher
                frappe.local.form_dict=frappe._dict()
                candidate=frappe.get_print(doctype,name,as_pdf=True,no_letterhead=1,pdf_generator="PlutoPrint",style=selected_style,pdf_options=dict(candidate_options))
            finally:
                pdfkit.from_string=old_pdfkit;pdf.get_chrome_pdf=old_chrome;pluto.local_resource_fetcher=old_fetch
            outputs={}
            for kind,data in (("legacy",prior),("candidate",candidate)):
                require(isinstance(data,bytes) and data.startswith(b"%PDF-") and len(data)<20*1024*1024,"Invalid native financial PDF")
                reader=PdfReader(io.BytesIO(data),strict=True)
                text=" ".join(" ".join(page.extract_text().split()) for page in reader.pages)
                (args.out/f"{label}-{kind}.pdf").write_bytes(data)
                # PDF engines may split a voucher across extraction runs.
                # Normalize whitespace only between the exact identifier's
                # characters; retain strict identifier boundaries and digits.
                voucher_pattern=r"(?<![A-Za-z0-9-])"+r"\s*".join(re.escape(c) for c in name)+r"(?![A-Za-z0-9-])"
                identity_ok=bool(re.search(voucher_pattern,text))
                geometry=[{"width_pt":round(float(page.mediabox.width),3),"height_pt":round(float(page.mediabox.height),3)} for page in reader.pages]
                amount_ok=bool(re.search(r"(?<!\d)15[.,]00(?!\d)",text))
                print(json.dumps({"classification":"SCOPED_NATIVE_PDF_TEXT_READBACK","document":label,"renderer":kind,"pages":len(reader.pages),"voucher_present":identity_ok,"amount_present":amount_ok,"text_sha256":hashlib.sha256(text.encode()).hexdigest(),"page_geometry":geometry,"release_authorized":False}),flush=True)
                require(identity_ok and amount_ok,"Native document identity or amount absent: "+label+" "+kind)
                outputs[kind]={"sha256":hashlib.sha256(data).hexdigest(),"pages":len(reader.pages),"voucher":name,"amount":"15.00","page_geometry":geometry}
            require(outputs["legacy"]["pages"]==outputs["candidate"]["pages"],"Native page-count parity differs")
            if label=="payment":
                actual=PdfReader(io.BytesIO(candidate),strict=True)
                reference_pages=[bool(re.search(pattern," ".join(p.extract_text().split()))) for p in actual.pages]
                require(reference_pages==membership,"Payment reference page placement differs")
                require([bool(re.search(remarks_pattern," ".join((p.extract_text() or "").split()))) for p in actual.pages]==remarks_membership,"Payment remarks page placement differs")
                # Independently require the reference and amount to appear in
                # the same respective page positions as the legacy output.
                money=r"(?<!\d)15[.,]00(?!\d)"
                require([bool(re.search(money," ".join(p.extract_text().split()))) for p in actual.pages]==[bool(re.search(money," ".join(p.extract_text().split()))) for p in legacy_pages],"Payment amount page placement differs")

            for old,new in zip(outputs["legacy"]["page_geometry"],outputs["candidate"]["page_geometry"]):
                require(all(abs(old[k]-new[k])<=1.0 for k in ("width_pt","height_pt")),"Native paper geometry differs")
            rows[label]=outputs
            render_settings[label]=(selected_style,dict(candidate_options))
        # Exercise the native public print API with encryption and writer
        # append, not an independently composed PDF that bypasses Frappe.
        import secrets
        from pypdf import PdfWriter
        password=secrets.token_urlsafe(32)
        def render(label,**kwargs):
            doctype,name=docs[label]
            style,options=render_settings[label]
            frappe.local.form_dict=frappe._dict()
            return frappe.get_print(doctype,name,as_pdf=True,no_letterhead=1,
                                    pdf_generator="PlutoPrint",style=style,
                                    pdf_options=dict(options),**kwargs)
        def check_pages(reader,label):
            expected=rows[label]["candidate"]["pages"]
            require(len(reader.pages)==expected,"Native output page count differs: "+label)
            text=" ".join(" ".join((p.extract_text() or "").split()) for p in reader.pages)
            name=docs[label][1]
            pattern=r"(?<![A-Za-z0-9-])"+r"\s*".join(re.escape(c) for c in name)+r"(?![A-Za-z0-9-])"
            require(re.search(pattern,text) and re.search(r"(?<!\d)15[.,]00(?!\d)",text),"Native output identity or amount missing: "+label)
        encrypted={}
        merged={}
        try:
            pdfkit.from_string=legacy;pdf.get_chrome_pdf=chrome;pluto.local_resource_fetcher=fetcher
            for label in docs:
                data=render(label,password=password)
                require(isinstance(data,bytes) and data.startswith(b"%PDF-") and len(data)<20*1024*1024,"Invalid encrypted native PDF")
                reader=PdfReader(io.BytesIO(data),strict=True)
                require(reader.is_encrypted,"Native PDF is not encrypted")
                require(reader.decrypt("invalid-synthetic-password")==0,"Unexpected incorrect-password acceptance")
                require(reader.decrypt(password)!=0,"Native PDF decryption failed")
                check_pages(reader,label)
                encrypted[label]={"encrypted":True,"wrong_password_denied":True,"decryption":"PASS","pages":len(reader.pages)}
                # Do not publish the password or encrypted sample bytes.
            writer=PdfWriter()
            for label in docs:
                previous_pages=len(writer.pages)
                result=render(label,output=writer)
                require(result is writer,"Native output writer not returned")
                require(len(writer.pages)-previous_pages==rows[label]["candidate"]["pages"],"Native append page delta differs")
                check=PdfWriter()
                for page in list(writer.pages)[previous_pages:]:check.add_page(page)
                stream=io.BytesIO();check.write(stream)
                check_pages(PdfReader(io.BytesIO(stream.getvalue()),strict=True),label)
                merged[label]={"appended_pages":len(writer.pages)-previous_pages,"voucher_readback":"PASS"}
            stream=io.BytesIO();writer.write(stream)
            combined=stream.getvalue()
            require(len(PdfReader(io.BytesIO(combined),strict=True).pages)==3,"Unexpected merged document count")
            (args.out/"native-merged-financial.pdf").write_bytes(combined)
        finally:
            pdfkit.from_string=old_pdfkit;pdf.get_chrome_pdf=old_chrome;pluto.local_resource_fetcher=old_fetch
        extensions={"classification":"SCOPED_NATIVE_PDF_ENCRYPTION_AND_WRITER_APPEND","encrypted":encrypted,"merged":merged,"total_merged_pages":3,"merged_sha256":hashlib.sha256(combined).hexdigest(),"password_published":False,"release_authorized":False}
        (args.out/"native-renderer-extensions.json").write_text(json.dumps(extensions,indent=2)+"\n")
        print(json.dumps(extensions),flush=True)
        require(calls["pluto"]>=len(docs) and calls["legacy"]==calls["chrome"]==0,"Native renderer fallback occurred")
        # Verify the permission boundary using the real native print path.
        frappe.set_user("Guest");frappe.local.form_dict=frappe._dict()
        denied=False
        try:frappe.get_print(docs["invoice"][0],docs["invoice"][1],as_pdf=False,no_letterhead=1)
        except frappe.PermissionError:denied=True
        require(denied,"Guest unexpectedly permitted financial print")
        frappe.set_user("Administrator")
        require(count(frappe)==before and verify(frappe,state)==ledger,"Print operation changed financial records")
        report={"classification":"SCOPED_NATIVE_FINANCIAL_RENDERER_MIGRATION","renderer":"PlutoPrint","renderer_version":version("plutoprint"),"documents":rows,"fallback_calls":calls,"guest_denied":True,"financial_mutations":0,"payment_print_style":"SCOPED_CANDIDATE","default_print_style_changed":False,"encrypted_pdf":"PASS","writer_append":"PASS","native_folio":"NOT_RUN","physical_print":"NOT_RUN","pdfkit_removed":False,"release_authorized":False}
        (args.out/"native-renderer-report.json").write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps(report))
    finally:
        if server is not None:
            server.shutdown();server.server_close();worker.join(timeout=5)
        layout.__exit__(None,None,None)
        report={'classification':'SCOPED_NATIVE_RENDERER_PUBLIC_ASSET_READBACK','missing':missing,'served':sorted(set(served)),'release_authorized':False}
        (args.out/'renderer-assets.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps(report),flush=True)
        frappe.db.rollback();frappe.destroy()
if __name__=="__main__":main()
