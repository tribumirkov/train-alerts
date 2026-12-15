# Peachline API

Self-hosted snapshot checks for [Peachline for iPhone](../ios). Compatible with the v1.0.0 contract in openapi.json. Prerelease. No paid cancellation corridor is enabled by default.

## Start

Install Docker with Compose. Run `./ops/bootstrap` to generate local secrets, migrate a private PostgreSQL database and start the API and worker on loopback. Run `docker compose exec worker python -m rn.probe FR --download --live --station Paris` to build a French timetable. Try `curl 'http://127.0.0.1:8810/v1/stations?q=Paris'`. Run `./ops/smoke` to verify readiness and authorization. Stop with `docker compose down` without removing volumes.

## Develop

Use Python 3.12+ and uv. Run `uv sync --frozen` and `./ops/test`. The latter starts a disposable test database and checks migrations, billing, scheduling and data contracts. Use `uv run python -m rn.contract > openapi.json` after API changes. Regenerate the client with `(cd ../ios && python3 Scripts/generate.py)`. The service and generated client both check drift in CI.

Review [coverage](docs/COVERAGE.md), [operations](docs/OPERATIONS.md) and [Apple setup](docs/APPLE.md) before enabling external access. The production image omits the development provider. CI only publishes the [search image](../docs/search.md).
