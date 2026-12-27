# Changelog

## 0.2.0

- Run the test suite on Linux, macOS and Windows with read-only repository access. Include Python 3.8 on Linux.
- Handle Windows repository separators and read-only Git objects during backup cleanup.
- Rewrite nested annotated tags so outer tags follow the cleaned history. Add regression coverage for merges, signature headers, legacy message bytes and empty remotes.
- Search committed text files and commit messages with repeatable, case-insensitive `scan --find`.
- Export the same findings with `scan --json`. Email addresses stay masked unless `--show` is set.
- Install a local GitHub noreply check with `guard` and remove an unchanged hook with `guard --remove`.
- Check complete commit objects, drop stale embedded tags from rewritten commits and verify all reachable branch and tag metadata before confirmation. Warn about matches in unmanaged refs before confirmation and after updating branches and tags.
- Include taggers, embedded taggers and co-authors in scan reports. Search past text file snapshots with optional `--history`.
- Accept additional exact private email domains with repeated `guard --allow`.
- Test real SSH signatures with ephemeral keys and verify atomic rejection of a competing push.
- Batch commit reads and writes, check Git's returned object IDs and add an opt-in 5,000-commit benchmark.
- Stream notes and skip file contents in pull request refs. Report backups immediately after cloning and remove incomplete clones.
- Run automatic maintenance in the foreground during benchmarks and check pack integrity. Include a reproducible terminal demo and bilingual guides.
