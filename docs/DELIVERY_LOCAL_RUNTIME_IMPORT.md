# Local retained runtime import — internal staging only

Use an independently authorized, dedicated idle Linux amd64 Docker host. Never use a shared or production Docker daemon. Verify the recovery receipt against the GitHub/GitLab checkpoint before proceeding. The CLI accepts only the exact retained 5,092,513,841-byte B2 baseline, not the temporary rollback target. Use an already recovered private local package; this tool performs no B2 download.

Place the recovered `internal-pair.zip` in a canonical owner-only directory (0700), file mode 0600, and provide the verified retention receipt. First inspect without touching Docker:

    python3 ci/local_runtime_importer.py /private/staging/internal-pair.zip /private/evidence/b2-runtime-retention.json

Only on the authorized dedicated idle daemon, explicitly request local image import:

    python3 ci/local_runtime_importer.py /private/staging/internal-pair.zip /private/evidence/b2-runtime-retention.json --import-internal-into-dedicated-daemon

The tool checks the retained archive size and digest, the complete ZIP manifest, every member digest, and Docker config/layer identities before invoking Docker. It rejects existing containers or volumes, candidate IDs, and conflicting tags; it uses only the local Unix socket. Reserve adequate local disk for both unpacked images and never run another operator's actions concurrently with this import. If an import fails, inspect the dedicated daemon; the importer does not automatically delete any image, container or volume.

PASS_SCOPED means only local image registration. It does not provision a property, start services, install a production site, establish native financial recovery, or authorize distribution. Existing synthetic-only safeguards are unchanged. The archive admission is regression-tested with synthetic Docker archives; the exact retained pair was independently reimported by prior CI, not by this new CLI. Physical host execution remains required.
