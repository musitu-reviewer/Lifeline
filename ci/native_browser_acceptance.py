"""Actual sandboxed Chromium browser and real native database on an isolated CI fixture."""
import argparse,datetime as dt,hashlib,json,os,pathlib,secrets,shutil,sys
from urllib.parse import urlsplit
SITE="lifeline-v4.test"
ACTOR="reception@example.test"
COMPANY="LIFELINE SYNTHETIC"
GUEST_CUSTOMER="LIFELINE SYNTHETIC GUEST"
BANK_UI_NAME="LIFELINE SYNTHETIC BROWSER BANK"
BANK_UI_ACCOUNT="LIFELINE SYNTHETIC BROWSER ACCOUNT"
BANK_UI_REFERENCE="LIFELINE-SYNTHETIC-BROWSER-STATEMENT"
BANK_UI_DESCRIPTION="LIFELINE SYNTHETIC BROWSER DEPOSIT"

def require(v,msg):
    if not v:raise ValueError(msg)

def banking_reload_snapshot(driver, origin):
    """Export only fixed route classes and bounded navigation metadata."""
    url=urlsplit(driver.current_url)
    expected=urlsplit(origin)
    if (url.scheme,url.netloc)!=(expected.scheme,expected.netloc):
        return {"route":"OTHER_ORIGIN"}
    route={"/banking":"BANKING","/banking/":"BANKING_TRAILING_SLASH",
           "/login":"LOGIN","/desk":"DESK","/app":"DESK","/":"ROOT"}.get(
               url.path,"OTHER_SAME_ORIGIN")
    raw=driver.execute_script("""const nav=performance.getEntriesByType('navigation')[0];
        return {navigation_type:nav?.type??null,response_status:nav?.responseStatus??null,
                redirect_count:nav?.redirectCount??null,
                boot_actor_matches:window.frappe?.boot?.user?.name===arguments[0],
                banking_root_present:!!document.getElementById('root')};""", ACTOR)
    if not isinstance(raw,dict):
        raw={}
    kind=raw.get("navigation_type")
    status=raw.get("response_status")
    redirects=raw.get("redirect_count")
    def boolean(key):
        value=raw.get(key)
        return value if type(value) is bool else None
    return {"route":route,
            "navigation_type":kind if isinstance(kind,str) and kind in ("navigate","reload","back_forward","prerender") else "UNKNOWN",
            "response_status":status if type(status) is int and 0<=status<=599 else None,
            "redirect_count":redirects if type(redirects) is int and 0<=redirects<=100 else None,
            "boot_actor_matches":boolean("boot_actor_matches"),
            "banking_root_present":boolean("banking_root_present")}

SCREENSHOT_LABELS=("01-room-board","02-active-stay","03-outstanding-folio","04-partial-payment","05-settled-folio","06-closed-shift","07-overdue-alert","08-acknowledged-alert")
def capture_synthetic_view(driver,root,label):
    """Preserve actual browser viewport bytes, never an unadmitted page."""
    require(label in SCREENSHOT_LABELS,"Unexpected screenshot label")
    require(root.is_dir() and not root.is_symlink(),"Invalid evidence directory")
    path=root/(label+".png")
    require(not path.exists() and not path.is_symlink(),"Screenshot already exists")
    url=urlsplit(driver.current_url)
    # Exact local TLS origin is mandatory. The native router, not a guessed
    # URL spelling, establishes the Page identity in the subsequent DOM guard.
    require(url.scheme=="https" and url.netloc=="lifeline-v4.test:18080",
            "Screenshot requires native synthetic reception route")
    require(driver.execute_script("""return typeof frappe!=='undefined' &&
      Array.isArray(frappe.get_route()) && frappe.get_route().join('/')==='lifeline-reception' &&
      document.body.innerText.includes('SYNTHETIC ONLY') &&
      document.body.innerText.includes('Connected to synthetic site') &&
      !Array.from(document.querySelectorAll('input[type=password],iframe')).some(e=>e.getClientRects().length);""") is True,
      "Synthetic page admission required before capture")
    data=driver.get_screenshot_as_png()
    require(isinstance(data,bytes) and data.startswith(b"\x89PNG\r\n\x1a\n") and 32<len(data)<=8*1024*1024,
            "Invalid or oversized screenshot")
    with path.open("xb") as f:f.write(data)
    return {"file":path.name,"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data)}

def configure(args):
    from github_browser_context import validate
    context=validate(os.environ)
    require(os.getuid()!=0,"Non-root application process required")
    bench="/work/bench" if context["runtime_mode"]=="ubuntu-combined" else "/home/frappe/frappe-bench"
    require(args.bench.resolve()==pathlib.Path(bench),"Exact qualified bench")
    require(args.work.name=="browser" and args.work.parent.name.startswith("lifeline-native."),"Disposable work path")
    cfg=json.loads((args.bench/"sites"/SITE/"site_config.json").read_text())
    require(type(cfg.get("lifeline_synthetic_demo")) is int and cfg["lifeline_synthetic_demo"]==1,"Synthetic admission")
    require(cfg.get("db_host")=="127.0.0.1" and int(cfg.get("db_port",0))==13306,"Local database only")

def frappe_action(args,mode):
    import frappe
    frappe.init(site=SITE,sites_path=str(args.bench/"sites"));frappe.connect();frappe.set_user("Administrator")
    try:
        from lifeline_hospitality import api
        api._gate()
        require(frappe.db.count("Company")==1 and frappe.db.exists("Company",COMPANY),"Synthetic company")
        if mode=="prepare":
            require(frappe.is_setup_complete(),"Native setup wizard incomplete in fresh connection")
            # Confirm the native Page, permission registry, and delivered script
            # before any browser test. Never install or evaluate a bypass page.
            from frappe.desk.desk_page import get
            from frappe.desk.desk_views import DeskViews
            page_name="lifeline-reception"
            page=frappe.get_doc("Page",page_name)
            allowed={row.role for row in page.roles}
            require(allowed=={"Lifeline Reception","Lifeline Manager"},"Unexpected reception Page role contract")
            for user in (ACTOR,"manager@example.test"):
                frappe.set_user(user)
                require(page.is_permitted(),"Native reception Page role denied")
                require(page_name in DeskViews.get_allowed_pages(cache=False,user=user),"Native Page missing from allowed registry")
                result=get(page_name)
                require(result.get("name")==page_name and 'frappe.pages["lifeline-reception"]' in (result.get("script") or ""),"Native Page script missing")
            frappe.set_user("Guest")
            require(not page.is_permitted(),"Unprivileged reception Page access")
            frappe.set_user("Administrator")
            print(json.dumps({"classification":"NATIVE_PAGE_SERVER_PREFLIGHT","role_registry":"PASS","native_script":"PASS","guest_denied":True,"release_authorized":False}),flush=True)
            # Independent statement fixture; never post a payment here.
            require(not frappe.db.count("Bank Account") and not frappe.db.count("Bank Transaction"),"Fresh synthetic bank browser fixture required")
            from native_durability import count
            before=count(frappe)
            bank_ledger=frappe.conf["lifeline_bank_fixture"]["account"]
            require(bank_ledger!=frappe.conf["lifeline_accounting_fixture"]["cash_account"],"Bank must not be cashier ledger")
            frappe.get_doc({"doctype":"Bank","bank_name":BANK_UI_NAME}).insert()
            bank_account=frappe.get_doc({"doctype":"Bank Account","account_name":BANK_UI_ACCOUNT,"bank":BANK_UI_NAME,
                "company":COMPANY,"is_company_account":1,"account":bank_ledger,"is_default":1}).insert()
            from frappe.utils import today
            txn=frappe.get_doc({"doctype":"Bank Transaction","bank_account":bank_account.name,"company":COMPANY,
                "date":today(),"currency":"USD","deposit":10,"withdrawal":0,"reference_number":BANK_UI_REFERENCE,
                "description":BANK_UI_DESCRIPTION,"transaction_id":BANK_UI_REFERENCE}).insert()
            txn.submit()
            require(count(frappe)==before,"Statement fixture changed cashier financial authority")
            require(txn.status=="Unreconciled" and txn.unallocated_amount==10 and not txn.payment_entries,"Unexpected native statement state")
            from frappe.utils.password import update_password
            password=secrets.token_urlsafe(32)
            update_password(ACTOR,password)
            frappe.db.commit()
            with (args.work/"credential.json").open("x") as f:json.dump({"actor":ACTOR,"password":password},f)
            os.chmod(args.work/"credential.json",0o600)
        else:
            rows=frappe.get_all("Lifeline Stay",filters={"room":"TEST-02"},fields=["name","room","state","revision","guest_customer"])
            require(len(rows)==1 and rows[0]["state"]=="CHECKED_OUT" and rows[0]["revision"]==2,"Expected one explicitly checked-out native stay")
            require(rows[0]["guest_customer"]==GUEST_CUSTOMER,"Native committed stay must reference selected Customer")
            require(frappe.db.exists("Customer",GUEST_CUSTOMER),"Bound native Customer absent")
            from lifeline_hospitality import policy
            from lifeline_hospitality.native_financial_evidence import verify_voucher
            cfg=frappe.conf.get("lifeline_accounting_fixture")
            stay=frappe.get_doc("Lifeline Stay",rows[0]["name"])
            require(frappe.db.count("Sales Invoice")==1 and frappe.db.count("Payment Entry")==2,"Unexpected financial record count")
            inv=frappe.get_doc("Sales Invoice",stay.sales_invoice)
            require(inv.customer==GUEST_CUSTOMER and inv.docstatus==1 and policy.native_minor(inv.grand_total)==1500 and policy.native_minor(inv.outstanding_amount)==0,"Native invoice mismatch")
            def vector(debit,credit,n):
                return [{"account":debit,"account_currency":"USD","debit_minor":str(n),"credit_minor":"0","account_debit_minor":str(n),"account_credit_minor":"0"},
                        {"account":credit,"account_currency":"USD","debit_minor":"0","credit_minor":str(n),"account_debit_minor":"0","account_credit_minor":str(n)}]
            invoice=verify_voucher("Sales Invoice",inv.name,vector(cfg["receivable_account"],cfg["income_account"],1500),"0")
            payments=frappe.get_all("Payment Entry",filters={"company":COMPANY,"docstatus":1},fields=["name","paid_amount"])
            require(sorted(policy.native_minor(p.paid_amount) for p in payments)==[500,1000],"Partial and final collections differ")
            for payment in payments:
                pe=frappe.get_doc("Payment Entry",payment.name)
                amount=policy.native_minor(payment.paid_amount)
                require(pe.party==GUEST_CUSTOMER and len(pe.references)==1 and pe.references[0].reference_name==inv.name and policy.native_minor(pe.references[0].allocated_amount)==amount,"Payment allocation mismatch")
                verify_voucher("Payment Entry",pe.name,vector(cfg["cash_account"],cfg["receivable_account"],amount))
                require(frappe.db.count("Lifeline Receipt Intent",{"payment":pe.name,"copy_no":0})==1,"Original receipt intent mismatch")
            require(frappe.db.count("Lifeline Receipt Intent")==2 and frappe.db.count("Lifeline Shift Payment")==2,"Unexpected receipt or shift linkage count")
            room=frappe.get_doc("Lifeline Room","TEST-02")
            require(room.readiness=="DIRTY" and not room.active_stay and stay.checked_out_at,"Checkout did not preserve housekeeping boundary")
            require(frappe.db.count("Lifeline Room",{"readiness":"OCCUPIED"})==1,"Expected only the alert fixture room occupied")
            other=frappe.get_doc("Lifeline Room","TEST-01")
            require(other.readiness=="OCCUPIED" and other.active_stay,"Alert changed occupancy")
            other_stay=frappe.get_doc("Lifeline Stay",other.active_stay)
            require(other_stay.state=="ACTIVE" and other_stay.revision==1 and not other_stay.sales_invoice,"Unexpected alert fixture mutation")
            alerts=frappe.get_all("Lifeline Alert",fields=["room","stay","revision","kind","acknowledged","acknowledged_by"])
            require(len(alerts)==1 and alerts[0].room=="TEST-01" and alerts[0].stay==other_stay.name and alerts[0].revision==1 and alerts[0].kind=="OVERDUE" and alerts[0].acknowledged==1 and alerts[0].acknowledged_by==ACTOR,"Native alert acknowledgement mismatch")
            require(frappe.db.count("Lifeline Shift")==1,"Unexpected shift count")
            shifts=frappe.get_all("Lifeline Shift",fields=["name","state","cashier","opening_minor","result_json"])
            shift=shifts[0]
            require(shift.cashier==ACTOR and shift.state=="CLOSED" and str(shift.opening_minor)=="1000","Unexpected cashier shift")
            result=json.loads(shift.result_json)
            require(result=={"expected_minor":"2500","counted_minor":"2500","difference_minor":"0","ledger_difference_minor":"0","state":"CLOSED"},"Cashier reconciliation mismatch")
            require(frappe.db.count("Lifeline Shift Payment",{"shift":shift.name})==2,"Cashier allocations missing")
            # Readback is independent of the browser DOM and checks that the
            # read-only banking UI never reconciled or posted the deposit.
            require(frappe.db.count("Bank Account")==1 and frappe.db.count("Bank Transaction")==1,"Unexpected bank browser fixture records")
            txn_id=frappe.db.get_value("Bank Transaction",{"reference_number":BANK_UI_REFERENCE},"name")
            require(bool(txn_id),"Expected bank browser statement missing")
            txn=frappe.get_doc("Bank Transaction",txn_id)
            require(txn.docstatus==1 and txn.status=="Unreconciled" and txn.currency=="USD" and
                policy.native_minor(txn.deposit)==1000 and policy.native_minor(txn.withdrawal)==0 and
                policy.native_minor(txn.unallocated_amount)==1000 and policy.native_minor(txn.allocated_amount)==0 and
                not txn.payment_entries and txn.description==BANK_UI_DESCRIPTION and txn.company==COMPANY,
                "Read-only banking UI changed native statement")
            account=frappe.get_doc("Bank Account",txn.bank_account)
            require(account.account_name==BANK_UI_ACCOUNT and account.account==frappe.conf["lifeline_bank_fixture"]["account"],"Bank account authority differs")
            print(json.dumps({"classification":"NATIVE_BROWSER_DB_READBACK","stay_count":len(rows),"state":rows[0]["state"],"guest_binding":"PASS","invoice_count":1,"payment_count":2,"receipt_intents":2,"billed_minor":"1500","outstanding_minor":"0","native_invoice_gl":invoice,"payment_gl":"PASS","allocations":"PASS","explicit_checkout":"PASS","room_readiness":"DIRTY","shift_reconciliation":result,"alert_occurrences":1,"alert_acknowledgment":"PASS","alert_occupancy_preserved":True,"banking_statement_unchanged":True,"banking_statement_minor":"1000","banking_financial_mutations":0,"physical_audio":"NOT_RUN","physical_print":"NOT_RUN","release_authorized":False}))
    finally:frappe.db.rollback();frappe.destroy()

def serve(args):
    # Preserve native Frappe HTTP middleware and authentication, and serve the
    # publisher's real static assets from its local bench. No debug server.
    os.chdir(args.bench/"sites")
    from frappe.app import application
    from werkzeug.middleware.shared_data import SharedDataMiddleware
    from werkzeug.serving import run_simple
    app=SharedDataMiddleware(application,{"/assets":str(args.bench/"sites"/"assets")})
    # Host-client mode runs only in a dedicated bridge container with a
    # loopback-only published port. The database remains container-loopback.
    bind="0.0.0.0" if args.phase=="serve-host" else "127.0.0.1"
    if args.phase=="serve-host":
        require(os.environ.get("LIFELINE_BROWSER_MODE")=="host","Explicit disposable host-client mode")
    run_simple(bind,18080,app,use_reloader=False,use_debugger=False,threaded=True,ssl_context=(str(args.work/"tls.pem"),str(args.work/"tls.key")))

def browser(args):
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait, Select
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.chrome.service import Service
    credential=json.loads((args.work/"credential.json").read_text())
    options=webdriver.ChromeOptions()
    host_mode=args.phase=="browser-host"
    options.binary_location=shutil.which("google-chrome") if host_mode else "/usr/bin/chromium"
    require(options.binary_location and pathlib.Path(options.binary_location).is_file(),"Expected browser binary unavailable")
    driver_path=shutil.which("chromedriver") if host_mode else "/usr/bin/chromedriver"
    if host_mode and not driver_path:
        driver_path=str(pathlib.Path(os.environ.get("CHROMEWEBDRIVER","/nonexistent"))/"chromedriver")
    require(driver_path and pathlib.Path(driver_path).is_file(),"Expected driver unavailable")
    options.set_capability("acceptInsecureCerts",False)
    if host_mode:
        options.add_argument("--host-resolver-rules=MAP lifeline-v4.test 127.0.0.1")
    for flag in ("--headless=new","--window-size=1280,900","--disable-dev-shm-usage","--no-first-run","--no-default-browser-check","--disable-background-networking"):
        options.add_argument(flag)
    options.add_argument("--user-data-dir="+str(args.work/"profile"))
    options.set_capability("goog:loggingPrefs",{"browser":"ALL"})
    driver=None
    checkpoint='browser_startup'
    banking_before_reload=None
    try:
        try:
            driver=webdriver.Chrome(service=Service(driver_path,log_output=str(args.work/"driver.log")),options=options)
        except Exception as exc:
            # Startup is pre-authentication. Publish only fixed classifications,
            # not the ChromeDriver log, environment, profile paths or credentials.
            log=args.work/"driver.log"
            raw=log.read_bytes()[-65536:].lower() if log.is_file() else b""
            classes={
                "sandbox_unavailable":(b"no usable sandbox",b"failed to move to new namespace",b"namespace sandbox"),
                "permission_denied":(b"operation not permitted",b"permission denied"),
                "browser_binary_unavailable":(b"cannot find chrome binary",b"no chrome binary"),
                "browser_process_exited":(b"chrome instance exited",b"chrome failed to start"),
                "profile_unavailable":(b"user data directory is already in use",b"cannot create default profile"),
            }
            found=[label for label,markers in classes.items() if any(m in raw for m in markers)]
            print(json.dumps({"classification":"NATIVE_BROWSER_STARTUP_FAILURE",
                "exception_type":type(exc).__name__,"observed_categories":found,
                "sandbox_bypass":False,"release_authorized":False}),flush=True)
            raise
        wait=WebDriverWait(driver,45)
        origin="https://lifeline-v4.test:18080"
        checkpoint='login_page'
        driver.get(origin+"/login")
        # Record only pre-authentication diagnostics, never cookies or form values.
        diagnostics={"classification":"PREAUTH_BROWSER_DIAGNOSTICS","url":driver.current_url.split("?")[0],"title":driver.title,"visible_inputs":driver.execute_script("return Array.from(document.querySelectorAll('input')).filter(e=>e.getClientRects().length).map(e=>({id:e.id,type:e.type,name:e.name}))"),"body_text":driver.find_element(By.TAG_NAME,"body").text[:1500]}
        print(json.dumps(diagnostics),flush=True)
        require(driver.current_url.startswith(origin+"/"),"Unexpected browser origin")
        require(not driver.title.startswith("Privacy error"),"Browser certificate verification failed")
        checkpoint='login_form'
        wait.until(EC.visibility_of_element_located((By.ID,"login_email"))).send_keys(credential["actor"])
        wait.until(EC.visibility_of_element_located((By.ID,"login_password"))).send_keys(credential["password"])
        # Frappe renders multiple login sections, some hidden. Select only a
        # unique displayed enabled submit control in the visible login form.
        def login_button(d):
            email=d.find_element(By.ID,"login_email")
            form=email.find_element(By.XPATH,"ancestor::form[1]")
            buttons=[b for b in form.find_elements(By.CSS_SELECTOR,"button.btn-login,button[type='submit']") if b.is_displayed() and b.is_enabled()]
            if len(buttons)>1:raise ValueError("Ambiguous visible login submit controls")
            return buttons[0] if buttons else False
        wait.until(login_button).click()
        wait.until(lambda d:d.get_cookie("sid") and d.get_cookie("sid")["value"]!="Guest")
        # Verify native login actually admitted the expected restricted actor.
        # Verify the server-authenticated identity rather than cookie encoding or timing.
        wait.until(lambda d:d.current_url.startswith(origin+"/") and ("/desk" in d.current_url or "/app" in d.current_url))
        identity=driver.execute_async_script("""const done=arguments[0];fetch("/api/method/frappe.auth.get_logged_user",{credentials:"same-origin",cache:"no-store"}).then(async r=>done({status:r.status,actor:(await r.json()).message})).catch(()=>done({status:0}));""")
        require(identity=={"status":200,"actor":ACTOR},"Server-authenticated actor mismatch")
        print(json.dumps({"classification":"NATIVE_BROWSER_SERVER_IDENTITY","verified_tls":"PASS","authenticated_actor":"PASS","release_authorized":False}),flush=True)
        # v16 uses the Desk route registry and shell-aware native router. Do
        # not guess an /app URL or inject the Page's script into the browser.
        checkpoint='desk_preflight'
        try:
            wait.until(lambda d:d.execute_script("return typeof frappe!=='undefined' && !!frappe.boot?.page_info && typeof frappe.set_route==='function' && !!frappe.container"))
            boot=driver.execute_script("return {page_admitted:!!frappe.boot.page_info['lifeline-reception'],router_ready:!!frappe.router,container_ready:!!frappe.container,setup_complete:!!frappe.boot.setup_complete}")
            page_status=driver.execute_async_script("""const done=arguments[0];fetch('/api/method/frappe.desk.desk_page.getpage?name=lifeline-reception',{credentials:'same-origin',cache:'no-store'}).then(async r=>{let j=await r.json();let docs=Array.isArray(j.docs)?j.docs:[];let p=docs.find(d=>d.name==='lifeline-reception');done({status:r.status,page_present:!!p,script_present:!!(p&&p.script),exception_type:j.exc_type||null});}).catch(()=>done({status:0}));""")
            print(json.dumps({"classification":"NATIVE_PAGE_BROWSER_PREFLIGHT","boot":boot,"page_endpoint":page_status,"release_authorized":False}),flush=True)
            require(boot["setup_complete"] and boot["page_admitted"] and boot["router_ready"] and boot["container_ready"],"Native setup or Desk Page admission incomplete")
            require(page_status.get("status")==200 and page_status.get("page_present") and page_status.get("script_present"),"Native authenticated Page endpoint did not return script")
            checkpoint='desk_route'
            route=driver.execute_async_script("""const done=arguments[0];Promise.resolve(frappe.set_route('lifeline-reception')).then(()=>done(true),()=>done(false));""")
            require(route is True,"Native Desk router navigation failed")
            checkpoint='reception_visible'
            wait.until(EC.visibility_of_element_located((By.XPATH,"//*[contains(text(),'Connected to synthetic site')]")))
        except Exception:
            # Post-authentication diagnostics: no cookies, headers or form values.
            import re
            info=driver.execute_script("""return {
                path:location.pathname,title:document.title,
                frappe_loaded:typeof frappe!=='undefined',
                route:typeof frappe!=='undefined'&&frappe.get_route?frappe.get_route():null,
                page_registered:typeof frappe!=='undefined'&&!!frappe.pages?.['lifeline-reception'],
                boot_page_admitted:typeof frappe!=='undefined'&&!!frappe.boot?.page_info?.['lifeline-reception'],
                native_router_ready:typeof frappe!=='undefined'&&!!frappe.router&&!!frappe.container,
                page_heading:document.querySelector('.page-title')?.textContent?.slice(0,200)||null,
                statuses:Array.from(document.querySelectorAll('[role=status]')).filter(e=>e.getClientRects().length).map(e=>e.textContent.slice(0,200)).slice(0,10),
                articles:document.querySelectorAll('article').length};""")
            status=driver.execute_async_script("""const done=arguments[0];fetch('/api/method/lifeline_hospitality.api.room_board',{credentials:'same-origin',cache:'no-store'}).then(async r=>{let j=await r.json();done({status:r.status,has_room_array:Array.isArray(j.message?.rooms),exception_type:j.exc_type||null});}).catch(()=>done({status:0}));""")
            logs=[]
            for row in driver.get_log("browser"):
                msg=row.get("message","")
                if re.search(r"(?i)(password|token|cookie|authorization|credential|secret|sid=)",msg):continue
                logs.append({"level":row.get("level"),"message":msg[:250]})
            print(json.dumps({"classification":"SYNTHETIC_DESK_DIAGNOSTICS","page":info,"read_only_room_board":status,"console":logs[-20:]}),flush=True)
            raise
        screenshots=[]
        screenshot_dir=args.work/"approved-screenshots"
        if host_mode:screenshot_dir.mkdir(mode=0o700)
        def screenshot(label,focus=None):
            if not host_mode:return
            if focus is not None:
                driver.execute_script("arguments[0].scrollIntoView({block:'center',inline:'nearest'});",focus)
            try:
                screenshots.append(capture_synthetic_view(driver,screenshot_dir,label))
            except Exception as exc:
                # Fixed diagnostic categories only. Do not publish actual URL,
                # DOM text, Selenium message, credentials, or a failed capture.
                categories={"Screenshot requires native synthetic reception route":"route_not_admitted",
                            "Synthetic page admission required before capture":"synthetic_dom_not_admitted",
                            "Invalid or oversized screenshot":"invalid_png",
                            "Screenshot already exists":"duplicate_capture"}
                print(json.dumps({"classification":"SYNTHETIC_SCREENSHOT_CAPTURE_FAILURE",
                    "checkpoint":label,"category":categories.get(str(exc),"capture_exception"),
                    "exception_type":type(exc).__name__,"release_authorized":False}),flush=True)
                raise
        checkpoint='room_board'
        card=wait.until(EC.visibility_of_element_located((By.XPATH,"//article[h4[contains(.,'TEST-02')]]")))
        screenshot("01-room-board",card)
        due=(dt.datetime.now(dt.timezone(dt.timedelta(hours=2)))+dt.timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M")
        field=card.find_element(By.CSS_SELECTOR,"input[type=datetime-local]")
        # Browser-native input value plus events; no direct mutation RPC.
        driver.execute_script("arguments[0].value=arguments[1]; arguments[0].dispatchEvent(new Event('input',{bubbles:true})); arguments[0].dispatchEvent(new Event('change',{bubbles:true}));",field,due)
        # Real interactive selector, negative admission, then a normal user click.
        checkpoint='guest_selection'
        guest_select=Select(card.find_element(By.CSS_SELECTOR,"select"))
        require(guest_select.first_selected_option.get_attribute("value")=="","Guest must not be implicitly selected by browser")
        card.find_element(By.XPATH,".//button[normalize-space()='Start stay']").click()
        wait.until(EC.visibility_of_element_located((By.XPATH,"//*[contains(text(),'Select an approved synthetic guest before starting a stay.')]")))
        guest_select.select_by_value(GUEST_CUSTOMER)
        card.find_element(By.XPATH,".//button[normalize-space()='Start stay']").click()
        wait.until(EC.alert_is_present()).accept()
        occupied=(By.XPATH,"//article[h4[contains(.,'TEST-02')]]//p[contains(.,'OCCUPIED')]")
        binding=(By.XPATH,"//article[h4[contains(.,'TEST-02')]]//p[normalize-space()='Guest: LIFELINE SYNTHETIC GUEST']")
        wait.until(EC.visibility_of_element_located(occupied))
        wait.until(EC.visibility_of_element_located(binding))
        driver.refresh()
        wait.until(EC.visibility_of_element_located(occupied))
        wait.until(EC.visibility_of_element_located(binding))
        # Use the actual reception controls only; no direct mutation RPC or
        # test-side edits to invoices, payments, receipt intents or local state.
        import re
        room_locator=(By.XPATH,"//article[h4[contains(.,'TEST-02')]]")
        def room_card(): return wait.until(EC.visibility_of_element_located(room_locator))
        def click_room(label):
            room_card().find_element(By.XPATH,".//button[normalize-space()='"+label+"']").click()
        def confirm():
            wait.until(EC.alert_is_present()).accept()
        def seconds(text):
            match=re.fullmatch(r"Remaining: ([0-9]+):([0-9]{2}):([0-9]{2})",text)
            return None if not match else sum(int(v)*m for v,m in zip(match.groups(),(3600,60,1)))
        def clock_value(d):
            return seconds(d.find_element(By.CSS_SELECTOR,"article [aria-label='Room time remaining']").text)
        initial=wait.until(lambda d:clock_value(d))
        wait.until(lambda d:clock_value(d) is not None and clock_value(d)<initial)
        def read_folio(expected):
            click_room("View native folio")
            wait.until(lambda d:expected in room_card().find_element(By.CSS_SELECTOR,"[aria-label='Native folio balance']").text)
        read_folio("Unbilled — no native invoice")
        screenshot("02-active-stay",room_card())
        def enter_money(label,value):
            locator=(By.XPATH,"//label[normalize-space()='"+label+"']")
            label_node=wait.until(EC.visibility_of_element_located(locator))
            field=driver.find_element(By.ID,label_node.get_attribute("for"))
            field.clear();field.send_keys(value)
        checkpoint='shift_open'
        enter_money("Opening cash (USD minor units, e.g. 1000 = $10)","1000")
        driver.find_element(By.XPATH,"//button[normalize-space()='Open shift']").click();confirm()
        wait.until(EC.visibility_of_element_located((By.XPATH,"//button[normalize-space()='Count and close shift']")))
        checkpoint='invoice'
        click_room("Create synthetic invoice");confirm()
        wait.until(EC.visibility_of_element_located((By.XPATH,"//article[h4[contains(.,'TEST-02')]]//p[contains(.,'Native invoice:')]")))
        read_folio("Billed: USD 15.00 · Outstanding: USD 15.00 · OUTSTANDING")
        screenshot("03-outstanding-folio",room_card())
        def receive(amount,expected):
            enter_money("Collection amount (USD minor units)",amount)
            old=room_card().find_element(By.CSS_SELECTOR,"[aria-label='Native folio balance']")
            click_room("Receive synthetic cash payment");confirm()
            # The button and folio controls are rebuilt only after the
            # authoritative result has been accepted and the board refreshed.
            wait.until(EC.staleness_of(old))
            read_folio(expected)
        checkpoint='partial_payment'
        receive("500","Billed: USD 15.00 · Outstanding: USD 10.00 · OUTSTANDING")
        screenshot("04-partial-payment",room_card())
        checkpoint='settlement'
        receive("1000","Billed: USD 15.00 · Outstanding: USD 0.00 · SETTLED")
        driver.refresh()
        wait.until(EC.visibility_of_element_located(binding))
        read_folio("Billed: USD 15.00 · Outstanding: USD 0.00 · SETTLED")
        screenshot("05-settled-folio",room_card())
        # Staff checkout is explicit and follows authoritative settlement.
        checkpoint='checkout'
        click_room("Checkout → dirty");confirm()
        dirty=(By.XPATH,"//article[h4[contains(.,'TEST-02')]]//p[normalize-space()='DIRTY']")
        wait.until(EC.visibility_of_element_located(dirty))
        require(not room_card().find_elements(By.CSS_SELECTOR,"[aria-label='Room time remaining']"),"Checkout left active countdown")
        checkpoint='shift_close'
        enter_money("Counted cash (USD minor units)","2500")
        driver.find_element(By.XPATH,"//button[normalize-space()='Count and close shift']").click();confirm()
        wait.until(EC.visibility_of_element_located((By.XPATH,"//button[normalize-space()='Open shift']")))
        driver.refresh()
        wait.until(EC.visibility_of_element_located(dirty))
        wait.until(EC.visibility_of_element_located((By.XPATH,"//button[normalize-space()='Open shift']")))
        screenshot("06-closed-shift",room_card())
        # A separate unbilled room exercises the real worker-to-visible-alert path.
        # The deadline input admits minute precision; choose a future minute at
        # least 30 seconds away. Browser and database share the runner clock.
        import time
        checkpoint='visual_alert'
        local_now=dt.datetime.now(dt.timezone(dt.timedelta(hours=2)))
        due_local=(local_now+dt.timedelta(seconds=90)).replace(second=0,microsecond=0)
        room1=wait.until(EC.visibility_of_element_located((By.XPATH,"//article[h4[contains(.,'TEST-01')]]")))
        deadline=room1.find_element(By.CSS_SELECTOR,"input[type=datetime-local]")
        driver.execute_script("arguments[0].value=arguments[1]; arguments[0].dispatchEvent(new Event('input',{bubbles:true})); arguments[0].dispatchEvent(new Event('change',{bubbles:true}));",deadline,due_local.strftime("%Y-%m-%dT%H:%M"))
        Select(room1.find_element(By.CSS_SELECTOR,"select")).select_by_value(GUEST_CUSTOMER)
        room1.find_element(By.XPATH,".//button[normalize-space()='Start stay']").click();confirm()
        occupied1=(By.XPATH,"//article[h4[contains(.,'TEST-01')]]//p[contains(.,'OCCUPIED')]")
        wait.until(EC.visibility_of_element_located(occupied1))
        alert_locator=(By.XPATH,"//div[starts-with(normalize-space(text()[1]),'Room TEST-01 — OVERDUE')]/button[normalize-space()='Acknowledge']")
        require(not driver.find_elements(*alert_locator),"Premature visual alert")
        due_utc=due_local.astimezone(dt.timezone.utc)
        # Measure actual visible DOM, not a mocked timer or a direct API call.
        stop=time.monotonic()+110
        seen=None
        while time.monotonic()<stop:
            nodes=driver.find_elements(*alert_locator)
            if any(node.is_displayed() for node in nodes):
                seen=dt.datetime.now(dt.timezone.utc);break
            time.sleep(.10)
        require(seen is not None,"Native worker alert never became visible")
        visual_lag_us=int((seen-due_utc).total_seconds()*1_000_000)
        require(0<=visual_lag_us<=5_000_000,"Five-second native visual alert SLO failed")
        require(driver.find_element(*occupied1).is_displayed(),"Overdue room must remain occupied")
        screenshot("07-overdue-alert",wait.until(EC.element_to_be_clickable(alert_locator)))
        wait.until(EC.element_to_be_clickable(alert_locator)).click();confirm()
        wait.until(EC.invisibility_of_element_located(alert_locator))
        driver.refresh()
        wait.until(EC.visibility_of_element_located(occupied1))
        require(not driver.find_elements(*alert_locator),"Acknowledged occurrence reappeared after reload")
        screenshot("08-acknowledged-alert",wait.until(EC.visibility_of_element_located(occupied1)))
        if host_mode:
            require([r["file"] for r in screenshots]==[x+".png" for x in SCREENSHOT_LABELS],"Incomplete browser screenshot evidence")
            from github_browser_context import validate
            context=validate(os.environ)
            (screenshot_dir/"screenshots.json").write_text(json.dumps({
                "classification":"ACTUAL_SYNTHETIC_RECEPTION_VIEWPORT_EVIDENCE",
                "context":context,"screenshots":screenshots,"release_authorized":False},indent=2)+"\n")
        # Follow the actual native banking application and inspect the
        # rendered transaction list using the same authorized browser.
        # No direct reconciliation RPC, local-storage injection, or mock UI.
        checkpoint='banking_navigate'
        driver.get(origin+"/banking")
        bank_card=(By.XPATH,"//*[@role='button' and @title='Select "+BANK_UI_ACCOUNT+"']")
        checkpoint='banking_initial_account'
        wait.until(EC.visibility_of_element_located(bank_card))
        wait.until(EC.element_to_be_clickable(bank_card)).click()
        bank_tab=(By.XPATH,"//*[@role='tab' and normalize-space()='Transactions']")
        statement_ref=(By.XPATH,"//*[normalize-space(text())='"+BANK_UI_REFERENCE+"']")
        def read_bank(phase):
            nonlocal checkpoint
            checkpoint=phase+'_transactions_tab'
            wait.until(EC.element_to_be_clickable(bank_tab)).click()
            checkpoint=phase+'_statement'
            wait.until(EC.visibility_of_element_located(statement_ref))
            checkpoint=phase+'_panel'
            panel=wait.until(EC.visibility_of_element_located((By.XPATH,"//*[@role='tabpanel' and @data-state='active']")))
            require(BANK_UI_DESCRIPTION in panel.text and BANK_UI_REFERENCE in panel.text and
                "10.00" in panel.text and "Not Reconciled" in panel.text,
                "Native banking transaction amount or status differs")
        read_bank('banking_initial')
        checkpoint='banking_reload'
        try:
            banking_before_reload=banking_reload_snapshot(driver,origin)
        except Exception as snapshot_exc:
            banking_before_reload={'exception_type':type(snapshot_exc).__name__}
        require(urlsplit(driver.current_url).path=='/banking', 'Banking router left canonical route before reload')
        driver.refresh()
        checkpoint='banking_reload_account'
        wait.until(EC.visibility_of_element_located(bank_card))
        read_bank('banking_reload')
        require(urlsplit(driver.current_url).path=='/banking', 'Banking router left canonical route after reload')
        checkpoint='banking_actor'
        identity=driver.execute_async_script("""const done=arguments[0];fetch("/api/method/frappe.auth.get_logged_user",{credentials:"same-origin",cache:"no-store"}).then(async r=>done({status:r.status,actor:(await r.json()).message})).catch(()=>done({status:0}));""")
        require(identity=={"status":200,"actor":ACTOR},"Banking browser actor differs")
        print(json.dumps({"classification":"ACTUAL_SANDBOXED_CHROMIUM_NATIVE_RECEPTION","verified_tls":"PASS","login":"PASS","start_stay":"PASS","guest_selection":"PASS","unselected_guest_denied":"PASS","reload_readback":"PASS","browser_version":driver.capabilities.get("browserVersion"),"countdown_progress":"PASS","unbilled_folio":"PASS","shift_open":"PASS","invoice":"PASS","partial_cash":"PASS","settlement":"PASS","folio_reload":"PASS","explicit_checkout":"PASS","dirty_room_reload":"PASS","shift_close":"PASS","native_visual_alert":"PASS","visual_alert_lag_us":visual_lag_us,"visual_alert_acknowledgment":"PASS","visual_alert_reload":"PASS","banking_browser":"PASS_SCOPED_READ_ONLY","banking_reload":"PASS","banking_socket_lifecycle":"NOT_RUN","physical_audio":"NOT_RUN","scope":"SYNTHETIC_USD_CASHIER_AND_ONE_ROOM_VISUAL_ALERT","physical_print":"NOT_RUN","release_authorized":False}))
    except Exception as exc:
        # Emit fixed stage and exception type only; preserve the original failure.
        # No exception message, DOM, request, cookie or credential is exported.
        diagnostic={'classification':'SYNTHETIC_BROWSER_STAGE_FAILURE','stage':checkpoint,'exception_type':type(exc).__name__,'release_authorized':False}
        if checkpoint.startswith('banking_') and driver is not None:
            if banking_before_reload is not None:
                diagnostic['banking_before_reload']=banking_before_reload
            try:
                diagnostic['banking_navigation']=banking_reload_snapshot(driver,origin)
            except Exception as snapshot_exc:
                diagnostic['banking_navigation_exception']=type(snapshot_exc).__name__
            try:
                # Only fixed booleans and counts; no DOM text, URLs, API
                # response bodies, cookies, credentials or raw console output.
                diagnostic['banking_preflight']=driver.execute_script("""const origin=location.origin;
                    const resources=performance.getEntriesByType('resource').filter(r=>{try{return new URL(r.name).origin===origin}catch(_){return false}});
                    const bankAssets=resources.filter(r=>{try{return new URL(r.name).pathname.startsWith('/assets/erpnext/banking/')}catch(_){return false}});
                    return {on_banking:location.pathname==='/banking',document_ready:document.readyState==='complete',
                      account_cards:document.querySelectorAll('[role="button"][title^="Select "]').length,
                      transaction_tabs:document.querySelectorAll('[role="tab"]').length,
                      module_scripts:document.querySelectorAll('script[type="module"]').length,
                      banking_assets:bankAssets.length,banking_asset_http_errors:bankAssets.filter(r=>r.responseStatus>=400).length,
                      same_origin_http_errors:resources.filter(r=>r.responseStatus>=400).length};""")
                from banking_asset_preflight import failed_assets
                asset_errors=driver.execute_script("""return performance.getEntriesByType('resource').flatMap(r=>{
                    try {const u=new URL(r.name); if(u.origin!==location.origin||u.search||u.hash||
                        !u.pathname.startsWith('/assets/erpnext/banking/')||r.responseStatus<400)return [];
                        return [{path:u.pathname,status:r.responseStatus}];}
                    catch(_){return [];}
                }).slice(0,1024);""")
                diagnostic['banking_static_asset_errors']=failed_assets(asset_errors)
            except Exception as diagnostic_exc:
                diagnostic['banking_preflight_exception']=type(diagnostic_exc).__name__
        print(json.dumps(diagnostic),flush=True)
        raise
    finally:
        try:
            if driver is not None:driver.quit()
        finally:
            (args.work/"credential.json").unlink(missing_ok=True)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("phase",choices=("prepare","serve","serve-host","browser","browser-host","readback"));p.add_argument("--bench",type=pathlib.Path);p.add_argument("--work",type=pathlib.Path,required=True);a=p.parse_args()
    if a.phase=="browser-host":
        from github_browser_context import validate
        validate(os.environ)
        require(os.getuid()!=0 and a.bench is None,"Restricted stock runner browser required")
        require(a.work.is_dir() and a.work.name.startswith("lifeline-host-browser.") and not a.work.is_symlink(),"Disposable host work directory required")
        for name in ("credential.json","ca.pem"):
            f=a.work/name
            require(f.is_file() and not f.is_symlink() and f.stat().st_uid==os.getuid() and f.stat().st_mode&0o077==0,"Private synthetic handoff required")
        browser(a)
    else:
        require(a.bench is not None,"Native bench required")
        configure(a)
        if a.phase in ("serve","serve-host"):serve(a)
        elif a.phase=="browser":browser(a)
        else:frappe_action(a,a.phase)
