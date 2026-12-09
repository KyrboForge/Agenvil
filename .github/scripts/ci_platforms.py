"""Conservative native CI matrix. Unknown change => all supported runners.

Only documentation and an explicitly reviewed small dependency family qualify
for the Linux-only PR fast path. Code can introduce platform-specific behavior
in any module, so arbitrary Rust edits are never classified by filename alone.
The merge queue tests integrated Linux; release tests other native targets.
"""
import json
import os
import subprocess
import tomllib

LINUX = ["ubuntu-24.04"]
FULL = LINUX + ["ubuntu-24.04-arm", "macos-15", "macos-15-intel", "windows-2025", "windows-11-arm"]
PURE_PACKAGES = {"serde", "serde_core", "serde_derive", "serde_json", "thiserror", "thiserror-impl"}
REGISTRY = "registry+https://github.com/rust-lang/crates.io-index"

def git(*args):
    return subprocess.check_output(["git", *args])

def read_toml(ref, path):
    return tomllib.loads(git("show", f"{ref}:{path}").decode())

def doc_only(path):
    return path in {"README.md", "LICENSE", "CHANGELOG.md"} or (path.startswith("docs/") and path.endswith(".md"))

def manifest_safe(before, after):
    before, after = dict(before), dict(after)
    for section in ("dependencies", "dev-dependencies", "build-dependencies"):
        old, new = before.pop(section, {}), after.pop(section, {})
        if old.keys() != new.keys():
            return False
        for name in old:
            if old[name] == new[name]:
                continue
            if name not in PURE_PACKAGES:
                return False
            def metadata(value):
                return {} if isinstance(value, str) else {k: v for k, v in value.items() if k != "version"}
            if metadata(old[name]) != metadata(new[name]):
                return False
            # A change in registry/path/git/renaming is not a version-only update.
            if set(metadata(new[name])) - {"features", "default-features", "optional"}:
                return False
    return before == after

def lock_safe(before, after):
    def group(lock):
        groups = {}
        for package in lock.get("package", []):
            groups.setdefault(package["name"], []).append(package)
        return groups
    old, new = group(before), group(after)
    if old.keys() != new.keys():
        return False
    if {k:v for k,v in before.items() if k != "package"} != {k:v for k,v in after.items() if k != "package"}:
        return False
    for name in old:
        if old[name] == new[name]:
            continue
        if name not in PURE_PACKAGES or len(old[name]) != 1 or len(new[name]) != 1:
            return False
        a, b = old[name][0], new[name][0]
        if a.get("source") != REGISTRY or b.get("source") != REGISTRY:
            return False
        if {k:v for k,v in a.items() if k not in ("version", "checksum")} != {k:v for k,v in b.items() if k not in ("version", "checksum")}:
            return False
    return True

def choose(event, paths, manifest=None, lock=None):
    if event == "merge_group":
        return LINUX
    if event != "pull_request" or not paths:
        return FULL
    remaining = set(p for p in paths if not doc_only(p))
    if not remaining:
        return LINUX
    if not remaining <= {"Cargo.toml", "Cargo.lock"} or "Cargo.lock" not in remaining:
        return FULL
    if manifest is None or lock is None:
        return FULL
    return LINUX if manifest_safe(*manifest) and lock_safe(*lock) else FULL

def main():
    event = os.environ.get("EVENT", "")
    platforms = FULL
    try:
        if event == "merge_group":
            platforms = LINUX
        elif event == "pull_request":
            base = os.environ["BASE_SHA"]
            # The checked-out revision is the tested synthetic PR merge, not a
            # mutable remote branch. --no-renames includes both sides of renames.
            git("merge-base", "--is-ancestor", base, "HEAD")
            paths = [p.decode() for p in git("diff", "--name-only", "--no-renames", "-z", base, "HEAD").split(b"\0") if p]
            manifest = lock = None
            if "Cargo.lock" in paths:
                manifest = (read_toml(base, "Cargo.toml"), read_toml("HEAD", "Cargo.toml"))
                lock = (read_toml(base, "Cargo.lock"), read_toml("HEAD", "Cargo.lock"))
            platforms = choose(event, paths, manifest, lock)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        print(f"Unable to classify safely; full matrix: {error}")
    print("Selected platforms:", platforms)
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("platforms=" + json.dumps(platforms, separators=(",", ":")), file=out)

if __name__ == "__main__":
    main()
