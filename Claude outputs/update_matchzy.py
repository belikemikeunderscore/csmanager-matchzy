#!/usr/bin/env python3
"""Download (or update) the MatchZy admin panel from GitHub without git.

Usage:
    python3 update_matchzy.py                     # installs into ~/Desktop/matchzy-admin
    python3 update_matchzy.py /some/other/folder
    python3 update_matchzy.py --branch dev
    GITHUB_TOKEN=ghp_xxx python3 update_matchzy.py # private repository

Files from the repository replace the local copies. Local files that are not in
the repository are never deleted, and your own runtime files (data/, .env) are
never overwritten once they exist.
"""
import argparse
import io
import os
import sys
import tarfile
import urllib.error
import urllib.request
from pathlib import Path, PurePosixPath

REPO = "belikemikeunderscore/csmanager-matchzy"
DEFAULT_TARGET = Path.home() / "Desktop" / "matchzy-admin"

# Paths kept from the local install if they already exist there.
PROTECTED = ("data", ".env")


def download(branch, token):
    if token:
        url = f"https://api.github.com/repos/{REPO}/tarball/{branch}"
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    else:
        url = f"https://github.com/{REPO}/archive/refs/heads/{branch}.tar.gz"
        headers = {}
    headers["User-Agent"] = "matchzy-updater"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            sys.exit(
                f"Not found: branch '{branch}' of {REPO}.\n"
                "If the repository is private, set GITHUB_TOKEN to a token with read access."
            )
        if exc.code in (401, 403) and token:
            sys.exit("GitHub refused the token. Check that GITHUB_TOKEN is valid and can read the repository.")
        if exc.code in (401, 403):
            sys.exit(f"Access denied (HTTP {exc.code}). If the repository is private, set GITHUB_TOKEN.")
        sys.exit(f"Download failed: HTTP {exc.code}")
    except urllib.error.URLError as exc:
        sys.exit(f"Could not reach GitHub: {exc.reason}")


def is_protected(relative, target):
    top = relative.parts[0]
    return top in PROTECTED and (target / top).exists()


def extract(archive, target):
    target.mkdir(parents=True, exist_ok=True)
    root = target.resolve()
    written = skipped = 0

    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        for member in tar.getmembers():
            # GitHub wraps everything in one top folder (repo-<sha>/): drop it.
            parts = PurePosixPath(member.name).parts[1:]
            if not parts:
                continue
            relative = PurePosixPath(*parts)
            destination = (target / relative).resolve()

            # Refuse anything that would land outside the target folder.
            if root != destination and root not in destination.parents:
                print(f"  skipped unsafe path: {member.name}")
                continue
            if is_protected(relative, target):
                skipped += 1
                continue

            if member.isdir():
                destination.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                destination.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as source:
                    destination.write_bytes(source.read())
                if member.mode & 0o111:
                    destination.chmod(destination.stat().st_mode | 0o111)
                written += 1
            # Links and special files are ignored on purpose.

    return written, skipped


def main():
    parser = argparse.ArgumentParser(description="Download or update the MatchZy admin panel without git.")
    parser.add_argument("target", nargs="?", default=str(DEFAULT_TARGET), help=f"install folder (default: {DEFAULT_TARGET})")
    parser.add_argument("--branch", default="main", help="branch to download (default: main)")
    args = parser.parse_args()

    target = Path(args.target).expanduser()
    token = os.environ.get("GITHUB_TOKEN", "").strip()

    print(f"Downloading {REPO} ({args.branch})…")
    archive = download(args.branch, token)
    written, skipped = extract(archive, target)

    print(f"Done: {written} files written to {target}")
    if skipped:
        print(f"Kept your local {', '.join(p for p in PROTECTED if (target / p).exists())} ({skipped} files not overwritten).")
    print("\nTo run it:")
    print(f"  cd {target}")
    print("  python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && python app.py")


if __name__ == "__main__":
    main()
