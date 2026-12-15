# Working on Peachline

Keep the iPhone client, backend and contract together. Follow [architecture policy](docs/architecture.md) and the [interface guide](docs/UX.md). Run `scripts/check quick` while editing and `scripts/check` before release. Use small feature branches and reviewed PRs. Avoid unexplained dependency, workflow and generated file changes.

This repository is public. Never add private histories, infrastructure inventory, contact details, personal itineraries, upstream archives, provisioning profiles, team IDs, user credentials, signing keys, API secrets or real device tokens. Review the staged diff and run `gitleaks git --staged --redact`. Keep secrets in ignored files. Do not expose development routes or generated test data on the public host.

An authorized merge to main includes deploying peachline through Kamal and verifying production unless the owner explicitly holds the release. Consult the owner's current ~/localdev/DEPLOYMENT.md or the approved private incubator runbook. Verify registered image, host, CI, release state, revision and a read-only result. Never use an owner SSH key. Deploy only the stateless search image. Changing the live feature set, publishing to Apple and changing project visibility need separate authorization.
