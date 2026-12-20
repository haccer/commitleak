#!/usr/bin/env python3
"""commitleak: is your GitHub account exposing your email address?

  python3 commitleak.py <username>      check the latest commit on your latest repo
  python3 commitleak.py <commit-url>    check one commit

  -s, --silent    print only the email address found, nothing else
  --json          print the result as JSON

Usually two requests. Standard library only, Python 3.8+.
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
            raise Error("commit not found (it may be in a private repo)" if raw else "no GitHub account by that name")
        if e.code in (403, 429):
            raise Error("GitHub's rate limit is used up; wait a bit or set GITHUB_TOKEN")
        if e.code == 409:
            return []  # empty repo
        raise Error(f"GitHub answered {e.code}")
    except urllib.error.URLError as e:
        raise Error(f"couldn't reach GitHub: {e.reason}")
    return body if raw else json.loads(body)


class Nothing(Exception):
    """Nothing public to check. Not an error: the account just has no public commits."""


def latest_commit(user):
    """Request 1: the user's repos, newest push first. Request 2: their latest commit in the newest one
    that isn't a fork. If that repo has no commits by them, try the next one, up to 3 repos."""
    repos = get(f"{API}/users/{user}/repos?type=owner&sort=pushed&per_page=30")
    if repos and repos[0]["owner"]["type"] == "Organization":
        raise Nothing(f"{user} is an organization. Check a person's account, or a commit link.")
    if not repos:
        raise Nothing(f"{user} has no public repos, so there are no public commits to check. "
                      "Commits in private repos can't be seen by anyone else.")
    own = [r for r in repos if not r["fork"]]
    if not own:
        raise Nothing(f"{user} only has forked repos, so there are no commits of their own to check.")
    for r in own[:3]:
        commits = get(f"{API}/repos/{r['full_name']}/commits?author={user}&per_page=1")
        if commits:
            c = commits[0]
            a = c["commit"]["author"]
            return {"name": a["name"], "email": a["email"] or "", "date": a["date"][:10],
                    "patch": f"https://github.com/{r['full_name']}/commit/{c['sha']}.patch"}
    raise Nothing(f"No commits linked to {user} in their latest repos. "
                  "Their commits may use an email that isn't on their GitHub account.")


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
    flags = {"-s", "--silent", "--json"}
    args = [a for a in sys.argv[1:] if a not in flags]
    silent = "-s" in sys.argv or "--silent" in sys.argv
    if len(args) != 1 or args[0] in ("-h", "--help"):
        print(__doc__.strip())
        sys.exit(0 if args and args[0] in ("-h", "--help") else 2)

    target = args[0].strip()
    try:
        if "/commit/" in target:
            c = commit_from_url(target)
        else:
            c = latest_commit(target.replace("https://github.com/", "").lstrip("@").strip("/"))
    except Nothing as e:
        if silent:
            sys.exit(1)  # no email found: print nothing
        if "--json" in sys.argv:
            print(json.dumps({"exposed": None, "reason": str(e)}, indent=2))
        else:
            print(e)
        return
    except Error as e:
        sys.exit(1 if silent else f"commitleak: {e}")
    except KeyboardInterrupt:
        sys.exit(130)

    if silent:
        if not c["email"]:
            sys.exit(1)
        print(c["email"])
        return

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
