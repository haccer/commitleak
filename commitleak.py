#!/usr/bin/env python3
"""commitleak: is your GitHub account exposing your email address?

  python3 commitleak.py <username>      check the latest commit on your latest repo
  python3 commitleak.py <commit-url>    check one commit

Two requests at most. Standard library only, Python 3.8+.
"""

import json
import os
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def paint(code, text):
    return f"\033[{code}m{text}\033[0m" if COLOR else text


def red(t):
    return paint("1;31", t)


def green(t):
    return paint("32", t)


def dim(t):
    return paint("2", t)


class Error(Exception):
    pass


def get(url, raw=False):
    headers = {"User-Agent": "commitleak"}
    if not raw:
        headers["Accept"] = "application/vnd.github+json"
        if os.environ.get("GITHUB_TOKEN"):
            headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=10) as resp:
            body = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise Error("not found on GitHub")
        if e.code in (403, 429):
            raise Error("GitHub's rate limit is used up; wait a bit or set GITHUB_TOKEN")
        if e.code == 409:
            return []  # empty repo
        raise Error(f"GitHub answered {e.code}")
    except urllib.error.URLError as e:
        raise Error(f"couldn't reach GitHub: {e.reason}")
    return body if raw else json.loads(body)


def latest_commit(user):
    """Request 1: the user's most recently pushed repo that isn't a fork. Request 2: their latest commit in it."""
    repos = get(f"{API}/users/{user}/repos?type=owner&sort=pushed&per_page=30")
    own = [r for r in repos if not r["fork"]]
    if not own:
        raise Error(f"{user} has no public repos of their own (forks are skipped)")
    repo = own[0]["full_name"]
    commits = get(f"{API}/repos/{repo}/commits?author={user}&per_page=1")
    if not commits:
        raise Error(f"no commits by {user} in {repo}, their latest repo")
    c = commits[0]
    a = c["commit"]["author"]
    return {"name": a["name"], "email": a["email"], "date": a["date"][:10],
            "patch": f"https://github.com/{repo}/commit/{c['sha']}.patch"}


def commit_from_url(url):
    """One request: the .patch itself."""
    url = url.rstrip("/")
    if not url.endswith(".patch"):
        url += ".patch"
    for line in get(url, raw=True).splitlines()[:8]:
        if line.startswith("From: "):
            name, _, rest = line[6:].partition(" <")
            return {"name": name, "email": rest.rstrip(">"), "date": "", "patch": url}
    raise Error("no author line in that commit")


def main():
    args = [a for a in sys.argv[1:] if a != "--json"]
    if len(args) != 1 or args[0] in ("-h", "--help"):
        print(__doc__.strip())
        sys.exit(0 if args and args[0] in ("-h", "--help") else 2)

    target = args[0].strip()
    try:
        if "/commit/" in target:
            c = commit_from_url(target)
        else:
            c = latest_commit(target.replace("https://github.com/", "").lstrip("@").strip("/"))
    except Error as e:
        sys.exit(f"commitleak: {e}")
    except KeyboardInterrupt:
        sys.exit(130)

    private = c["email"].lower().endswith("@users.noreply.github.com")
    if "--json" in sys.argv:
        print(json.dumps({**c, "exposed": not private}, indent=2))
        return

    print(dim(c["patch"]))
    print(f"From: {c['name']} <{green(c['email']) if private else red(c['email'])}>")
    if private:
        print(green("Private. This commit uses GitHub's noreply address."))
        return
    print(red("EXPOSED.") + " Anyone can see this email by adding .patch to a commit link.\n")
    print("""Hide it:
  1. GitHub > Settings > Emails: turn on "Keep my email addresses private"
     and "Block command line pushes that expose my email".
  2. git config --global user.email "<the noreply address on that page>"

Commits you already pushed keep the email they were made with.""")


if __name__ == "__main__":
    main()
