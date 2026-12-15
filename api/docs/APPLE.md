# Apple integration and staging

Use a distinct stack and keys per environment. Confirm bundle and product identifiers before registering anything. No certificates, device tokens or Apple accounts belong in this repository. Follow [Apple Server Library](https://github.com/apple/app-store-server-library-python), [Server Notifications](https://developer.apple.com/documentation/appstoreservernotifications), [APNs requests](https://developer.apple.com/documentation/usernotifications/sending-notification-requests-to-apns) and [account deletion](https://developer.apple.com/documentation/technotes/tn3194-handling-account-deletions-and-revoking-tokens-for-sign-in-with-apple).

| Input | Value |
| --- | --- |
| BUNDLE, TEAM | Actual iPhone app ID and developer team |
| SIGNIN_ID and secrets/app/signin_key | Sign in with Apple key ID and private p8 contents |
| APNS_ID and secrets/app/apns_key | Environment-specific push key ID and p8 contents |
| STORE_ID, STORE_ISSUER and secrets/app/store_key | In-App Purchase signing key ID, issuer UUID and p8 contents |
| APPLE_ID and secrets/app/roots/*.cer | Numeric production App Store app ID and verified DER roots from [Apple PKI](https://www.apple.com/certificateauthority/) |
| secrets/app/vault_key | Generated Fernet key. Keep it stable and backed up |
| APPLE_ENV, PUSH_ENV | Sandbox, Sandbox for development. Sandbox, Production for TestFlight. Production, Production for App Store |
| secrets/app/ch_token, db_client, db_key, open_station | Optional operator-authorized rail credentials and opt-in flag |

Create the subscription in one group with a one-month billing period, ID com.railnudge.plus.monthly. No Family Sharing. Set up separate App Store Server Notifications V2 URLs ending in /v1/apple/notifications. Verify a TEST notification, renewal and refund in the sandbox. Never accept unverified local StoreKit purchases. Match JWS bundle, Apple environment, product, ownership, account UUID and original transaction. The app finishes transactions after successful server reconciliation. Expiration and revocation are enforced at settlement. Grace requires signed renewal data. Billing retry alone confers no entitlement. Reconciliation checks one stale account per maintenance pass. Monitor backlog and scale before enabling many subscribers. An entitlement older than six hours fails closed. Re-enable paused watches explicitly. Test new original transaction chains and deletion with active subscriptions before release. Migrating a purchase to a newly created account is not automated.

Sign-in challenges are single use with five-minute expiry. Access lasts 15 minutes. A refresh rotates both opaque tokens with a 30-day refresh lifetime. Sign-out invalidates all device and session credentials. Revoke the encrypted Apple refresh token on deletion. If Apple revocation is unavailable, deletion proceeds and the client instructs manual revocation. Test sign-in revocation, key rotation and session expiry on hardware. Device credentials are separate, hashed at rest and valid only for their own due results and alarm acknowledgments. Never interpret an acknowledgment as proof a person woke up.

## Isolated integration

`./ops/test` creates a disposable database, exercises migrations and unit/integration tests, then runs the actual HTTP service and a separate worker against a simulated rail decision. It simulates the device acknowledgment and never calls APNs. To use a physical device, use a separate staging host, isolated database and credentials with BUILD_TARGET=development and SIMULATE=cancelled. Rebuild with ./ops/bootstrap. Keep production credentials and production network access out of staging. Only the development image includes dev/fixture.py. No simulation endpoint exists. Use a valid staging certificate, sandbox billing, sandbox development APNs and a signed app pointed at staging. Search Test Central and Test North, choose a departure and future check. Inspect result, APNs response and physical alert separately. Repeat with SIMULATE=unknown and SIMULATE=clear on fresh test accounts. For a live probe run rn.probe independently. The simulation uses test account records only. Never reuse that database for production.
