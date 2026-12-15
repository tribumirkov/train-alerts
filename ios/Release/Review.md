# Review preparation

Use the designated organization team and verify its legal seller name in App Store Connect. Never submit PeachlinePreview. Hold submission until a working live corridor, full backend access, Apple identifiers, published support and privacy pages, and physical evidence are available. Confirm [App Review Guidelines](https://developer.apple.com/app-store/review/guidelines/) including 2.1, 3.1.2, 4.8 and 5.1.1 at submission. Submit the first subscription and review screenshot with the build. Do not send the Lab binary or use local StoreKit configuration for review.

## Notes for App Review

Peachline checks a selected direct departure once at the requested time. It can notify the user if a cancellation is reported. It does not continuously monitor a train. The optional alarm is a separate, later local AlarmKit alarm. It depends on a user-created personal automation, a network connection and permissions. You can try an alarm offline in Settings → Test alarm. Select +2 minutes and Schedule test alarm. You can cancel it in the same section.

Browsing and alarm tests require no account. Select Add a train, choose stations and a departure time, and select a supported departure. Sign in with Apple to save a watch. The first conclusive check is free. Once used, open a covered train in the editor to see Peachline Plus. Restore, Manage subscription and Delete account are in Settings. Deleting your account does not cancel an Apple subscription.

Before submission insert a current supported sample, valid date range, coverage scope, review access instructions and support contact. Provide a review video of the notification and separately the locked automation. Arrange a genuine conclusive check or review account access acceptable to Apple. Do not add a production entitlement bypass.

## Build and TestFlight

1. Confirm name availability. Register the final bundle IDs and enable Sign in with Apple and Push Notifications on the shipping ID. Create separate sandbox and production server stacks. Set API_HOST, DEVELOPMENT_TEAM and any bundle changes in the correct configuration. Check signed entitlements. Delete stale Local.xcconfig overrides. Set a new build number.
2. Run Scripts/bootstrap and Scripts/ci with full Xcode. Review iOS SDK signatures. Test actual Apple Sandbox on device with the ordinary RailNudge scheme and the scheme StoreKit configuration set to None. Verify pending, cancellation, restore, renewal, expiry, refund, retry, grace, purchase binding and server notification replay.
3. For TestFlight use an isolated HTTPS sandbox billing server with PUSH_ENV=Production, development server APPLE_ENV=Sandbox and distributed production APNs signing. Production App Store binaries must use the live host and production billing. Recheck App Store review sandbox routing with Apple before submission. Never share stores or transaction ledgers between environments.
4. Only with distribution certificates and provisioning ready, run `xcodebuild -project RailNudge.xcodeproj -scheme RailNudge -configuration Release -destination 'generic/platform=iOS' -archivePath build/RailNudge.xcarchive archive DEVELOPMENT_TEAM="$TEAM" API_HOST="$API_HOST"`. Inspect the archive in Organizer. Validate, then request approval before any upload, external testing or submission.
5. Collect current screenshots for every release locale and device size required in App Store Connect. CI attachments are simulator evidence, not final marketing images. Use real supported results and redact identifiers. Verify text length, accessibility, dark mode and localized prices on a physical device.

## Data inventory for disclosure review

| Data | Purpose | Retention and deletion |
| --- | --- | --- |
| Pseudonymous Apple subject, revocable encrypted Apple token, account UUID | Identity, deletion and binding purchases | Until account deletion |
| Stations, time, weekdays, chosen train and segment | Execute watches | Until watch or account deletion |
| Device token, hashed credentials, delivery and alarm status | Notification delivery and alarm lookup | Device rows age out after 90 days of inactivity, results after 30 days |
| Product status, original transaction ID, expiry, free ledger | Access and double-use prevention | Account lifetime |
| Search terms and request address | Browse and limit misuse | No application search history. Short-lived address digest buckets. Check host and proxy logs. |

No advertising, exact location, cross-app tracking or third-party analytics. No third-party iOS packages. Review Apple privacy labels for user ID, device ID, purchases and user content. Assess inferred location and search history based on actual deployed processing. Confirm the required-reason API declaration for first-party UserDefaults. Review encryption declarations and backup policy with owner.
