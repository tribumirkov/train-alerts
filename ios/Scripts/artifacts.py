"""Package apps for Simulator and collect the GitHub run for the checked-out commit."""

import hashlib
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REPO = "tribumirkov/train-alerts"
APPS = {
    "Peachline-Simulator.zip": ("RailNudge", "com.railnudge.ios"),
    "Peachline-Lab-Simulator.zip": ("RailNudgeLab", "com.railnudge.lab"),
}


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(folder, revision):
    manifest = json.loads((folder / "build.json").read_text())
    if manifest["source"] != revision:
        raise ValueError("Artifact source does not match the requested commit")
    for filename, (target, identifier) in APPS.items():
        path = folder / filename
        if checksum(path) != manifest["sha256"][filename]:
            raise ValueError(f"{filename} checksum mismatch")
        with zipfile.ZipFile(path) as archive:
            root = target + ".app/"
            info = plistlib.loads(archive.read(root + "Info.plist"))
            if info["CFBundleIdentifier"] != identifier or info["CFBundleSupportedPlatforms"] != [
                "iPhoneSimulator"
            ]:
                raise ValueError(f"Unexpected platform or bundle in {filename}")
            if info.get("UIDeviceFamily") != [1]:
                raise ValueError(f"Expected an iPhone-only build in {filename}")
            binary = archive.getinfo(root + info["CFBundleExecutable"])
            if not (binary.external_attr >> 16) & 0o111:
                raise ValueError(f"Missing executable permissions in {filename}")


def package():
    head = output("git", "rev-parse", "HEAD")
    source = os.environ.get("SOURCE_REVISION", head)
    folder = Path("build/packages")
    folder.mkdir(parents=True, exist_ok=True)
    manifest = {
        "source": source,
        "checkout": head,
        "xcode": output("xcodebuild", "-version"),
        "sha256": {},
    }
    for filename, (target, _) in APPS.items():
        app = Path("build/Build/Products/Debug-iphonesimulator") / (target + ".app")
        # A plain artifact upload drops the execute bit. Keep each .app inside its own zip.
        subprocess.run(["ditto", "-c", "-k", "--keepParent", app, folder / filename], check=True)
        manifest["sha256"][filename] = checksum(folder / filename)
    (folder / "build.json").write_text(json.dumps(manifest, indent=2) + "\n")
    validate(folder, source)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write(
                f"### Peachline simulator apps\n\nSource `{source}` · checkout `{head}`\n\n"
            )
            summary.write(
                "Run `./Scripts/build` at this commit to fetch both apps and screenshots. "
                "Simulator builds are for testing only. No signing or distribution.\n"
            )


def fetch():
    if output("git", "status", "--porcelain"):
        raise ValueError(
            "Local changes are outside the GitHub build. Commit them or use Scripts/build check."
        )
    sha = output("git", "rev-parse", "HEAD")
    gh = ["gh", "run"]
    repo = ["--repo", REPO]
    runs = json.loads(
        output(
            *gh,
            "list",
            *repo,
            "--workflow",
            "ios.yml",
            "--commit",
            sha,
            "--limit",
            "1",
            "--json",
            "databaseId,headSha,url,status,conclusion",
        )
    )
    if not runs or runs[0]["headSha"] != sha:
        raise ValueError(
            "No matching iOS run. Open a PR, wait for GitHub to queue it, or use Actions → iOS → Run workflow."
        )
    run = runs[0]
    run_id = str(run["databaseId"])
    print(run["url"], flush=True)
    if run["status"] != "completed":
        subprocess.run(
            [*gh, "watch", run_id, *repo, "--interval", "20", "--exit-status"], check=True
        )
    elif run["conclusion"] != "success":
        raise ValueError(f"GitHub build {run['conclusion']}. See the run above.")
    root = Path("build/downloads")
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as staging:
        for name in ("peachline-apps", "simulator"):
            subprocess.run(
                [*gh, "download", run_id, *repo, "--name", name, "--dir", Path(staging) / name],
                check=True,
            )
        validate(Path(staging) / "peachline-apps", sha)
        if output("git", "rev-parse", "HEAD") != sha:
            raise ValueError("The checkout changed during the build. Run Scripts/build again.")
        # Keep previous downloads intact, including a different attempt for the same SHA.
        destination = Path(tempfile.mkdtemp(prefix=sha[:10] + "-", dir=root))
        for artifact in ("peachline-apps", "simulator"):
            (Path(staging) / artifact).rename(destination / artifact)
    print(f"Verified both simulator apps for {sha}\n{destination.resolve()}")


if __name__ == "__main__":
    try:
        {"package": package, "fetch": fetch}[sys.argv[1]]()
    except (
        OSError,
        ValueError,
        KeyError,
        zipfile.BadZipFile,
        subprocess.CalledProcessError,
    ) as error:
        sys.exit(f"Build unavailable. {error}")
