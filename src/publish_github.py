"""Publish the project to a public GitHub repository and serve it with GitHub Pages.

Uses the GitHub REST API (Git Data API) with the token from the GitHub CLI (`gh auth token`), so git itself is not
needed. All files go up in a single commit, binary files included. Pass --fresh-history to replace the branch history
with that one commit, so files removed from the project are no longer visible in earlier commits.
"""
import base64
import subprocess
import sys
import time

import requests

import config as C

OWNER = "Epresh-dotcom"
REPO = "cambridgeshire-community-insight"
DESCRIPTION = "Local government analytics portfolio: deprivation, ageing and adult social care demand in Cambridgeshire"
EXCLUDE_DIRS = {"__pycache__", ".pytest_cache", "raw", "dist", "site", ".venv", ".git", ".pbi"}
API = "https://api.github.com"


def token(gh_exe):
    return subprocess.run([gh_exe, "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()


class GitHub:
    def __init__(self, tok):
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
                               "X-GitHub-Api-Version": "2022-11-28"})

    def call(self, method, path, ok=(200, 201), **kw):
        r = self.s.request(method, f"{API}{path}", timeout=300, **kw)
        if r.status_code not in ok:
            raise RuntimeError(f"{method} {path}: {r.status_code} {r.text[:300]}")
        return r.json() if r.text else {}


def files_to_publish():
    for path in sorted(C.ROOT.rglob("*")):
        rel = path.relative_to(C.ROOT)
        if path.is_file() and not (EXCLUDE_DIRS & set(rel.parts)):
            yield rel.as_posix(), path


def main(gh_exe, fresh_history=False):
    gh = GitHub(token(gh_exe))
    login = gh.call("GET", "/user")["login"]
    print(f"Signed in as {login}")

    r = gh.s.get(f"{API}/repos/{OWNER}/{REPO}")
    if r.status_code == 404:
        gh.call("POST", "/user/repos", json={"name": REPO, "description": DESCRIPTION, "private": False,
                                             "auto_init": True, "homepage": f"https://{OWNER.lower()}.github.io/{REPO}/"})
        print(f"Created repository {OWNER}/{REPO}")
        time.sleep(3)
    repo = gh.call("GET", f"/repos/{OWNER}/{REPO}")
    branch = repo["default_branch"]
    head = gh.call("GET", f"/repos/{OWNER}/{REPO}/git/ref/heads/{branch}")["object"]["sha"]

    tree = []
    for rel, path in files_to_publish():
        blob = gh.call("POST", f"/repos/{OWNER}/{REPO}/git/blobs",
                       json={"content": base64.b64encode(path.read_bytes()).decode(), "encoding": "base64"})
        tree.append({"path": rel, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        print(f"  uploaded {rel}")
    new_tree = gh.call("POST", f"/repos/{OWNER}/{REPO}/git/trees", json={"tree": tree})
    commit = gh.call("POST", f"/repos/{OWNER}/{REPO}/git/commits",
                     json={"message": "Publish Cambridgeshire Community Insight portfolio", "tree": new_tree["sha"],
                           "parents": [] if fresh_history else [head]})
    gh.call("PATCH", f"/repos/{OWNER}/{REPO}/git/refs/heads/{branch}", json={"sha": commit["sha"], "force": True})
    print(f"Committed {len(tree)} files to {branch}")

    pages = gh.s.get(f"{API}/repos/{OWNER}/{REPO}/pages")
    if pages.status_code == 404:
        gh.call("POST", f"/repos/{OWNER}/{REPO}/pages", json={"source": {"branch": branch, "path": "/"}})
        print("Enabled GitHub Pages")
    else:
        gh.call("POST", f"/repos/{OWNER}/{REPO}/pages/builds", ok=(200, 201))
        print("Requested a GitHub Pages rebuild")
    gh.call("PATCH", f"/repos/{OWNER}/{REPO}", json={"homepage": f"https://{OWNER.lower()}.github.io/{REPO}/"})
    print(f"Site: https://{OWNER.lower()}.github.io/{REPO}/")
    print(f"Code: https://github.com/{OWNER}/{REPO}")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args[0] if args else "gh", fresh_history="--fresh-history" in sys.argv)
