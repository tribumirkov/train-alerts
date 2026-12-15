"""Compare per-file debt with source at the merge base. Standard library only."""

import argparse
import ast
import hashlib
import json
import os
import re
import subprocess
import sys
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

LAYERS = {
    "__init__": set(),
    "core": set(),
    "static": {"core"},
    "catalog": {"static", "core"},
    "browse": {"core", "static", "catalog"},
    "db": {"core"},
    "apple": {"core", "db"},
    "rail": {"core", "static"},
    "jobs": {"apple", "core", "db", "rail"},
    "api": {"core", "db", "jobs", "apple", "rail"},
    "probe": {"core", "rail", "static"},
    "contract": {"api"},
}
ROOTS = ("api/rn", "ios/App", "ios/Core", "ios/Production", "ios/Lab")
INITIAL = Path("docs/architecture-baseline.json")


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.PIPE).decode()


def source(ref=None):
    names = (
        git("ls-tree", "-rz", "--name-only", ref, "--", *ROOTS)
        if ref
        else git("ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *ROOTS)
    )
    result = {}
    for name in sorted(set(names.split("\0"))):
        path = Path(name)
        if path.suffix not in {".py", ".swift", ".js"}:
            continue
        if ref:
            result[name] = git("show", ref + ":" + name)
        elif path.is_symlink():
            raise ValueError(f"Source symlink {name}")
        elif path.is_file():
            result[name] = path.read_text()
    return result


def python_edges(tree, unit, errors):
    edges = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level > 1 or any(alias.name == "*" for alias in node.names):
                errors.append("parent or wildcard import")
            module = ("rn." if node.level else "") + (node.module or "")
            modules = [module.rstrip(".") + "." + alias.name for alias in node.names]
        elif isinstance(node, ast.Call) and (
            getattr(node.func, "id", None) in {"__import__", "exec", "eval", "import_module"}
            or getattr(node.func, "attr", None) in {"import_module", "__import__"}
        ):
            errors.append("dynamic import or evaluation")
            continue
        else:
            continue
        for module in modules:
            root, _, tail = module.partition(".")
            if root == "rn":
                edges.add(tail.split(".")[0])
            if root == "dev" and (unit, module) != ("rail", "dev.fixture.Simulated"):
                errors.append("development dependency")
            if root in {"tests", "importlib"}:
                errors.append("forbidden import " + module)
            if unit in {"core", "static", "catalog", "browse", "rail"} and root in {
                "sqlalchemy",
                "psycopg",
                "appstoreserverlibrary",
                "jwt",
            }:
                errors.append("account dependency " + module)
            if unit == "core" and root in {"httpx", "requests", "sqlite3", "socket"}:
                errors.append("domain I/O " + module)
    if unit not in LAYERS:
        errors.append("declare module and permitted dependencies")
    for target in sorted(edges - LAYERS.get(unit, set())):
        errors.append(f"{unit} cannot import {target}")
    return edges


def swift_edges(name, text, errors):
    imports = set(re.findall(r"\bimport\s+(\w+)", text))
    if name.startswith("ios/Core/") and imports - {"Foundation", "Security"}:
        errors.append("UI or service framework in Core")
    if not name.startswith("ios/Production/") and imports & {
        "AuthenticationServices",
        "StoreKit",
        "UserNotifications",
    }:
        errors.append("production service in shared code or Lab")
    if name != "ios/Core/Client.swift" and re.search(r"\b(URLSession|URLRequest|SecItem\w+)\b", text):
        errors.append("transport and keychain belong to Core/Client")
    if name.startswith("ios/Lab/") and re.search(r"\b(Client|Vault|Session)\b", text):
        errors.append("Lab must stay offline")
    if re.search(r"\b(try|as)!", text):
        errors.append("forced try or cast")


def measure(files):
    debts = {}
    failures = []
    graph = {}
    for name, text in files.items():
        debt = {}
        errors = []
        if re.search(
            r"#\s*(noqa|type:\s*ignore|ruff:|mypy:)|swiftlint:disable|swift-format-ignore",
            text,
            re.IGNORECASE,
        ):
            errors.append("inline suppression")
        limit = 350 if name.endswith(".py") else 250
        if len(text.splitlines()) > limit:
            debt["lines"] = len(text.splitlines()) - limit
        if name.endswith(".py"):
            tree = ast.parse(text, filename=name)
            unit = Path(name).stem
            graph[unit] = python_edges(tree, unit, errors)
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    excess = node.end_lineno - node.lineno + 1 - 80
                    if excess > 0:
                        key = "function " + node.name
                        debt[key] = debt.get(key, 0) + excess
        elif name.endswith(".swift"):
            swift_edges(name, text, errors)
        if debt:
            debts[name] = {
                "excess": debt,
                "sha256": hashlib.sha256(text.encode()).hexdigest(),
            }
        failures.extend(f"{name}: {error}" for error in errors)
    try:
        tuple(TopologicalSorter(graph).static_order())
    except CycleError as error:
        failures.append("cycle: " + " -> ".join(error.args[1]))
    return debts, failures


def compare(before, after):
    for name, entry in after.items():
        old = before.get(name, {"excess": {}})
        if entry == old:
            continue
        for rule, amount in entry["excess"].items():
            if amount > old["excess"].get(rule, 0):
                yield f"{name}: {rule} grew to +{amount}"
        if sum(entry["excess"].values()) >= sum(old["excess"].values()):
            yield f"{name}: reduce outstanding debt in touched file"


def baseline(base):
    if base and set(base) != {"0"}:
        return git("merge-base", "HEAD", base).strip()
    if base:
        if len(git("rev-list", "--parents", "-n1", "HEAD").split()) > 1:
            raise ValueError("Expected root commit for initial push")
        return None
    for ref in ("origin/main", "main", "HEAD"):
        try:
            return git("merge-base", "HEAD", ref).strip()
        except subprocess.CalledProcessError:
            continue
    if (
        subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD"], check=False, capture_output=True
        ).returncode
        == 0
    ):
        raise ValueError("Missing base, fetch complete history")
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default=os.getenv("ARCH_BASE"))
    args = parser.parse_args()
    ref = baseline(args.base)
    files = source()
    current, errors = measure(files)
    if ref:
        previous = measure(source(ref))[0]
        if git("show", ref + ":" + str(INITIAL)) != INITIAL.read_text():
            errors.append("The initial snapshot is immutable")
    else:
        previous = json.loads(INITIAL.read_text())
        if previous != current:
            errors.append("Root tree differs from reviewed baseline")
    errors.extend(compare(previous, current))
    print(
        f"Architecture against {ref or 'initial snapshot'} · {len(files)} sources · {len(current)} files over limits"
    )
    for message in errors:
        print(message, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
