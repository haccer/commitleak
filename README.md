# commitleak

Your GitHub account might be exposing your email address.

Add `.patch` to the end of any commit link on GitHub and the author's email is right there in the `From:` line. commitleak checks the latest commit on your latest repo and tells you in about a second whether your email is out there, and how to hide it.

## Run it

One file, standard library only. Python 3.8 or newer, nothing to install.

```bash
curl -O https://raw.githubusercontent.com/haccer/commitleak/main/commitleak.py
python3 commitleak.py <your-username>
```

```
https://github.com/you/project/commit/1a2b3c4d.patch
From: Your Name <you@example.com>
EXPOSED. Anyone can see this email by adding .patch to a commit link.
```

Check one commit instead:

```bash
python3 commitleak.py https://github.com/<owner>/<repo>/commit/<sha>
```

Add `-s` (or `--silent`) to print only the email address, nothing else. When no email is found it prints nothing and exits with 1, so it drops straight into scripts:

```bash
python3 commitleak.py -s <username>
```

Add `--json` for machine-readable output.

It usually makes two requests: your most recently pushed repo (forks are skipped), then your latest commit in it. If that repo has no commits by you, it tries your next repo, up to three. A commit link takes one request.

If there's nothing public to check, it says so: an account with no public repos (commits in private repos can't be seen by anyone else), one with only forks, an organization, or commits that use an email not on the account.

## Hide your email

1. On GitHub, go to **Settings > Emails** and turn on **Keep my email addresses private** and **Block command line pushes that expose my email**.
2. Use the noreply address shown on that page for your commits:

```bash
git config --global user.email "<your noreply address>"
```

Commits you already pushed keep the email they were made with.

## License

MIT
