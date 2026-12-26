# CommitCloak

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

Check one repository, or a folder that contains several:

```sh
python3 commitcloak.py scan ~/Projects
```

```text
my-app
  email     pe***@gmail.com in 32 commits
  username  alice in docs/setup.md:12
  location  photos/beach.jpg

8 repositories checked, 1 with something to review.
```

| It looks for | Where |
| --- | --- |
| Email addresses | Authors and committers of every branch and tag |
| Your computer's username | Paths like `/Users/alice` in the current files |
| Where a photo was taken | GPS data in the current JPEG files |

Emails are masked so you can share the report. Add `--show` to see them.

The report lists up to three emails per repository, which can belong to other contributors, and only your own username. Add `--all` to see everything.

## Clean

Replace your address in a repository you own:

```sh
python3 commitcloak.py clean https://github.com/you/my-app \
  --email you@gmail.com \
  --to 123456+you@users.noreply.github.com
```

You can find your private GitHub address in [your email settings](https://github.com/settings/emails). Add `--dry-run` to see the result without pushing.

CommitCloak then:

1. Saves the original history in `~/commitcloak-backups`.
2. Replaces the email in commits, tags and commit messages, such as `Co-authored-by` lines.
3. Checks that the files in every branch and tag are identical.
4. Asks you to type the repository name before it pushes.
5. Stops if someone pushed new work in the meantime.

### Before you clean

- **History is rewritten.** Affected commits get new IDs and lose their signatures. Everyone needs to clone the repository again.
- **Old clones bring the email back** if you push from them.
- **GitHub keeps some copies.** Old commits can stay reachable by direct link, in forks and in pull requests. Ask [GitHub Support](https://support.github.com/contact) to remove them.
- **It doesn't look for passwords or API keys.** Use [Gitleaks](https://github.com/gitleaks/gitleaks) for that, and revoke any key you published.

## Stop new leaks

```sh
git config --global user.email "123456+you@users.noreply.github.com"
```

## Test

```sh
python3 -m unittest discover tests
```

## License

[MIT](LICENSE). Built with AI assistance (Claude).
