# Rail data review · 12 December 2026

No route is approved for paid checks. A successful timetable query or receipt of a feed is insufficient evidence of date-specific cancellation coverage. An enabled corridor requires operator approval, rights review, positive observations of actual cancellation semantics, stop matching, freshness and reinstatement tests. There are no national coverage claims.

| Market and scope | Timetable evidence | Current cancellation evidence | Gate and next action |
| --- | --- | --- | --- |
| Germany, DB InfraGO heavy rail | Implemented OpenStation NeTEx name → EVA and OpenBoards scheduled departure query, tested with synthetic XML and JSON | Board includes cancelled boarding and via flags, also replacement and additional calls. No live credential. No reliable source age or end-to-end coverage established | Disabled. Subscribe to both products. Verify rights, scheduling horizon, freshness, transfer area and completeness of via stops before adding a dated evidence implementation |
| Switzerland, SKI contributing operators | Downloaded and indexed 2026 and 2027 GTFS. Verified dated rail queries | Trip Updates require a bearer key and paired static. Up to three hours for reporting operators, changes only | Disabled. Obtain key, check reporting list for each corridor and validate version cutover with live observations |
| France, SNCF Voyageurs TGV / Intercités | Matched Paris Gare de Lyon → Lyon Part Dieu, 6607 at 09:00 on 14 December in the 11 December GTFS | Public Trip Updates decoded multiple times, including a sample aged 7 seconds. No observed confirmed live cancellation test. Published window 60 minutes | Disabled pending scope, route-class verification and end-to-end check. Never offer an earlier snapshot via this feed |
| France, TER, Transilien, regional and other operators | Selected services may be present | National real-time commitment excludes these cases | Obtain the regional authority feed, e.g. IDFM, and separate permissions |
| Italy, STA / altoadigemobilità, South Tyrol | Official GTFS contained 17131 at 09:01 Bolzano → Merano on 12 December. No matching 14 December rows in the sampled window | Official Trip Updates parsed. A 26-entity sample did not join the indexed rail trips. No proven train cancellation scope | Timetable only. Obtain STA confirmation of operator, lead, quotas, coverage, dataset pairing and cancellation conventions. No runtime switch enables this market for billing |
| Italy, Trenitalia / Italo | Suppliers listed by NAP. No licensed nationwide data connection | No validated operational cancellation feed | Disabled. Request commercial NeTEx and SIRI access terms or licensed operator alternative |
| International | Direct services can be matched within one timetable across borders, using one source's own stop namespace | No validated cross-provider handover | No stitching by train number. Require explicit mapping, consistent service day, direct evidence through selected endpoints and separate route approval |

## Access and attribution

- [OpenBoards](https://developers.deutschebahn.com/db-api-marketplace/apis/product/open-boards) v1.0.3 has a 10 request/second plan. The API uses DB-Client-ID and DB-Api-Key, the vendor JSON media type and a two-hour window within its eight-hour request limit. This window says nothing about forecast lead. [OpenStation](https://developers.deutschebahn.com/db-api-marketplace/apis/product/open-station/api/262617) has separate terms. The name request is opt-in and locally capped at one per second. Confirm the subscribed quota before enabling. [DB InfraGO migration](https://www.dbinfrago.com/web/aktuelles/kund-inneninformationen/kund-inneninformationen/2026-kw47-einfuehrung-openboards-api-14054322) started in November 2026 with Timetables shutdown planned around mid-2027. Do not start a new Timetables integration. Confirm board terms with DB InfraGO before paid use, cache or redistribution. Do not assume the OSM exception applies. No DB response cache.
- Swiss [static 2027](https://data.opentransportdata.swiss/en/dataset/timetable-2027-gtfs2020), [Trip Updates](https://data.opentransportdata.swiss/en/dataset/gtfsrt), [cookbook](https://opentransportdata.swiss/de/cookbook/realtime-prediction-cookbook/gtfs-rt/) and [terms](https://opentransportdata.swiss/en/terms-of-use/). Open data may be processed and published. Cite opentransportdata.swiss, publish processed output under your own name and update as frequently as source data. Review exceptions, contracts and holiday interruptions. [Limits](https://opentransportdata.swiss/en/limits-and-costs/) list five GTFS-RT requests/minute/key. Use binary responses only, shared 30-second cache, two polls/minute maximum under normal operation. Match Monday/Thursday 15:00 local cutovers and exceptional releases explicitly. OJP is unnecessary for direct scheduled joins and has separate terms. Never assume a bundled redistribution right for third-party data.
- [SNCF Voyageurs via the French NAP](https://transport.data.gouv.fr/datasets/horaires-sncf) publishes rolling GTFS, Trip Updates, Service Alerts and beta SIRI ET/SX. Cite SNCF Voyageurs, transport.data.gouv.fr, source version and [ODbL](https://opendatacommons.org/licenses/odbl/1-0/). Review the NAP special conditions and share-alike or database-offer obligations before making a derived database public. Commercial reuse under ODbL does not remove these obligations. No API key for sampled feeds. No numerical quota verified. Poll Trip Updates at most every two minutes. Static schedules may already incorporate disruption plans from 17:00 the preceding day. Service Alerts and SX train numbers alone are ambiguous. SIRI ET has a similar lead window and is not an implemented fallback.
- [Italian NAP](https://www.cciss.it/nap/mmtis/public/en/static/multimodal) is a catalogue. [Open Data Hub](https://gtfs.api.opendatahub.com/v1/dataset) independently lists STA static GTFS and [real-time resources](https://gtfs.api.opendatahub.com/v1/realtime) with a [published API](https://gtfs.api.opendatahub.com/v1/apispec). Public static metadata indicates CC0, allowing commercial copying and redistribution. Credit STA and Open Data Hub Südtirol. Check linked endpoint terms independently under the [licensing guidance](https://docs.opendatahub.com/licensing/). No key used for the probes. No contractual quota verified. Two-minute internal throttle for diagnostic use only.

## Read-only probes

Run from the API repository after uv sync. Date means local boarding date. Supply a name first, then use an exact ID from the results. CLI output may include public journey details. Keep real commute probes and raw responses out of Git.

```sh
uv run python -m rn.probe FR --download --live --station Paris
uv run python -m rn.probe FR --date 2026-12-14 --time 09:00 --station FR:StopArea:OCE87686006 --destination FR:StopArea:OCE87723197
uv run python -m rn.probe IT --download --live --station Bolzano
uv run python -m rn.probe IT --station IT:Parentit:22021:468 --time 10:00 --date 2026-12-12
uv run python -m rn.probe CH --import-zip "$PAIRED_GTFS_ZIP" --station Zürich --live
uv run python -m rn.probe CH --date "$DATE" --station "$CH_STATION" --time 08:00 --live
uv run python -m rn.probe DE --date "$DATE" --station Berlin --time 08:00
uv run python -m rn.probe DE --date "$DATE" --station "DE:$EVA" --time 08:00 --live
```

Supply CH_TOKEN_FILE, DB_CLIENT_FILE and DB_KEY_FILE outside Git. Set OPEN_STATION=yes after subscribing. For Compose use lowercase filenames under secrets/app. CH_STATIC_URL is the exact current HTTPS resource link. The static importer skips unsupported frequency trips, resolves parent stations and filters rail route types. It uses local SQLite indexes on the shared feeds volume, atomically replaced on successful import. PostgreSQL owns all user and execution state.

## Approval procedure

1. Confirm rights for paid snapshots, attribution, local cache duration, delivered alerts, user-visible history, database distribution and incident reporting. Record operator, exact route and endpoints, operator class, effective interval, source revision, quotas and approval outside Git.
2. With no enabled approvals, compare scheduled trips on several dates to real statuses. Check cancellations, reinstatements, omitted records, skipped endpoints, duplicates and daylight changes. Local files data/stations.json can map names, countries, locality and aliases by exact source ID. Do not merge distinct stations on name alone.
3. Place a reviewed JSON array at /app/data/approved.json, atomically, on the shared volume. Each row has source, operator, route, origin, destination (empty means boarding only), class (TGV or IC in FR) and until (UTC ISO timestamp). Match exact API values. Only CH and FR can pass this gate. Approval expiry must cover the whole boarding day. Remove the row to disable the corridor. Never use a wildcard or import watcher-supplied rules as approvals.
4. The worker polls per market with process-shared file locks. [GTFS realtime reference](https://gtfs.org/documentation/realtime/reference/) governs semantics. It requires fresh full snapshots, exact trip ID on the newly resolved service date and explicit endpoints. CANCELED and SKIPPED at either selected endpoint can alert. Intermediate skipped stops stay silent. A newer full snapshot replaces old cancellations. DELETED, differential feeds, conflicting, stale, absent and unsupported records remain unknown. Only explicit scheduled endpoints yield a clear result. The application does not infer a handover or validate a trip on number alone. Times follow GTFS noon-minus-12-hours. Ambiguous civil check times require attention. Only explicit negative service exceptions prove non-running here. Other absences are unknown. See tests/test_service.py for synthetic, non-personal examples.

## Observations on 12 December

A subsequent FR feed with 545 updates matched 434 trip identifiers in the rail index. This ID-only comparison cannot establish cancellation coverage. In South Tyrol the default representation was JSON. Requesting the documented application/x-protobuf format returned 26 updates aged 13 seconds. The 2027 Swiss timetable published on 10 December loaded for future service dates. Offline tests cover both directions of the decision, negative exceptions, new trip IDs and skipped endpoint handling. Direct cross-border approval and all actual cancellation deliveries remain unverified.

Synthetic decision shape, with no passenger or journey identifier:

```json
{"status":"cancelled","reason":"skipped","source":"CH","observed":"2030-01-07T05:00:00+00:00","age":0}
```
