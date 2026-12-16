"""Read-only receipt and shift exception evidence, not a financial authority.

The native reader is deliberately console-only on the disposable USD fixture.
No financial writes, customer data, provider or fiscal-status inference.
"""
from . import policy

LIMIT = 1000
PAYMENT_QUERY = '''SELECT pe.name AS payment,
        pe.paid_to_account_currency AS currency,
        pe.paid_from_account_currency AS party_currency,
        pe.received_amount AS received, pe.unallocated_amount AS unallocated,
        (SELECT COUNT(*) FROM `tabLifeline Receipt Intent` ri
         WHERE ri.payment=pe.name AND ri.copy_no=0) AS originals,
        (SELECT COUNT(*) FROM `tabLifeline Shift Payment` sp
         WHERE sp.payment=pe.name) AS shift_links,
        (SELECT COUNT(*) FROM `tabLifeline Shift Payment` sp
         JOIN `tabLifeline Shift` s ON s.name=sp.shift
         WHERE sp.payment=pe.name AND s.company=pe.company
           AND s.cash_account=%s) AS scoped_shift_links
        FROM `tabPayment Entry` pe
        WHERE pe.docstatus=1 AND pe.payment_type='Receive'
          AND pe.party_type='Customer' AND pe.company=%s AND pe.party=%s
        ORDER BY pe.name LIMIT 1001'''


def reconcile_receipts(rows):
    """Classify bounded same-currency native receipt facts without netting money."""
    if not isinstance(rows, list) or len(rows) > LIMIT:
        raise policy.Invalid('Receipt evidence outside bounded scope')
    findings, seen = [], set()
    for row in rows:
        if not isinstance(row, dict) or not {'payment','currency','received','unallocated',
                'originals','shift_links','scoped_shift_links'}.issubset(row):
            raise policy.Invalid('Incomplete receipt evidence')
        payment, currency = row['payment'], row['currency']
        if (not isinstance(payment, str) or not payment.strip() or len(payment) > 140
                or payment in seen or currency != 'USD'):
            raise policy.Invalid('Duplicate payment or unsupported fixture scope')
        seen.add(payment)
        received = policy.native_minor(row['received'])
        unallocated = policy.native_minor(row['unallocated'])
        if received <= 0 or not 0 <= unallocated <= received:
            raise policy.Invalid('Unexpected native allocation amount')
        originals, links, scoped = (row[k] for k in ('originals','shift_links','scoped_shift_links'))
        if any(type(n) is not int or n < 0 for n in (originals, links, scoped)) or scoped > links:
            raise policy.Invalid('Invalid native link count')
        def finding(code, **extra):
            findings.append({'payment':payment,'currency':currency,'code':code,**extra})
        if originals == 0:
            finding('MISSING_ORIGINAL_RECEIPT')
        elif originals > 1:
            finding('DUPLICATE_ORIGINAL_RECEIPT')
        if links == 0:
            finding('MISSING_SHIFT_LINK')
        elif links > 1:
            finding('DUPLICATE_SHIFT_LINK')
        if scoped != links:
            finding('SHIFT_SCOPE_MISMATCH')
        if unallocated:
            finding('UNALLOCATED_RECEIPT_REVIEW', amount_minor=str(unallocated))
    return sorted(findings, key=lambda f: (f['payment'], f['code']))


def native_receipt_report():
    """Read one statement snapshot of actual native vouchers and receipt/shift links.

    Unallocated receipts may be valid advances. Missing links are exceptions
    requiring review, not proof of theft, lost revenue, or provider settlement.
    """
    import frappe
    from . import api, accounting
    api._gate()
    if frappe.session.user != 'Administrator':
        frappe.throw('Qualification operator console required', frappe.PermissionError)
    cfg = accounting._config()
    # One bounded statement prevents different queries from seeing different
    # receipt/link states. Count originals only; legitimate marked copies do
    # not increase the original count. No mutation or external side effects.
    rows = frappe.db.sql(PAYMENT_QUERY,
        (cfg['cash_account'], cfg['company'], cfg['customer']), as_dict=True)
    if any(row['party_currency'] != row['currency'] for row in rows):
        raise policy.Invalid('Cross-currency receipt allocation not qualified')
    findings = reconcile_receipts(list(rows))
    return {'classification':'SCOPED_SYNTHETIC_NATIVE_RECEIPT_READBACK',
            'company':cfg['company'],'payments_examined':len(rows),
            'payment_ids':[row['payment'] for row in rows],
            'findings':findings,'provider_settlement':'NOT_ESTABLISHED',
            'physical_receipt_delivery':'NOT_ESTABLISHED',
            'release_authorized':False}
