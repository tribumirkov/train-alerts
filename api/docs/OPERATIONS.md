# Self-hosting runbook

## Preconditions

This runbook covers the full stateful service. The [stateless search deployment](../../docs/search.md) uses a separate image. Obtain explicit target approval, Linux host, SSH host key, non-root deployment user, repository access, public DNS name, TLS contact, firewall policy, system timezone and NTP, backup destination and retention owner, monitoring destination, Apple and rail rights. Use supported Docker Engine with Compose v2. Budget disk for GTFS extractions, database, backups and image rollback. One host per environment. One shared local filesystem for feed locks and atomic swaps. Never share application secrets, device registrations, database, volumes or APNs keys across environments.

## Installation on the approved host

Clone privately into an empty directory as the deployment account. For staging use Sandbox and the staging domain. Copy the example once and keep it outside version control. The local bootstrap creates random database and token encryption secrets only when absent. Secrets are bind mounted under the protected secrets directory. Back them up encrypted separately. Do not expose Docker control access, PostgreSQL, metrics or the loopback API.

```sh
git clone https://github.com/tribumirkov/train-alerts.git
cd train-alerts/api
umask 077
test -e .env || cp .env.example .env
./ops/bootstrap
docker compose ps
./ops/smoke
```

Install Apple keys as in [Apple setup](APPLE.md). Set DOMAIN to a bare hostname, TRUST_COMPOSE_PROXY=1, APPLE_ENV and PUSH_ENV for this stack. Leave BUILD_TARGET unset for production. The API trusts forwarded addresses only from the internal Compose proxy. Verify proxy headers with staging traffic. PostgreSQL has no published port. API host port 8810 is loopback-only. Permit external 80/443 only and administratively limited SSH. Allow outbound HTTPS to approved feeds and Apple, including Apple certificate status checks. Bring up the edge only with target authorization and DNS ready.

```sh
docker compose --profile https config --quiet
docker compose --profile https up -d --build
BASE="https://$DOMAIN" ./ops/smoke
curl -fsS http://127.0.0.1:8810/metrics
```

Export DOMAIN in the shell for the smoke command. Caddy manages TLS using its own volumes. External /metrics and /openapi.json are denied. Use a request size cap, rate control at the host edge, no access logging and encrypted volumes. Restrict Unix access to the app data and Docker socket. Container UID 10001 requires read permission on its own files. The app database role has DDL rights for Alembic, no superuser privileges. Further separate the migration role before a multi-operator deployment. Run a privacy and penetration review before accepting personal data.

## Feeds and scheduler

Start with empty approvals. See [coverage](COVERAGE.md). Use `./ops/refresh FR` and review the service-day range and published revision. In production schedule refresh with the host's systemd timer or orchestration scheduler, one import per source, never per user. Refresh SNCF on each new daily publication and before expiry. Swiss CH_STATIC_URL must point to the exact paired resource. Stage imports separately and switch at the published cutover. Rebuild on every revision. Never refresh the modified time to bypass a stale schedule. Allow time for large downloads, indexing and disk usage. Only one importer per market. A file older than 24 hours disables checks even between publications, so revalidate current pairing daily. The worker deliberately cannot select or approve a new cross-border source by itself.

Postgres owns check and push queues. A 21-day horizon refreshes every six hours. One worker or several same-host workers claim with SKIP LOCKED, 25-second leases, random retry delays, five attempts, and a check deadline at the earlier of two minutes or departure. Account locks serialize edits, credit and final decisions. One result has one ledger entry and one outbox item per enabled device. The device reads existing outcomes. APNs acceptance is separate from arrival. A crash after sending and before commit may resubmit an identical collapse ID. APNs cannot guarantee exactly-once presentation. No post-departure retry. Pausing remotely cannot unsend a push or instantly undo an offline local alarm.

Scrape /metrics from the host only every 15 seconds. Load ops/alerts.yml into Prometheus, configure Alertmanager routing and test paging in staging. Counters track worker, result, push and store outcomes without account labels. Check rail_source_age during active checks against 90 seconds CH and 180 FR. Idle caches naturally age. /health proves liveness. /ready requires a recent worker database heartbeat. Compose logs rotate at 10 MB × 4 files. On alert inspect database connectivity and disk, credential expiry, clock drift, source revisions and queue lag. Revoke the relevant approval on mismatches, restore service, check unknown rates and verify zero obsolete sends. Do not log request bodies, tokens, Apple payloads, commute details or query strings.

## Backup, restore, update and rollback

```sh
./ops/backup /secure/rail-before.dump
./ops/restore-test /secure/rail-before.dump
docker compose stop -t 45 worker api
git fetch origin main
git merge --ff-only origin/main
./ops/bootstrap
./ops/smoke
```

Run daily encrypted off-host backups with approved access, retention and deletion procedures. The backup script writes a private custom-format dump. Encrypt before transferring and rotate it according to the agreed policy. Restore-test creates a separate temporary database, restores with errors fatal, checks schema and occurrence reads, then drops only that temporary database. Local restore was exercised on an empty migrated database and a synthetic database with nine occurrences. Perform a staging failover drill before launch. Rebuild timetable indexes separately.

Record the previous commit with git rev-parse HEAD before updating. Roll back by building that commit in an isolated worktree against a compatible schema. For incompatible schemas restore into a new database with `docker compose exec -T db createdb -U postgres rail_recovery` then `docker compose exec -T db pg_restore -U postgres --exit-on-error -d rail_recovery < /secure/rail-before.dump`. Grant the rail role schema access, point the secret database URL at rail_recovery, verify account deletion replay, Apple status and elapsed jobs with the worker offline. Keep the failed volume intact. Approve cutover before resuming the worker. Never blindly replay pushes or downgrade across live data. CI does not deploy.

## Optional Linux timers

Adapt the example service user and working directory to the approved host. Membership in the Docker group grants host-level power, so restrict the deployment account. After testing in staging, install ops/railnudge-*.service and ops/railnudge-*.timer into /etc/systemd/system and run systemctl daemon-reload. The timetable timer performs one shared import twice daily, independently of check execution. Enable only approved sources with a verified release cadence. For France, run `systemctl enable --now railnudge-refresh@FR.timer` after confirming quota. For CH use a separate operator-verified release and cutover process. Never point an automatic timer at a permanently pinned historical Swiss URL.

Install age and set BACKUP_DIR and AGE_RECIPIENT in protected /etc/railnudge-backup. Use a private, encrypted filesystem for temporary plaintext dumps. The recipient must be a verified public encryption key whose recovery key is held separately. Test `systemctl start railnudge-backup.service` then `systemctl enable --now railnudge-backup.timer`. Replicate only encrypted files to approved off-site storage and set retention there. On a private recovery host, run `age -d -i "$RECOVERY_KEY" -o "$PRIVATE_DUMP" "$ENCRYPTED_BACKUP"` before a restore drill. Test against a copy, then securely dispose of plaintext. These example units are not installed by bootstrap.
