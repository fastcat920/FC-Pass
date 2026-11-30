"""Select a stable, updater-compatible release tag for the checked out commit."""
import argparse
import json
import re
import subprocess
import sys

STABLE = re.compile(r"v([0-9]{1,8})\.([0-9]{1,8})\.([0-9]{1,8})")


def version(tag):
    match = STABLE.fullmatch(tag)
    return tuple(map(int, match.groups())) if match else None


def select(requested, sha, tags, releases):
    published = {r["tag_name"]: r for r in releases}
    if requested and not version(requested):
        raise ValueError("Expected a stable tag vX.Y.Z")
    if not requested:
        drafts = [r["tag_name"] for r in releases if r["draft"] and
                  r["target_commitish"] == sha and version(r["tag_name"])]
        existing = [tag for tag, commit in tags.items()
                    if commit == sha and version(tag)]
        candidates = drafts + existing
        if candidates:
            requested = max(candidates, key=version)
        else:
            major, minor, patch = max((version(t) for t in set(tags) | set(published)
                                       if version(t)), default=(0, 0, 0))
            requested = f"v{major}.{minor}.{patch + 1}"
    if not version(requested):
        raise ValueError("Automatic patch number exhausted")
    if requested in tags and tags[requested] != sha:
        raise ValueError("Tag already points to another commit")
    release = published.get(requested)
    if release and release["draft"] and release["target_commitish"] != sha:
        raise ValueError("Draft belongs to another commit")
    if release and not release["draft"] and tags.get(requested) != sha:
        raise ValueError("Published release commit could not be verified")
    state = ("draft" if release["draft"] else "published") if release else "new"
    return requested, state


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requested", default="")
    parser.add_argument("--sha", required=True)
    args = parser.parse_args()
    # Peel annotated tags to commits as well as accepting lightweight tags.
    refs = subprocess.check_output(["git", "for-each-ref",
        "--format=%(refname:strip=2) %(objectname) %(*objectname)", "refs/tags"], text=True)
    tags = {fields[0]: fields[-1] for fields in map(str.split, refs.splitlines())}
    releases = [r for page in json.load(sys.stdin) for r in page]
    tag, state = select(args.requested, args.sha, tags, releases)
    print(f"RELEASE_TAG={tag}")
    print(f"RELEASE_STATE={state}")
