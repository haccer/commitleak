# commitleak

Your GitHub account might be exposing your email address.

Add `.patch` to the end of any commit link on GitHub and the commit's author email is right there in the `From:` line. commitleak checks your public commits and tells you which email addresses they expose, and how to hide yours.

## Run it

One file, standard library only. Python 3.8 or newer, nothing to install.

```bash
curl -O https://raw.githubusercontent.com/haccer/commitleak/main/commitleak.py
python3 commitleak.py <your-username>
```

```
commitleak you: 12 repos, 340 commits checked

EXPOSED  you@example.com
         41 commits, Mar 2021 to Nov 2026, in you/project and 4 more
         as Your Name
private  12345678+you@users.noreply.github.com
         299 commits, Dec 2023 to Dec 2026, in you/project and 9 more
         as you

1 of 2 addresses is public. Anyone can read it by adding .patch to one of your commit links.
```

Check what a single commit reveals:

```bash
python3 commitleak.py https://github.com/<owner>/<repo>/commit/<sha>
```

## Options

| Option | What it does |
| --- | --- |
| `--repos N` | How many of your most recently pushed repos to check (default 50) |
| `--commits N` | How many of your latest commits to check in each repo (default 100) |
| `--forks` | Also check repos you forked |
| `--json` | Print the results as JSON |

GitHub allows 60 requests an hour without a token. Set `GITHUB_TOKEN` to raise that to 5,000:

```bash
GITHUB_TOKEN=<your token> python3 commitleak.py <your-username>
```

## Hide your email

1. On GitHub, go to **Settings > Emails** and turn on **Keep my email addresses private** and **Block command line pushes that expose my email**.
2. Use the noreply address shown on that page for your commits:

```bash
git config --global user.email "<your noreply address>"
```

Commits you already pushed keep the address they were made with.

## License

MIT
