# Native production master preflight — read-only

This module is a prerequisite for a separately qualified production path, not an application admission switch.

Use the approved private configuration validated by `production_config_preflight.py`. From an already authorized local ERPNext administrative session, load the configuration privately and invoke `production_master_preflight.inspect_local(cfg, frappe)` using the named administrator. Do not expose this function as an HTTP endpoint, impersonate the administrator, or put property configuration in CI. It reads only the named native documents and checks their read permissions. It never creates, updates, submits, or cancels documents.

The initial contract requires a USD company, enabled selling price list, enabled non-stock selling item, leaf cost center, distinct enabled native accounts belonging to the company, native cash and bank tender mappings, and the named users' restricted initial role sets. It also verifies the admitted site and UTC database time setting. Extra roles fail closed pending a reviewed profile. The role check is not a proof of effective document permissions.

The result omits account and user names. The pure validator is tested using fictitious records; the live Frappe adapter requires an authorized staging session and has not been executed against Redsun. Before production activation, verify effective permissions, company/user restrictions, customer ownership, tariff approval, tax/fiscal handling, native financial transactions, concurrency, persistent recovery and the actual authorized configuration. Preserve the synthetic-only application guards until the separate production path passes these gates.
