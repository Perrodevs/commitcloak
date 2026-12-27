# CommitCloak 0.2.0

![CommitCloak scan results for two fictional repositories](docs/demo.svg)

**Find and remove the personal data your git history gives away.**

[Español](README.es.md)

Every commit stores your email address, and anyone can read it in a public repository. CommitCloak finds those leaks on your computer and can replace the address in the history you already published.

It is one Python file with no dependencies. Nothing is uploaded, except the history you choose to push to your own repository.

## Install

You need Git and Python 3.8 or later.

```sh
curl -O https://raw.githubusercontent.com/Perrodevs/commitcloak/main/commitcloak.py
```

## Scan

Check one repository or a folder containing several. The default is the current directory.

```sh
python3 commitcloak.py scan .
python3 commitcloak.py scan . --find "zone-42" --find "grid+7" --json
```

- Checks authors, committers, `Co-authored-by` lines and annotated taggers (including embedded `mergetag` headers) on local branches and tags. Skips noreply addresses and some example domains.
- Checks files in the current commit (`HEAD`) for home-directory usernames and JPEG GPS data. Uncommitted changes are excluded.
- Each `--find` searches for literal text, ignoring case, in text files at `HEAD` and commit messages on those branches and tags. `find #1` means the first term. The report counts matching lines and commits and gives one location of each kind without printing their contents.
- By default you see up to three addresses per repository and only your own username. Use `--all` to include the rest. Use `--show` to reveal addresses. Check filenames and usernames before sharing a report.
- `--json` applies the same filters. `checked` counts detected repositories, including empty ones. `exposed` counts those with findings and `repositories` lists their details. In `matches`, `index` starts at 1.

- Use `scan . --find "zone-42" --history` to also search past snapshots and other local branches and tags. This can be slow and is off by default. A matching line counts once per commit snapshot. The summary includes one example with commit, file and line. JSON includes `history_lines` and `first_history`.
- Each email counts once per commit or annotated tag. JSON includes `tags` when applicable.

The exit code for `scan` is 0 for no findings, 1 for findings and 2 for usage or handled errors. Diagnostics go to stderr.

## Clean

Set the variables to your repository URL, old address and private GitHub address. Preview the rewrite first.

```sh
python3 commitcloak.py clean "$REMOTE_URL" \
  --email "$OLD_EMAIL" \
  --to "$NOREPLY_EMAIL" --dry-run
```

You can find your private GitHub address in [your email settings](https://github.com/settings/emails). Remove `--dry-run` only when ready to confirm the push.

CommitCloak then:

1. Saves the original history in `~/commitcloak-backups`.
2. Replaces the email in commits, tags and commit messages, such as `Co-authored-by` lines.
3. Checks that the files in every branch and tag are identical.
4. Asks you to type the repository name before it pushes.
5. Pushes atomically with `--force-with-lease`. If an affected remote ref changed, the push stops.

Rewriting a commit removes its signatures and entire `mergetag` headers. Before confirmation, `clean` reads every commit and tag object reachable from branches and tags again. Any remaining requested address blocks the push.

### Before you clean

- **History is rewritten.** Affected commits get new IDs and lose their signatures. Everyone needs to clone the repository again.
- **Old clones bring the email back** if you push from them.
- **GitHub keeps some copies.** Old commits can stay reachable by direct link, in forks and in pull requests. Ask [GitHub Support](https://support.github.com/contact) to remove them.
- **It doesn't look for passwords or API keys.** Use [Gitleaks](https://github.com/gitleaks/gitleaks) for that, and revoke any key you published.

## Prevent new leaks

From the repository, configure your GitHub private address and install the local hook.

```sh
git config user.email "$NOREPLY_EMAIL"
python3 commitcloak.py guard .
```

By default, the `pre-commit` hook requires both author and committer to use `@users.noreply.github.com`. It refuses existing hooks and custom `core.hooksPath` settings. Run `python3 commitcloak.py guard . --remove` to remove an unchanged copy. This local check can be bypassed with `--no-verify`. Install it separately in each clone.

To add private domains at installation, use `python3 commitcloak.py guard . --allow users.noreply.gitlab.com`. Repeat `--allow` for additional exact domains. GitHub remains allowed. Remove an existing hook before changing its list.

## Known limits

- `clean` preserves file contents. Addresses inside files and original backups need separate review.
- Only refs advertised by the remote are visible. If other refs such as `refs/notes` or `refs/pull` expose a requested address, `clean` lists them and stops without changing them.
- `--history` extends only `--find`. Git skips binary files. Text searches assume UTF-8 and can miss other encodings.

## Test

```sh
python3 -m unittest discover tests
```

The SSH signature test skips if `ssh-keygen` is missing. Run `python3 tests/benchmark.py` separately to time 5,000 temporary commits.

## License

[MIT](LICENSE). Built with AI assistance (Claude).
