# GitLab synchronization — staged for independent review

Source: https://github.com/musitu-reviewer/Lifeline.git
Destination: git@gitlab.com:musitu-intelligence-group/lifeline-github-mirror.git

This script synchronizes branches and tags only, verifies exact object IDs, refuses non-fast-forward changes, retains destination-only refs and does not alter protection settings. It uses atomic push; a rejected ref fails the entire run. No binaries, LFS objects, issues or CI artifacts are transferred by this script.

Before enabling the workflow, remove the reverse push mirror in GitLab. Provision a dedicated project-scoped write-enabled SSH deploy key through authorized secure account interfaces; do not place keys in source. Configure GitHub environment lifeline-backup to permit deployments from main only. Set environment secrets GITLAB_SYNC_SSH_KEY and GITLAB_SSH_KNOWN_HOSTS (independently verified GitLab host keys). Preserve independent review of workflow changes. If branch protection rejects the deploy key, stop and reconcile permissions with the owner; do not disable branch protection or force-push.

On an independently administered host, install Git and Bash, copy the independently reviewed sync.sh to a protected directory, configure a DIFFERENT restricted GitLab deploy key and verified known_hosts in its service account, and schedule the following with the host scheduler every 15 minutes using a single-instance lock:

bash /opt/lifeline-recovery/sync.sh https://github.com/musitu-reviewer/Lifeline.git git@gitlab.com:musitu-intelligence-group/lifeline-github-mirror.git

Configure strict SSH host verification and BatchMode for that service account, retain logs, alert on any nonzero exit, and never overwrite backups on failure. Source outage must leave GitLab refs untouched. Confirm the first run and compare all refs from both providers. GitHub scheduled runs are best-effort, not a guaranteed 15-minute RPO.

Local isolated tests exercised fast-forward updates, new branches, tags, backup-only branch retention, and all-or-nothing rejection of divergent branches in SHA-1 and SHA-256 repositories. Live remote authentication, protected refs, GitHub workflow and independent host are not yet qualified. No paid compute authorized.
