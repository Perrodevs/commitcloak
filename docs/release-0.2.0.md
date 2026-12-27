# CommitCloak 0.2.0

CommitCloak scans local repositories for exposed identities and can rewrite the email addresses you select in remote branches and tags. It remains a single Python file requiring Git and Python 3.8 or later.

## Highlights

- **Scan** includes authors, committers, annotated taggers, embedded merge tags and co-authors. Use repeated `--find` terms to check text files and commit messages. Add `--history` for older snapshots or `--json` for automation. Addresses remain masked unless you pass `--show`.
- **Clean** follows nested tags and merge parents, preserves file trees and checks rewritten commit and tag objects before confirmation. It reports the backup path as soon as cloning finishes. Atomic updates use a separate lease for each changed ref.
- **Guard** installs a local pre-commit hook checking both identities. GitHub noreply addresses are accepted by default. Add exact domains with `--allow` or remove the unchanged hook with `--remove`.

## Read before rewriting

Start with `--dry-run`. Rewritten commits change IDs and lose signatures and embedded merge tags. Keep the original backup private and coordinate fresh clones with collaborators.

A matching pull request ref, note or other unmanaged ref no longer prevents branch and tag updates. Review the warnings before confirming and after the push. If matches exist only outside branches and tags, nothing is pushed. For read-only pull request refs, contact [GitHub Support](https://support.github.com/contact).

Only advertised refs can be inspected. Pull request checks cover commits and tags. Notes are read in chunks, including their contents. Files, forks and cached copies can still contain personal data. Guard is local to each clone and can be bypassed.

[Usage guide](guide.md) · [Guía en español](guide.es.md) · [Changes](../CHANGELOG.md)
