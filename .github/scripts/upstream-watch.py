#!/usr/bin/env python3
"""Upstream watch for jdcloud-ipq6018-nss: auto beta on upstream move.

Weekly check. The beta is just a beta: it always takes the latest
upstream and builds. No path filtering, no manual review gate.

- Base tree: laipeng668/immortalwrt (branch openwrt-25.12).
  Pin is the build workflow's base_ref input.
- NSS feed: laipeng668/nss-packages (branch NSS-12.5-K6.x).
  Pin is the ^sha in feeds.conf (feed `nss_packages`).

When either HEAD has moved since the last check:
  1. Fast-forward the `test` branch to main (so the beta builds from
     current main code; `test` is a CI trigger branch, never commit
     to it directly).
  2. If the NSS feed moved, update its pin in feeds.conf on `test`.
  3. Dispatch the build workflow on `test` with base_ref = new base
     HEAD. A build on any non-main branch publishes a beta
     prerelease (never --latest).
  4. Open an Issue listing the new upstream commits and the beta run.
  5. Record the new HEADs in state.

Merging a tested beta to stable (main) is still the user's call:
he flashes the beta, tests it, and confirms. This script never
touches main.

State lives in .github/upstream-state.json. On the first run the
state holds the current pins (base_ref default / feeds.conf pin),
so a moved upstream triggers a beta immediately instead of silently
bootstrapping.
"""

import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
import urllib.parse
from datetime import date

API = "https://api.github.com"
STATE_PATH = ".github/upstream-state.json"
TEST_BRANCH = "test"
BUILD_WORKFLOW = "build-jdcloud.yml"

BASE = {
    "repo": "laipeng668/immortalwrt",
    "branch": "openwrt-25.12",
    "label": "base tree (laipeng668/immortalwrt)",
}
NSS = {
    "repo": "laipeng668/nss-packages",
    "branch": "NSS-12.5-K6.x",
    "label": "NSS feed (laipeng668/nss-packages)",
    # feeds.conf line: src-git nss_packages https://github.com/laipeng668/nss-packages.git^<sha>
    "feeds_re": re.compile(
        r"(src-git\s+nss_packages\s+https://github\.com/laipeng668/nss-packages\.git\^)[0-9a-f]{40}"),
}


def api(method, url, token, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def latest_commit(repo, branch, token):
    url = (f"{API}/repos/{repo}/commits"
           f"?sha={branch}&per_page=1")
    commits = api("GET", url, token)
    return commits[0]["sha"] if commits else None


def commits_between(repo, base_sha, head_sha, token, limit=20):
    url = (f"{API}/repos/{repo}/compare/{base_sha}...{head_sha}")
    try:
        cmp_ = api("GET", url, token)
    except urllib.error.HTTPError:
        return []
    out = []
    for c in (cmp_.get("commits") or [])[:limit]:
        out.append({
            "sha": c["sha"][:12],
            "date": c["commit"]["committer"]["date"][:10],
            "msg": c["commit"]["message"].splitlines()[0],
            "url": c["html_url"],
        })
    return out


def get_ref(repo_full, branch, token):
    return api("GET", f"{API}/repos/{repo_full}/git/refs/heads/{branch}", token)


def update_ref(repo_full, branch, sha, token, force=True):
    return api("PATCH", f"{API}/repos/{repo_full}/git/refs/heads/{branch}",
               token, {"sha": sha, "force": force})


def get_file(repo_full, path, ref, token):
    url = (f"{API}/repos/{repo_full}/contents/{urllib.parse.quote(path)}"
           f"?ref={urllib.parse.quote(ref)}")
    return api("GET", url, token)


def put_file(repo_full, path, branch, content, sha, message, token):
    url = f"{API}/repos/{repo_full}/contents/{urllib.parse.quote(path)}"
    return api("PUT", url, token, {
        "message": message, "content": base64.b64encode(
            content.encode()).decode(),
        "sha": sha, "branch": branch,
    })


def main():
    token = os.environ.get("GITHUB_TOKEN", "")
    repo_full = os.environ.get("GITHUB_REPOSITORY", "")
    if not repo_full or not token:
        print("GITHUB_TOKEN / GITHUB_REPOSITORY not set", file=sys.stderr)
        return 1

    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            state = json.load(f)
    except FileNotFoundError:
        print("No state file; nothing to compare.", file=sys.stderr)
        return 1
    old_base = state.get("base_sha")
    old_nss = state.get("nss_sha")
    if not old_base or not old_nss:
        print("State file incomplete.", file=sys.stderr)
        return 1

    new_base = latest_commit(BASE["repo"], BASE["branch"], token)
    new_nss = latest_commit(NSS["repo"], NSS["branch"], token)
    if not new_base or not new_nss:
        print("Could not read upstream HEADs.", file=sys.stderr)
        return 1

    base_moved = new_base != old_base
    nss_moved = new_nss != old_nss
    print(f"base: {old_base[:12]} -> {new_base[:12]} moved={base_moved}")
    print(f"nss:  {old_nss[:12]} -> {new_nss[:12]} moved={nss_moved}")
    if not base_moved and not nss_moved:
        print("No upstream changes.")
        return 0

    # 1. Fast-forward test to main.
    main_ref = get_ref(repo_full, "main", token)
    main_sha = main_ref["object"]["sha"]
    update_ref(repo_full, TEST_BRANCH, main_sha, token, force=True)
    print(f"test branch synced to main {main_sha[:12]}")

    # 2. If the NSS feed moved, update its pin in feeds.conf on test.
    if nss_moved:
        fc = get_file(repo_full, "feeds.conf", TEST_BRANCH, token)
        content = base64.b64decode(fc["content"]).decode()
        new_content, n = NSS["feeds_re"].subn(r"\g<1>" + new_nss, content)
        if n != 1:
            print("feeds.conf NSS pin pattern not found; aborting.",
                  file=sys.stderr)
            return 1
        put_file(repo_full, "feeds.conf", TEST_BRANCH, new_content,
                 fc["sha"],
                 f"Upstream watch: NSS feed pin -> {new_nss[:12]}", token)
        print(f"feeds.conf NSS pin updated to {new_nss[:12]} on test")

    # 3. Dispatch the build on test with the new base HEAD.
    dispatch = api(
        "POST",
        f"{API}/repos/{repo_full}/actions/workflows/{BUILD_WORKFLOW}/dispatches",
        token,
        {"ref": TEST_BRANCH, "inputs": {
            "device": "all", "firmware": "12.5",
            "base_ref": new_base,
        }})
    print("Build dispatched on test with base_ref", new_base[:12])

    # 4. Open an Issue listing the upstream changes.
    lines = [
        "Upstream moved; a beta build was triggered automatically on "
        "the `test` branch (base_ref = latest upstream HEAD).",
        "",
        "This is a beta only. It is not merged to main and does not "
        "affect stable. Flash and test it; merging to stable needs "
        "your confirmation after testing.",
        "",
    ]
    if base_moved:
        lines.append(f"## {BASE['label']}")
        lines.append(f"{old_base[:12]} -> {new_base[:12]}")
        for c in commits_between(BASE["repo"], old_base, new_base, token):
            lines.append(f"- {c['date']} `{c['sha']}` {c['msg']} ({c['url']})")
        lines.append("")
    if nss_moved:
        lines.append(f"## {NSS['label']}")
        lines.append(f"{old_nss[:12]} -> {new_nss[:12]} (feeds.conf pin updated on test)")
        for c in commits_between(NSS["repo"], old_nss, new_nss, token):
            lines.append(f"- {c['date']} `{c['sha']}` {c['msg']} ({c['url']})")
        lines.append("")
    body = "\n".join(lines)
    title = f"Upstream moved, beta triggered ({date.today().isoformat()})"
    try:
        api("POST", f"{API}/repos/{repo_full}/labels", token, {
            "name": "upstream-watch", "color": "0e8a16",
            "description": "Upstream source moved; beta triggered",
        })
    except urllib.error.HTTPError:
        pass
    issue = api("POST", f"{API}/repos/{repo_full}/issues", token, {
        "title": title, "body": body, "labels": ["upstream-watch"],
    })
    print(f"Issue opened: {issue.get('html_url')}")

    # 5. Record the new HEADs.
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump({"base_sha": new_base, "nss_sha": new_nss}, f, indent=2)
        f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
