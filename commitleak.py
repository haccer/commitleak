#!/usr/bin/env python3
"""commitleak: see which email addresses your public GitHub commits expose.

  python3 commitleak.py <your-username>    check your public repos
  python3 commitleak.py <commit-url>       show what one commit's .patch reveals

No installs needed: standard library only, Python 3.8+.
Set GITHUB_TOKEN to raise GitHub's limit from 60 to 5,000 requests an hour.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

API = "https://api.github.com"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def paint(code, text):
    return f"\033[{code}m{text}\033[0m" if COLOR else text


def red(t):
    return paint("31", t)


def green(t):
    return paint("32", t)


def bold(t):
    return paint("1", t)


def dim(t):
    return paint("2", t)


def is_private(email):
    return email.lower().endswith("@users.noreply.github.com")


def highlight(email):
    return green(email) if is_private(email) else bold(red(email))


def plural(n, word):
    if n == 1:
        return f"1 {word}"
    return f"{n} {word}es" if word.endswith("s") else f"{n} {word}s"


class GitHubError(Exception):
    pass


def get(url, raw=False):
    headers = {"User-Agent": "commitleak"}
    if not raw:
        headers["Accept"] = "application/vnd.github+json"
        if TOKEN:
            headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 404 and "/users/" in url:
            raise GitHubError("no GitHub account by that name")
        if e.code in (403, 429) and e.headers.get("X-RateLimit-Remaining") == "0":
            raise GitHubError("GitHub's rate limit is used up; set GITHUB_TOKEN and try again")
        if e.code == 409:  # an empty repo has no commits
            return [] if not raw else ""
        raise GitHubError(f"GitHub answered {e.code} for {url}")
    except urllib.error.URLError as e:
        raise GitHubError(f"couldn't reach GitHub: {e.reason}")
    return body if raw else json.loads(body)


def show_patch(url):
    """Print the author line GitHub serves for <commit-url>.patch."""
    url = url.rstrip("/")
    if not url.endswith(".patch"):
        url += ".patch"
    print(dim(url))
    for line in get(url, raw=True).splitlines()[:8]:
        if line.startswith("From: "):
            email = line[line.find("<") + 1 : line.rfind(">")]
            print(line.replace(email, highlight(email), 1))
            if is_private(email):
                print(green("This commit uses a private noreply address."))
            else:
                print(red("This commit exposes a real email address."))
            return
    raise GitHubError(f"no From line in {url}")


def list_repos(user, limit, forks):
    repos, page = [], 1
    while len(repos) < limit:
        batch = get(f"{API}/users/{user}/repos?type=owner&sort=pushed&per_page=100&page={page}")
        for r in batch:
            if r["fork"] and not forks:
                continue
            repos.append(r["full_name"])
            if len(repos) == limit:
                break
        if len(batch) < 100:
            break
        page += 1
    if not repos:
        raise GitHubError(f"{user} has no public repos to check")
    return repos


def list_commits(repo, user, limit):
    commits, page = [], 1
    while len(commits) < limit:
        per = min(100, limit - len(commits))
        batch = get(f"{API}/repos/{repo}/commits?author={user}&per_page={per}&page={page}")
        commits.extend(batch)
        if len(batch) < per:
            break
        page += 1
    return repo, commits


def scan(user, max_repos, max_commits, forks):
    repos = list_repos(user, max_repos, forks)
    found, total, errors = {}, 0, []

    def add(email, name, repo, when):
        email = (email or "").strip().lower()
        if not email:
            return
        a = found.setdefault(email, {"email": email, "private": is_private(email), "commits": 0,
                                     "names": set(), "repos": set(), "first_seen": when, "last_seen": when})
        a["commits"] += 1
        if name:
            a["names"].add(name)
        a["repos"].add(repo)
        a["first_seen"] = min(a["first_seen"], when)
        a["last_seen"] = max(a["last_seen"], when)

    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs = [pool.submit(list_commits, r, user, max_commits) for r in repos]
        for job in jobs:
            try:
                repo, commits = job.result()
            except GitHubError as e:
                errors.append(e)
                continue
            total += len(commits)
            for c in commits:
                author, committer = c["commit"]["author"], c["commit"]["committer"]
                add(author["email"], author["name"], repo, author["date"])
                # The committer differs on rebases and web edits; GitHub's own web-flow address isn't the user's.
                ce = committer.get("email") or ""
                if ce and ce.lower() != (author["email"] or "").lower() and ce != "noreply@github.com":
                    add(ce, committer.get("name"), repo, author["date"])

    if errors and total == 0:
        raise errors[0]
    results = sorted(found.values(), key=lambda a: (a["private"], -a["commits"]))
    for a in results:
        a["names"], a["repos"] = sorted(a["names"]), sorted(a["repos"])
    return results, len(repos), total


def month(iso):
    return datetime.strptime(iso[:10], "%Y-%m-%d").strftime("%b %Y")


def report(user, found, n_repos, n_commits):
    print(f"{bold('commitleak')} {user}: {plural(n_repos, 'repo')}, {plural(n_commits, 'commit')} checked\n")
    if not found:
        print("No commits by this account in its public repos.")
        return
    exposed = 0
    for a in found:
        if a["private"]:
            label = green("private")
        else:
            label = red("EXPOSED")
            exposed += 1
        where = a["repos"][0] + (f" and {len(a['repos']) - 1} more" if len(a["repos"]) > 1 else "")
        print(f"{label}  {highlight(a['email'])}")
        print(f"         {plural(a['commits'], 'commit')}, {month(a['first_seen'])} to {month(a['last_seen'])}, in {where}")
        if a["names"]:
            print(f"         as {', '.join(a['names'])}")
    print()
    if not exposed:
        print(green("Every address in these commits is private."))
        return
    verb, them = ("is", "it") if exposed == 1 else ("are", "them")
    print(red(f"{exposed} of {plural(len(found), 'address')} {verb} public.")
          + f" Anyone can read {them} by adding .patch to one of your commit links.\n")
    print("""Hide your email from now on:
  1. GitHub > Settings > Emails: turn on "Keep my email addresses private"
     and "Block command line pushes that expose my email".
  2. git config --global user.email "<the noreply address shown on that page>"

Commits you already pushed keep the address they were made with.""")


def main():
    p = argparse.ArgumentParser(
        prog="commitleak",
        description="See which email addresses your public GitHub commits expose.",
        epilog="Set GITHUB_TOKEN to raise GitHub's limit from 60 to 5,000 requests an hour.")
    p.add_argument("target", help="your GitHub username, or a commit URL")
    p.add_argument("--repos", type=int, default=50, help="how many of your most recently pushed repos to check (default 50)")
    p.add_argument("--commits", type=int, default=100, help="how many of your latest commits to check in each repo (default 100)")
    p.add_argument("--forks", action="store_true", help="also check repos you forked")
    p.add_argument("--json", action="store_true", help="print the results as JSON")
    args = p.parse_args()

    target = args.target.strip()
    try:
        if "/commit/" in target:
            show_patch(target)
            return
        user = target.replace("https://github.com/", "").lstrip("@").strip("/")
        found, n_repos, n_commits = scan(user, args.repos, args.commits, args.forks)
    except GitHubError as e:
        sys.exit(f"commitleak: {e}")
    except KeyboardInterrupt:
        sys.exit(130)

    if args.json:
        print(json.dumps(found, indent=2))
    else:
        report(user, found, n_repos, n_commits)


if __name__ == "__main__":
    main()
