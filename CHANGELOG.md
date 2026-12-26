# Changelog

## Unreleased

- Run the test suite on Linux, macOS and Windows with read-only repository access. Include Python 3.8 on Linux.
- Handle Windows repository separators and read-only Git objects during backup cleanup.
- Rewrite nested annotated tags so outer tags follow the cleaned history. Add regression coverage for merges, signature headers, legacy message bytes and empty remotes.
- Search committed text files and commit messages with repeatable, case-insensitive `scan --find`.
- Export the same findings with `scan --json`. Email addresses stay masked unless `--show` is set.
- Install a local GitHub noreply check with `guard` and remove an unchanged hook with `guard --remove`.
