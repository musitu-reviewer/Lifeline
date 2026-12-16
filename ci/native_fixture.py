"""Reconstruct a fresh native ERPNext fixture. Never run on customer sites.
This is an actual Frappe/ERPNext fixture installer, not a mocked accounting system.
"""
import argparse
import datetime as dt
import json
import os
import pathlib
import secrets
import tempfile

SITE='lifeline-v4.test'
COMPANY='LIFELINE SYNTHETIC'
CUSTOMER='LIFELINE SYNTHETIC GUEST'
ITEM='LIFELINE SYNTHETIC STAY'
ROLES=('Lifeline Reception','Lifeline Manager')
COUNTED=('Sales Invoice','Payment Entry','GL Entry','Payment Ledger Entry','Lifeline Stay','Lifeline Command','Lifeline Receipt Intent','Lifeline Shift','Lifeline Shift Payment','Lifeline Alert')


def config_path(sites):
    site=(sites/SITE).resolve()
    if site.parent!=sites.resolve() or (site/'site_config.json').is_symlink() or not (site/'site_config.json').is_file():
        raise ValueError('Exact disposable site directory required')
    return site/'site_config.json'


def write_config(path, changes):
    cfg=json.loads(path.read_text())
    if type(cfg.get('lifeline_synthetic_demo')) is not int or cfg['lifeline_synthetic_demo']!=1:
        raise ValueError('Synthetic opt-in required')
    cfg.update(changes)
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False) as f:
        try:
            os.fchmod(f.fileno(),0o600)
            json.dump(cfg,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
            os.replace(f.name,path)
        finally:
            if os.path.exists(f.name): os.unlink(f.name)


def ensure_role(frappe,role):
    if not frappe.db.exists('Role',role):
        frappe.get_doc({'doctype':'Role','role_name':role,'desk_access':1}).insert()


def setup_roles(frappe):
    if frappe.db.count('Company')!=0: raise ValueError('Fresh ERPNext site required')
    frappe.db.set_single_value('System Settings','time_zone','UTC')
    for role in ROLES: ensure_role(frappe,role)
    frappe.db.commit()


def first_leaf(frappe,doctype):
    # Fresh ERPNext sites can lack setup-wizard master records.
    # Only the isolated fixture invokes this helper; create native tree
    # documents via the supported document API, never bypass link checks.
    names=frappe.get_all(doctype,filters={'is_group':0},pluck='name',order_by='name asc',limit_page_length=1)
    if len(names)==1: return names[0]
    fields={
        'Customer Group':('customer_group_name','parent_customer_group','All Customer Groups','LIFELINE Synthetic Customers'),
        'Territory':('territory_name','parent_territory','All Territories','LIFELINE Synthetic Territory'),
        'Item Group':('item_group_name','parent_item_group','All Item Groups','LIFELINE Synthetic Items'),
    }
    if doctype not in fields: raise ValueError('Unexpected fixture tree '+doctype)
    label,parent,root_name,leaf_name=fields[doctype]
    rows=frappe.get_all(doctype,fields=['name','is_group',parent])
    roots=[row['name'] for row in rows if row['is_group']==1 and not row.get(parent)]
    if not rows:
        root=frappe.get_doc({'doctype':doctype,label:root_name,'is_group':1}).insert()
        roots=[root.name]
    if len(roots)!=1: raise ValueError('Expected one native root for '+doctype)
    leaf=frappe.get_doc({'doctype':doctype,label:leaf_name,parent:roots[0],'is_group':0}).insert()
    leaf.reload()
    if leaf.is_group or leaf.get(parent)!=roots[0]:
        raise ValueError('Native fixture leaf verification failed: '+doctype)
    return leaf.name


def account(frappe,company,ref,account_type=None):
    if not ref: raise ValueError('Native company account default missing')
    doc=frappe.get_doc('Account',ref)
    if doc.company!=company or doc.is_group or doc.account_currency!='USD' or (account_type and doc.account_type!=account_type):
        raise ValueError('Unexpected native company account '+str(ref))
    return doc.name


def ensure_fixture_uom(frappe):
    # The disposable installation may not have run ERPNext's setup wizard.
    if not frappe.db.exists('UOM','Nos'):
        created=frappe.get_doc({'doctype':'UOM','uom_name':'Nos','must_be_whole_number':1}).insert()
        if created.name!='Nos': raise ValueError('Unexpected native UOM naming')
    uom=frappe.get_doc('UOM','Nos')
    if uom.name!='Nos' or int(uom.must_be_whole_number or 0)!=1:
        raise ValueError('Unexpected native fixture UOM')
    return uom.name


def complete_browser_site_setup(frappe):
    # The actual Frappe setup engine must run before Desk navigation. Do not
    # edit installed-app completion flags, browser boot state or router logic.
    from github_browser_context import validate
    validate(os.environ)
    if frappe.session.user!="Administrator" or frappe.local.site!=SITE or frappe.db.count("Company")!=0:
        raise ValueError("Native setup requires fresh synthetic administrator fixture")
    if frappe.conf.get("db_host")!="127.0.0.1" or int(frappe.conf.get("db_port",0))!=13306:
        raise ValueError("Local fixture database required")
    from frappe.utils.telemetry.pulse.client import is_enabled
    if frappe.conf.get("pulse_api_key") or is_enabled():
        raise ValueError("Telemetry must be unavailable in disposable fixture")
    from frappe.desk.page.setup_wizard.setup_wizard import setup_complete
    year=dt.date.today().year
    result=setup_complete({"language":"English","country":"Zimbabwe","timezone":"UTC","currency":"USD",
        "company_name":COMPANY,"company_abbr":"LFS","chart_of_accounts":"Standard",
        "fy_start_date":f"{year}-01-01","fy_end_date":f"{year}-12-31",
        "enable_telemetry":0})
    if not isinstance(result,dict) or result.get("status")!="ok":
        raise ValueError("Native setup engine did not complete")
    completed={r.app_name:int(r.is_setup_complete or 0) for r in frappe.get_all("Installed Application",fields=["app_name","is_setup_complete"])}
    if any(completed.get(name)!=1 for name in ("frappe","erpnext")) or frappe.db.count("Company")!=1 or not frappe.db.exists("Company",COMPANY):
        raise ValueError("Native setup engine readback incomplete")
    if frappe.db.get_single_value("System Settings","time_zone")!="UTC":
        raise ValueError("Native setup changed UTC contract")
    if any(frappe.db.count(name) for name in COUNTED):
        raise ValueError("Native setup introduced financial fixture data")
    frappe.db.commit()
    print(json.dumps({"classification":"NATIVE_SYNTHETIC_SETUP_WIZARD","frappe":"PASS","erpnext":"PASS","company":"PASS","telemetry":"DISABLED","completion_flags_manually_changed":False,"release_authorized":False}),flush=True)

def setup_fixture(frappe,path,native_setup=False):
    if frappe.db.count('Company')!=0 or frappe.db.count('Lifeline Room')!=0:
        raise ValueError('Fixture creation requires an empty site')
    if frappe.db.get_single_value('System Settings','time_zone')!='UTC': raise ValueError('UTC site required')
    if not set(ROLES).issubset(set(frappe.get_all('Role',pluck='name'))): raise ValueError('Roles must precede app install')
    for role in ('Accounts User','Accounts Manager'):
        if not frappe.db.exists('Role',role): raise ValueError('Native accounts roles missing')
    if native_setup: complete_browser_site_setup(frappe)
    today=dt.date.today(); fiscal=str(today.year)
    if not frappe.db.exists('Fiscal Year',{'year_start_date':('<=',today),'year_end_date':('>=',today)}):
        frappe.get_doc({'doctype':'Fiscal Year','year':'LIFELINE '+fiscal,'year_start_date':f'{fiscal}-01-01','year_end_date':f'{fiscal}-12-31'}).insert()
    # ERPNext's company hook creates a transit warehouse; its master must exist first.
    if not frappe.db.exists('Warehouse Type','Transit'):
        transit=frappe.get_doc({'doctype':'Warehouse Type','name':'Transit','warehouse_type':'Transit'}).insert()
        if transit.name!='Transit': raise ValueError('Unexpected transit warehouse type naming')
    if native_setup:
        company=frappe.get_doc("Company",COMPANY)
        if company.abbr!="LFS" or company.country!="Zimbabwe" or company.default_currency!="USD":
            raise ValueError("Native wizard company differs from fixture contract")
    else:
        company=frappe.get_doc({'doctype':'Company','company_name':COMPANY,'abbr':'LFS','country':'Zimbabwe','default_currency':'USD','create_chart_of_accounts_based_on':'Standard Template','chart_of_accounts':'Standard'}).insert()
    if company.name!=COMPANY: raise ValueError('Unexpected native company naming')
    company.reload()
    cash=account(frappe,COMPANY,company.default_cash_account,'Cash')
    receivable=account(frappe,COMPANY,company.default_receivable_account,'Receivable')
    income=account(frappe,COMPANY,company.default_income_account)
    cost_center=company.cost_center or frappe.db.get_value('Cost Center',{'company':COMPANY,'is_group':0},'name')
    if not cost_center: raise ValueError('Native cost center missing')
    bank=frappe.db.get_value('Account',{'company':COMPANY,'is_group':0,'account_type':'Bank','account_currency':'USD'},'name')
    if not bank:
        parent=frappe.db.get_value('Account',{'company':COMPANY,'is_group':1,'account_name':'Bank Accounts'},'name')
        if not parent: raise ValueError('Native bank account parent missing')
        bank=frappe.get_doc({'doctype':'Account','account_name':'Lifeline Fixture Bank','company':COMPANY,'parent_account':parent,'account_type':'Bank','account_currency':'USD','is_group':0}).insert().name
    bank=account(frappe,COMPANY,bank,'Bank')
    if len({cash,receivable,income,bank})!=4: raise ValueError('Native accounts must be distinct')
    modes={}
    for method,kind,ledger in [('CASH','Cash',cash),('BANK','Bank',bank)]:
        name='LIFELINE SYNTHETIC '+method
        modes[method]=frappe.get_doc({'doctype':'Mode of Payment','mode_of_payment':name,'type':kind,'accounts':[{'company':COMPANY,'default_account':ledger}]}).insert().name
    # Fresh sites may lack the native setup-wizard Customer party-type master.
    # Keep native GL validation enabled and reject inconsistent existing masters.
    if not frappe.db.exists('Party Type','Customer'):
        party_type=frappe.get_doc({'doctype':'Party Type','party_type':'Customer','account_type':'Receivable'}).insert()
        if party_type.name!='Customer': raise ValueError('Unexpected native party type naming')
    party_type=frappe.get_doc('Party Type','Customer')
    if party_type.party_type!='Customer' or party_type.account_type!='Receivable':
        raise ValueError('Native Customer party type must be Receivable')
    # Use native naming settings; fail rather than change the application guard.
    frappe.db.set_single_value('Selling Settings','cust_master_name','Customer Name')
    frappe.db.set_single_value('Stock Settings','item_naming_by','Item Code')
    customer=frappe.get_doc({'doctype':'Customer','customer_name':CUSTOMER,'customer_type':'Individual','customer_group':first_leaf(frappe,'Customer Group'),'territory':first_leaf(frappe,'Territory')}).insert()
    # Setup-wizard masters are absent from the publisher's raw site install.
    # Provision only the exact synthetic selling list required by invoice validation.
    price_list_name="LIFELINE SYNTHETIC USD SELLING"
    if not frappe.db.exists("Price List",price_list_name):
        price_list=frappe.get_doc({"doctype":"Price List","price_list_name":price_list_name,"currency":"USD","selling":1,"buying":0,"enabled":1}).insert()
        if price_list.name!=price_list_name:raise ValueError("Unexpected synthetic price list naming")
    price_list=frappe.get_doc("Price List",price_list_name)
    if price_list.currency!="USD" or not price_list.selling or not price_list.enabled:raise ValueError("Invalid synthetic price list")
    uom=ensure_fixture_uom(frappe)
    item=frappe.get_doc({'doctype':'Item','item_code':ITEM,'item_name':ITEM,'item_group':first_leaf(frappe,'Item Group'),'stock_uom':uom,'is_stock_item':0,'is_sales_item':1,'is_purchase_item':0}).insert()
    if customer.name!=CUSTOMER or item.name!=ITEM: raise ValueError('Native fixture naming mismatch')
    for email,role,accounts_role in [('reception@example.test',ROLES[0],'Accounts User'),('manager@example.test',ROLES[1],'Accounts Manager')]:
        frappe.get_doc({'doctype':'User','email':email,'first_name':'Fixture '+role,'enabled':1,'user_type':'System User','send_welcome_email':0,'new_password':secrets.token_urlsafe(32),'roles':[{'role':role},{'role':accounts_role}]}).insert()
        if 'System Manager' in frappe.get_roles(email): raise ValueError('Unexpected broad fixture role')
    # Native manager permission must include the exact synthetic service item
    # required by ERPNext's price-list read. No broad Stock or System Manager role.
    manager="manager@example.test"
    if not frappe.has_permission("Item",ptype="read",doc=item,user=manager):
        frappe.share.add("Item",item.name,user=manager,read=1,write=0,submit=0,share=0,notify=0)
    if not frappe.has_permission("Item",ptype="read",doc=item,user=manager):
        raise ValueError("Synthetic manager still lacks exact service item read permission")
    shares=frappe.get_all("DocShare",filters={"share_doctype":"Item","share_name":item.name,"user":manager},fields=["read","write","submit","share","everyone"])
    for grant in shares:
        if grant.read!=1 or any(grant.get(k) for k in ("write","submit","share","everyone")):
            raise ValueError("Synthetic item grant exceeds read-only scope")
    for room in ('TEST-01','TEST-02'):
        frappe.get_doc({'doctype':'Lifeline Room','code':room,'room_label':room,'capacity':2,'readiness':'READY'}).insert()
    if any(frappe.db.count(name) for name in COUNTED): raise ValueError('Fixture is not financially empty')
    frappe.db.commit()
    write_config(path,{'lifeline_accounting_fixture':{'company':COMPANY,'customer':CUSTOMER,'item':ITEM,'income_account':income,'receivable_account':receivable,'cash_account':cash,'cost_center':cost_center,'cash_mode':modes['CASH'],'rate_minor':'1500'},'lifeline_bank_fixture':{'account':bank,'mode':modes['BANK']}})
    print(json.dumps({'classification':'SYNTHETIC_FIXTURE','company':COMPANY,'rooms':2,'currency':'USD','release_authorized':False}))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--sites-path',type=pathlib.Path,required=True);parser.add_argument('--phase',choices=('roles','fixture','counts'),required=True);parser.add_argument('--complete-native-setup',action='store_true');args=parser.parse_args()
    if args.complete_native_setup and args.phase!='fixture': raise ValueError('Native setup applies only to fixture phase')
    path=config_path(args.sites_path);cfg=json.loads(path.read_text())
    if type(cfg.get('lifeline_synthetic_demo')) is not int or cfg['lifeline_synthetic_demo']!=1:
        raise ValueError('Synthetic opt-in required')
    import frappe
    frappe.init(site=SITE,sites_path=str(args.sites_path.resolve()));frappe.connect();frappe.set_user('Administrator')
    try:
        if 'erpnext' not in frappe.get_installed_apps(): raise ValueError('Native ERPNext required')
        if args.phase=='roles': setup_roles(frappe)
        elif args.phase=='fixture':
            if 'lifeline_hospitality' not in frappe.get_installed_apps(): raise ValueError('Native app required')
            setup_fixture(frappe,path,args.complete_native_setup)
        else:
            counts={name:frappe.db.count(name) for name in COUNTED}
            print(json.dumps({'classification':'INDEPENDENT_CONNECTION_ROLLBACK_READBACK','counts':counts}))
            if any(counts.values()): raise ValueError('Unexpected committed transaction data')
    finally:
        frappe.db.rollback();frappe.destroy()

if __name__=='__main__':main()
