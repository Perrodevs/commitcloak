# CommitCloak

Find personal data in Git history and replace exposed email addresses in branches and tags.

![Scan showing a masked email, username, photo location and text match](docs/demo.svg)

[Español](README.es.md) · [Full guide](docs/guide.md)

## Install

Download [commitcloak.py](commitcloak.py). You need Git and Python 3.8 or later. No extra packages.

## Scan

```sh
python3 commitcloak.py scan .
python3 commitcloak.py scan . --find zone-42 --history --json
```

Emails are masked unless you use `--show`. Add `--history` to search old file versions with `--find`. This can take time.

## Clean

Set the variables to your remote URL, old email and [private address](https://github.com/settings/emails). Preview first.

```sh
python3 commitcloak.py clean "$REMOTE_URL" --email "$OLD_EMAIL" --to "$NOREPLY_EMAIL" --dry-run
```

Remove `--dry-run` to proceed. CommitCloak saves a backup, verifies files and history, asks for the repository name and pushes with `--force-with-lease`. Rewritten commits lose signatures. Clone again after pushing.

## Guard

```sh
python3 commitcloak.py guard .
python3 commitcloak.py guard . --remove
```

The local hook requires GitHub noreply addresses by default. Repeat `--allow DOMAIN` at installation to accept other domains.

## Limits

File contents, notes, pull request refs and forks stay unchanged. Check the warnings and contact [GitHub Support](https://support.github.com/contact) for affected pull request refs.

[MIT](LICENSE). Built with AI assistance (Claude).
