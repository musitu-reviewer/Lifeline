# Native production master preflight — read-only

This module is a prerequisite for a separately qualified production path, not an application admission switch.

Use the approved private configuration validated by `production_config_preflight.py`. From an already authorized local ERPNext administrative session, load the configuration privately and invoke `production_master_preflight.inspect_local(cfg, frappe)` using the named administrator. Do not expose this function as an HTTP endpoint, impersonate the administrator, or put property configuration in CI. It reads only the named native documents and checks their read permissions. It never creates, updates, submits, or cancels documents.

The initial contract requires a USD company, enabled selling price list, enabled non-stock selling item, leaf cost center, distinct enabled native accounts belonging to the company, native cash and bank tender mappings, and the named users' restricted initial role sets. It also verifies the admitted site and UTC database time setting. Extra roles fail closed pending a reviewed profile. The role check is not a proof of effective document permissions.

The result omits account and user names. The pure validator is tested using fictitious records; the live Frappe adapter requires an authorized staging session and has not been executed against Redsun. Before production activation, verify effective permissions, company/user restrictions, customer ownership, tariff approval, tax/fiscal handling, native financial transactions, concurrency, persistent recovery and the actual authorized configuration. Preserve the synthetic-only application guards until the separate production path passes these gates.

## Native compatibility evidence (18 December 2026)

Publisher rehearsal [50348675001](https://github.com/musitu-reviewer/Lifeline/actions/runs/50348675001) compared 13 actual native ERPNext master records and operator-role mappings without creating financial records or changing the recorded master counts. Exact rehearsal commit `6c8c44affc97c42c71f913d3ee4c4e99b9a1093caf25721d6b372a7ca9dcac71`; evidence artifact 17249008631, SHA-256 `ec73069d925c3d64ac8ab5b95d2aed052eab5c257c361d2407a4421ed8c094e3`. All 25 artifact file hashes were independently verified. The probe used a disposable synthetic administrator and the publisher image, not the retained production candidate or a named Redsun administrator. Actual customer configuration, effective permissions and production admission remain unqualified.
