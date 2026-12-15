# Peachline
Train Cancellation Alerts for iPhone, iOS 26+. Paired with [the service](../api) v1.0.0. This is a prerelease build. Name and identifiers need owner confirmation.

The iPhone and Lab app labels are **Peachline** and **Peachline Lab**. The project, schemes, bundle IDs and product ID retain their existing identifiers. Confirm the name in App Store Connect before release. See [visual identity and artwork](Release/Artwork.md).

## Automated iOS builds

Open or update a pull request to build and test Peachline on GitHub. Run `./Scripts/build` from the same commit to follow the build and download verified simulator apps and screenshots. Use `./Scripts/build check` for fast local checks or `./Scripts/build lab` to launch Lab with full Xcode. See the [build guide](Release/Builds.md) for manual runs, Simulator and local archiving.

## Xcode setup

Install Xcode 26 or newer, an iOS simulator and XcodeGen. Run `./Scripts/bootstrap && open RailNudge.xcodeproj`. Select **RailNudgeLab** for an offline alarm test. Choose a development team for device builds. The project includes separate production and Lab targets. The Lab is never an App Store target. Run `Scripts/ci` on a Mac with full Xcode for simulator and unsigned device builds. No third-party runtime packages.

Set API_HOST (host only) and DEVELOPMENT_TEAM in ignored Config/Local.xcconfig. Configure signing identifiers, APNs and Sign in with Apple in your own developer team before testing production. Debug browses https://peachline.voronio.com by default. PeachlinePreview always uses this read-only service and has no Apple account capabilities. Release remains unconfigured by default. Avoid a staging override in Release. Use RailNudgeStore only for local StoreKit testing. Local test transactions do not grant server access.

To update the pinned client, run `python3 Scripts/generate.py` here after changing [the API contract](../api/openapi.json). Review and commit both together.

## Release materials

- [Phone and locked Shortcut tests](Release/PhoneTests.md)
- [Localized listing and Plus pricing](Release/Metadata.md)
- [Review instructions, build checklist and data inventory](Release/Review.md)
- [Support](Release/Pages/support.html), [privacy](Release/Pages/privacy.html) and [terms](Release/Pages/terms.html) are unpublished drafts.

## Platform references

[AlarmKit scheduling](https://developer.apple.com/documentation/alarmkit/scheduling-an-alarm-with-alarmkit) handles fixed local alarms. The user must [create their own Shortcuts automation](https://support.apple.com/guide/shortcuts/add-automations-apdfbdbd7123/ios). [Background pushes](https://developer.apple.com/documentation/usernotifications/pushing-background-updates-to-your-app) are unsuitable as a reliable wake trigger. [StoreKit](https://developer.apple.com/documentation/storekit) provides localized offers, verified transactions and restoration. Only the server grants continued checks.
