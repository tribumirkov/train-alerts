# Device acceptance record

All physical observations are pending. Record device and iOS build, local zone, app build, permission states, planned instants, lock state, intent log, system readback, actual sound and stop, screenshots and result. Keep personal travel data, APNs tokens and signing material out of Git.

## Fastest locked test

Install Peachline Lab with the RailNudgeLab scheme and a distinct bundle ID. Open after unlocking, allow alarms and run **Check due Peachline alarms** once in Shortcuts to clear prompts. In Lab choose +5 / +10 minutes and cancelled. Tap Arm without scheduling. Confirm no system alarm exists yet. In Shortcuts create a personal Time of Day automation for the decision plus one minute. Use Daily including weekends, Run Immediately, and allow locked execution where offered. Select the Lab action. Lock the phone with the debugger detached. Expect an intent start, cancellation decision, AlarmKit readback and only then an alarm at wake time. Inspect the trace after unlocking. Remove the temporary automation and choose Clean up.

The clock example is decision 14:55, shortcut 14:56 and wake 15:00 today. Repeat with delayed, operating, offline and unknown. Each must log a silent decision and schedule nothing. Rerun the cancelled shortcut twice and verify a single system alarm. Test before the decision and after expiry, including the next day. Neither should schedule. Offline in Lab is a simulated result.

## Direct tests

At 14:50 choose 15:00 today or use +2 or +10 minutes. Confirm AlarmKit readback. Try a past time. Verify cancel before firing, system stop while firing, default and bundled tones, Silent Mode, Sleep Focus, locked phone, low volume, permission denial and Settings recovery. Repeat in production Settings with no account. No check is charged.

## Server and device integration

Follow the API Apple runbook. Use a disposable development deployment with the isolated fixture provider, valid HTTPS, a signed sandbox device and development APNs. Sign in, allow notifications and search Test Central to Test North. Choose a future departure. Observe a real visible push separately from an outbox acceptance. Add optional wake-up, create a matching automation and record scheduling separately. Repeat with disabled notifications and a working alarm, denied alarms with working notifications, stale device, token rotation, account switch, offline and delayed network, duplicate invocations, changed schedule, pause and delete on both phones. Confirm only the designated alarm phone schedules. An unreachable phone may retain a scheduled alarm until reconciliation.

Run overnight crossing midnight, Sunday evening for Monday, after a time zone change and after reboot before and after first unlock. Exercise a date guard in Shortcuts for one-off checks and remove obsolete rules. Test StoreKit Sandbox and a separate read-only live rail probe. Never infer physical delivery from a simulator, provider status or server log.

## StoreKitTest runtime

CI prefers the iOS 26.2 simulator for automated purchases. The 26.5 simulator returned SKInternalErrorDomain code 3 while saving the StoreKit configuration before the transaction. See [Apple developer forum FB22237318](https://developer.apple.com/forums/thread/826971). When reproducing locally, install the 26.2 simulator in Xcode Settings → Components, then run Scripts/ci unit. Use a matching Xcode if installed. This local purchase is independent of StoreKit Sandbox and server verification.
