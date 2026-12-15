# Building Peachline

## Everyday builds on GitHub

Open a pull request or push another commit to an open pull request. The [iOS workflow](https://github.com/tribumirkov/train-alerts/actions/workflows/ios.yml) starts a macOS build. A newer commit on the same PR cancels the previous run. A merge to main also gets its own check. A push to a feature branch with no open PR will wait for a PR or a manual run.

The first attempt runs on a standard Intel Mac. The first retry switches to Apple silicon. Further retries use Intel. Both pools run the same checks. After the unsigned Release build, CI uses Xcode 26.2 when paired with its simulator runtime for StoreKit compatibility. It builds both test bundles once before booting the simulator. The unit and UI steps run those exact bundles separately. CI builds the downloadable simulator apps for both architectures and verifies the arm64 slice before installation.

With GitHub CLI authenticated for this repository, run this from the ios directory of a clean checkout of the pushed commit.

```sh
./Scripts/build
```

The command follows the latest iOS run for that commit and downloads the two simulator apps and screenshots into a fresh directory under `build/downloads/`. It verifies the source revision, zip checksums, simulator platform, bundle IDs and executable permissions. On PRs, GitHub tests the merge with the base branch. The build manifest lists both the source commit and the actual checkout. Downloads are never installed automatically. The CLI will not commit, push or switch branches.

The workflow checks Swift sources, the generated client and catalogs, builds unsigned Release for iPhone, builds Lab, takes screenshots, runs unit, local StoreKit and UI tests, packages both Debug simulator apps, and checks that Simulator can install and launch them after extraction. Debug defaults to read-only timetable search. Lab works offline. Release requires a configured server. GitHub keeps the build outputs for seven days.

To request a fresh run for a pushed branch, use `./Scripts/build start` or **Actions → iOS → Run workflow**. [GitHub requires the manual trigger on the default branch](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow) first. Use the PR trigger until this change reaches main. If a run fails, follow the printed link, inspect its logs and rerun it there if appropriate. Artifacts from older workflow revisions may contain screenshots only.

## Build or run on this Mac

The project and shared schemes are checked in. Install [Xcode](https://developer.apple.com/xcode/) 26 or newer, open it once and complete first launch. In Settings → Components install iOS support and an iOS 26+ iPhone Simulator. Apple also documents [command-line component installation](https://developer.apple.com/documentation/xcode/downloading-and-installing-additional-xcode-components). For a nonstandard Xcode path set `DEVELOPER_DIR` to its `Contents/Developer` directory. These commands do not change the system developer directory.

| Command | Result |
| --- | --- |
| `./Scripts/build check` | Portable tests, bundle checks, syntax, lint, localization and client drift checks. Works with recent Command Line Tools, Python 3 and Git. |
| `./Scripts/build lab` | Build and open the offline alarm Lab in Simulator. |
| `./Scripts/build app` | Build and open the main app in Simulator. |
| `./Scripts/build test` | Full local unsigned Release, Lab, capture and XCTest run. |
| `./Scripts/bootstrap` | Regenerate the API client, plists and project with XcodeGen after source membership, contract or project changes. Review generated changes before committing. |

For a downloaded build on a compatible Apple silicon Mac, unzip either simulator archive and drag the enclosed .app onto an open iOS 26+ iPhone Simulator. Keep any local configuration in the ignored `Config/Local.xcconfig`. Simulator tests cannot certify locked-device wake-up or APNs delivery. Follow the [phone checklist](PhoneTests.md).

## Local archive only

Complete [release review](Review.md), configure production capabilities, certificates and provisioning locally, and supply the correct team ID, production hostname and unused build number. Confirm that local overrides are intentional. Run this command only when a local archive is wanted.

```sh
TEAM="$TEAM" API_HOST="$API_HOST" BUILD_NUMBER="$BUILD_NUMBER" ./Scripts/build archive
```

This checks local signing on the resulting app and leaves `build/Peachline-<number>.xcarchive` for Organizer review. It does not create profiles, distribute to testers, submit to Apple or deploy a server. No signing assets or App Store Connect credentials are used by GitHub. Keep all private credentials out of Git.
