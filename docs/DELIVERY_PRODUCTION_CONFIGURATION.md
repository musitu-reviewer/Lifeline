# Production configuration preflight — internal, not admission

The currently retained runtime is synthetic-only. This offline preflight validates a future customer configuration's shape without connecting to a database, changing application guards, provisioning users, storing actual credentials, or enabling live transactions.

Run locally with Python 3:

    python3 ci/production_config_preflight.py /private/path/property-configuration.json

Use the field contract in `ci/test_production_config_preflight.py` as an example only. The example is fictitious, not Redsun's data. Keep real configuration metadata private; never commit it or put it in public CI. Replace example values using the actual property owner's approved site and ERPNext masters, named operator identities, and independent recovery custodian. Include only non-secret custody identifiers, never the underlying credentials.

The scoped initial proposal uses USD, UTC database timestamps and Africa/Harare business-day boundaries. Other currencies, time handling and deployment topologies require separate engineering qualification. Keep external tools and provider payments disabled until specifically qualified. Tax and fiscal references must be supplied by authorized financial reviewers; the validator does not determine the correct tax treatment or fiscal obligations.

The output contains image IDs and a canonical configuration SHA-256, not the account names or operator emails. PASS_SCOPED means the declared shape passed only. Actual native master ownership, permission and currency checks, site isolation, fiscal and privacy review, verified custody and approvals, a separately qualified production application path and installer, and actual customer acceptance are still required. A reference string is not proof that an approval exists.

Do not remove the synthetic gate or use this tool as authorization to post actual guest or financial records.
