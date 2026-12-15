# Peachline

[Timetable search](https://peachline.voronio.com) · [iPhone](ios) · [FastAPI and worker](api) · [Architecture](docs/architecture.md) · [Operations](docs/search.md)

Peachline helps commuters find a direct train and inspect its scheduled stops. Public search has no account, billing, alerts or live running status. Missing departures never establish cancellation. Coverage depends on operator, date and source. See the [data inventory](docs/search.md) before relying on a timetable.

## Run from the root

| Command | Requirements and outcome |
| --- | --- |
| `scripts/dev search` | Docker. Open http://127.0.0.1:8811 after the first feed loads. Downloads timetable archives into the temporary container. |
| `scripts/dev preview` | Mac, Xcode 26+ and iPhone runtime. Launch PeachlinePreview against the public HTTPS service. |
| `scripts/dev lab` | Launch the offline alarm Lab in Simulator. |
| `scripts/dev full` | Docker Compose. Start a private development database, worker and API on port 8810. Follow [API setup](api/README.md) for feeds and credentials. |
| `scripts/check quick` | Git and Python 3.9+. Architecture, regression tests, shared icon and client drift. |
| `scripts/check` | Docker, uv and Python. Adds disposable PostgreSQL, migrations, lint, typing, integration, dependency audit and Playwright. On macOS also runs Xcode Release, Lab and simulator tests. |
| `ios/Scripts/build` | Follow the iOS Actions build for a clean pushed commit with gh and download its simulator apps and screenshots. |

Open `ios/RailNudge.xcodeproj` and choose **PeachlinePreview** and a physical iPhone for development signing. Select a team under Signing & Capabilities. Keep local settings in ignored files. Use **Add a train → From** and select a timetable. Try Zürich HB to Bern in the Swiss timetable around 09:00. Choose a result to inspect stops. The selected server is independent of the Mac. The app does not configure automations.

The service owns [OpenAPI v1.0.0](api/openapi.json). Make API and generated client changes in one pull request. From the root run `(cd api && uv run python -m rn.contract > openapi.json) && (cd ios && python3 Scripts/generate.py)`. Review the diff. Only the three public read operations are enabled in timetable mode.

## Release boundaries

CI publishes the search image on tested main pushes. Deployment is a separate release with verification of the full main SHA and a real search. The [full service](api/docs/OPERATIONS.md) needs its own infrastructure and approvals. Use [phone tests](ios/Release/PhoneTests.md) and the [review checklist](ios/Release/Review.md) before distribution. App Store name availability, seller details, subscriptions, provider contracts and cancellation coverage require confirmation.
