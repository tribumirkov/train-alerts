# Architecture ratchet

The API owns the contract and transactional decisions. FastAPI and worker entry points are separate. The public process imports only the timetable catalog, static index and core models. Lab and Production are separate Xcode targets. Shared Core handles transport, Keychain, clocks and the generated contract. App contains presentation and AlarmKit integration.

## Pull request gate

Run `scripts/check quick`. The Python checker reads the merge base directly from Git objects, without checking out or executing old code. CI supplies the PR base or the previous main commit and fetches full history. Locally the default is origin/main, main or HEAD. Use `python3 scripts/architecture.py --base <sha>` to reproduce another comparison. Unknown explicit bases fail closed. Current input includes tracked and unignored untracked sources in api/rn and ios/App, Core, Lab and Production. Review staged changes separately if local edits differ from the index.

- Python modules declare permitted edges in scripts/architecture.py. Imports inside functions count. Cycles, upward imports, dynamic import calls, imports from tests and direct connections to account storage from timetable code fail. The development provider import is limited to the existing adapter behind the development profile. The search image omits dev.
- Swift source checks keep UI frameworks out of Core, service frameworks in Production, network and Keychain calls in Client, and Lab offline. These lexical checks complement compiler checks and project membership review. They cannot prove runtime behavior.
- Inline suppressions and forced Swift casts or tries fail. Python files have a 350-line limit and functions 80 lines. Swift and browser JavaScript files have a 250-line limit. Review model and workflow changes as policy changes.
- The first commit has a frozen [inventory](architecture-baseline.json) of excess by file and function with content digests. Later comparisons measure the actual base. Untouched debt may remain. A touched file with debt must shrink total excess without increasing any component. Deleting debt permanently lowers the next baseline. Moving excess to another file or renaming a long function cannot transfer credit. New files have zero allowance.
- Pull the index builder into parsing, normalization and storage steps first. Split account and watch routes, separate job claims from settlement, and extract SwiftUI ticket components as those areas change. Keep reviews focused.

Tests exercise cycles, forbidden dependencies, suppression, shrinking and transferred debt, staged and untracked files and missing Git refs. Review changes to CI, this checker and its tests together. No branch protection is implied.
