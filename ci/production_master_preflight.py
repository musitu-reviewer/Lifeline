"""Read-only production master preflight. No live admission or posting.
The reader must be an authorized local ERPNext operator, not a public endpoint.
"""
from production_config_preflight import validate, require

def inspect_masters(cfg,site,timezone,read,roles):
    result=validate(cfg)
    require(site==cfg["site"] and timezone=="UTC","Native site or timezone mismatch")
    count=inspect_records(cfg["finance"],cfg["access"],read,roles)
    result.update(classification="SCOPED_NATIVE_MASTER_READBACK_NOT_ADMISSION",
                  native_master_readback="PASS_SCOPED",operator_role_readback="PASS_SCOPED",
                  master_count=count,production_admission=False,release_authorized=False,
                  permission_effective_tests="NOT_RUN",customer_binding="NOT_RUN",
                  production_application_path="NOT_QUALIFIED")
    return result

def inspect_records(f,a,read,roles):
    """Internal record comparison; never an admission decision."""
    company=f["company"]
    count=0
    def master(kind,name,expected):
        nonlocal count
        row=read(kind,name)
        require(isinstance(row,dict) and row.get("name")==name,"Missing or mismatched "+kind)
        require(all(row.get(k)==v for k,v in expected.items()),"Native "+kind+" mapping differs")
        count+=1
        return row
    master("Company",company,{"default_currency":"USD"})
    master("Price List",f["price_list"],{"currency":"USD","selling":1,"enabled":1})
    master("Item",f["item"],{"is_stock_item":0,"disabled":0,"is_sales_item":1})
    master("Cost Center",f["cost_center"],{"company":company,"is_group":0,"disabled":0})
    for key,kind,root in (("income_account",None,"Income"),("receivable_account","Receivable","Asset"),("cash_account","Cash","Asset"),("bank_account","Bank","Asset")):
        fields={"company":company,"account_currency":"USD","is_group":0,"disabled":0,"root_type":root}
        if kind is not None: fields["account_type"]=kind
        master("Account",f[key],fields)
    for key,kind,account in (("cash_mode","Cash","cash_account"),("bank_mode","Bank","bank_account")):
        mode=master("Mode of Payment",f[key],{"enabled":1,"type":kind})
        entries=mode.get("accounts")
        require(isinstance(entries,list) and all(isinstance(row,dict) for row in entries),"Missing native tender mappings")
        matches=[row for row in entries if row.get("company")==company]
        require(len(matches)==1 and matches[0].get("default_account")==f[account],"Native tender mapping differs")
    implicit={"All","Desk User","Guest"}
    for key,allowed in (("administrator_identity",{"System Manager"}),("reception_identity",{"Lifeline Reception","Accounts User"}),("manager_identity",{"Lifeline Manager","Accounts Manager"})):
        user=a[key]
        master("User",user,{"enabled":1,"user_type":"System User"})
        actual=roles(user)
        require(isinstance(actual,(list,tuple,set)) and all(isinstance(r,str) for r in actual),"Missing native role evidence")
        require(set(actual)-implicit==allowed,"Native operator roles differ from initial restricted profile")
    return count

def inspect_local(cfg,frappe):
    """Call only from an already authorized local bench session; no role switching.
    No document writes, customer data enumeration or credential access.
    """
    validate(cfg)
    actor=frappe.session.user
    require(actor==cfg["access"]["administrator_identity"] and "System Manager" in frappe.get_roles(actor),
            "Named authorized administrator session required")
    require(frappe.local.site==cfg["site"],"Native site mismatch")
    def read(kind,name):
        doc=frappe.get_doc(kind,name)
        doc.check_permission("read")
        return doc.as_dict()
    return inspect_masters(cfg,frappe.local.site,frappe.db.get_single_value("System Settings","time_zone"),read,frappe.get_roles)
