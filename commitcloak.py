#!/usr/bin/env python3
"""CommitCloak: find and remove the personal data your git history gives away."""

import argparse
import getpass
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

__version__ = "0.2.0"

NOREPLY = re.compile(r"(^|[@.])(noreply|no-reply)([@.]|$)|@(localhost|example\.(com|org|net))$|\.(invalid|example|test)$", re.I)
HOME_PATH = re.compile(r"(?:/Users/|/home/|[A-Za-z]:\\+Users\\+)([A-Za-z0-9._-]+)")
PLACEHOLDER_USERS = {
    "example", "user", "username", "usuario", "you", "your-name", "yourname", "name", "me",
    "test", "shared", "public", "runner", "root",
}
SKIPPED_FOLDERS = {"node_modules", ".Trash", "Library"}
SHOWN_EMAILS = 3


class CloakError(Exception):
    pass


def git(repo, *args, data=None):
    result = subprocess.run(["git", "--no-replace-objects", "-C", str(repo), *args], input=data, capture_output=True)
    if result.returncode:
        raise CloakError(result.stderr.decode("utf-8", "replace").strip() or f"git {args[0]} failed")
    return result.stdout


def text(repo, *args):
    return git(repo, *args).decode("utf-8", "replace")


def mask(email):
    """Hide most of an address, so a report is safe to share."""
    name, _, domain = email.partition("@")
    return f"{name[:2]}***@{domain}" if domain else f"{name[:2]}***"


# Scan

def find_repos(folder):
    folder = Path(folder).expanduser()
    if not folder.is_dir():
        raise CloakError(f"folder not found: {folder}")
    for current, folders, _ in os.walk(folder):
        if ".git" in folders or (Path(current) / ".git").is_file():
            yield Path(current)
            folders[:] = []
        else:
            folders[:] = [name for name in folders if name not in SKIPPED_FOLDERS]


def exposed_emails(repo):
    totals, tags = Counter(), Counter()
    for _, kind, raw in history_objects(repo):
        header, _, body = raw.partition(b"\n\n")
        addresses = re.findall(rb"^(?:author|committer| ?tagger) [^\n<]*<([^<>\n]+)>", header, re.M)
        if kind == b"commit":
            addresses += re.findall(rb"^Co-authored-by:[ \t]*[^\n<]*<([^<>\n]+)>", body, re.I | re.M)
        for address in dict.fromkeys(addresses):
            email = address.decode("utf-8", "replace")
            if "@" in email and not NOREPLY.search(email):
                totals[email] += 1
                if kind == b"tag":
                    tags[email] += 1
    return totals.most_common(), tags


def home_paths(repo):
    """Usernames in file paths, as {username: [place, ...]}."""
    found = {}
    result = subprocess.run(
        ["git", "-C", str(repo), "grep", "-znIE", r"/Users/|/home/|Users\\", "HEAD", "--"],
        capture_output=True,
    )
    # not splitlines(): files can contain other line separators, such as \r
    for line in result.stdout.decode("utf-8", "replace").split("\n"):
        if line.count("\0") < 2:
            continue
        file, number, content = line.split("\0", 2)
        file = file.partition(":")[2]
        for match in HOME_PATH.finditer(content):
            if match[1].lower() not in PLACEHOLDER_USERS and match[1].strip("."):
                places = found.setdefault(match[1], [])
                if f"{file}:{number}" not in places:
                    places.append(f"{file}:{number}")
    return found


def has_gps(data):
    """Whether a JPEG stores the location where it was taken."""
    if data[:2] != b"\xff\xd8":
        return False
    position = 2
    while position + 4 <= len(data) and data[position] == 0xFF and data[position + 1] != 0xDA:
        length = struct.unpack(">H", data[position + 2:position + 4])[0]
        segment = data[position + 4:position + 2 + length]
        if data[position + 1] == 0xE1 and segment[:6] == b"Exif\0\0":
            tiff = segment[6:]
            order = "<" if tiff[:2] == b"II" else ">"

            def entries(offset):
                count = struct.unpack_from(order + "H", tiff, offset)[0]
                for index in range(count):
                    yield struct.unpack_from(order + "HHII", tiff, offset + 2 + index * 12)

            try:
                for tag, _, _, value in entries(struct.unpack_from(order + "I", tiff, 4)[0]):
                    # 0x8825 points to the GPS block, where tag 2 is the latitude
                    if tag == 0x8825:
                        return any(gps_tag == 2 for gps_tag, *_ in entries(value))
            except struct.error:
                return False
        position += 2 + length
    return False


def photos_with_location(repo):
    files = text(repo, "ls-tree", "-r", "-z", "--name-only", "HEAD").split("\0")
    return [
        file for file in files
        if file.lower().endswith((".jpg", ".jpeg")) and has_gps(git(repo, "show", f"HEAD:{file}"))
    ]


def display_path(value, show):
    if show:
        return value
    return re.sub(r"[^/\\\s@]+@[^/\\\s@]+", lambda m: mask(m[0]), value)


def repo_report(repo, root, args):
    emails, tags = exposed_emails(repo)
    shown = emails if args.all else emails[:SHOWN_EMAILS]
    mine = getpass.getuser().lower()
    users = [{"username": name, "first_line": display_path(places[0], args.show), "lines": len(places)}
             for name, places in home_paths(repo).items() if args.all or name.lower() == mine]
    photos = [display_path(path, args.show) for path in photos_with_location(repo)]
    matches = list(find_matches(repo, args.find, args.history))
    for hit in matches:
        if hit.get("first_history"):
            hit["first_history"] = display_path(hit["first_history"], args.show)
        if hit["first_line"]:
            hit["first_line"] = display_path(hit["first_line"], args.show)
    if shown or users or photos or matches:
        return {
            "repository": display_path(repo.name if repo == root else str(repo.relative_to(root)), args.show),
            "emails": [{"email": email if args.show else mask(email), "commits": count - tags[email],
                        **({"tags": tags[email]} if tags[email] else {})}
                       for email, count in shown],
            "hidden_emails": len(emails) - len(shown),
            "usernames": users,
            "locations": photos,
            "matches": matches,
        }


def report_lines(report):
    for entry in report["emails"]:
        count = entry["commits"]
        parts = [f"{count} commit{'s' * (count != 1)}"] if count else []
        if entry.get("tags"):
            parts.append(f"{entry['tags']} tag{'s' * (entry['tags'] != 1)}")
        yield f"email     {entry['email']} in " + ", ".join(parts)
    if report["hidden_emails"]:
        yield f"          and {report['hidden_emails']} more"
    for user in report["usernames"]:
        more = f" and {user['lines'] - 1} more" if user["lines"] > 1 else ""
        yield f"username  {user['username']} in {user['first_line']}{more}"
    for photo in report["locations"]:
        yield f"location  {photo}"
    for hit in report["matches"]:
        yield find_line(hit)


def matching_lines(repo, revisions, term):
    needle = term.casefold()
    options = ["-znIFi", "-e", term] if term.isascii() else ["-znI", "-e", "."]
    for offset in range(0, len(revisions), 32):
        result = subprocess.run(
            ["git", "-C", str(repo), "grep", *options, *revisions[offset:offset + 32], "--"],
            capture_output=True,
        )
        if result.returncode not in (0, 1):
            raise CloakError("git grep failed during text search")
        for row in result.stdout.decode("utf-8", "replace").split("\n"):
            if row.count("\0") >= 2:
                path, number, content = row.split("\0", 2)
                revision, _, filename = path.partition(":")
                if needle in content.casefold():
                    prefix = "" if revision == "HEAD" else revision[:10] + ":"
                    yield f"{prefix}{filename}:{number}"


def find_matches(repo, terms, history):
    """Report one example per source without echoing sensitive search terms."""
    if not terms:
        return
    messages = git(repo, "log", "--branches", "--tags", "-z", "--format=%H%n%B")
    entries = [entry.partition("\n") for entry in messages.decode("utf-8", "replace").split("\0") if entry]
    older = []
    if history:
        head = text(repo, "rev-parse", "HEAD").strip()
        older = [oid for oid, _, _ in entries if oid != head]
    for index, term in enumerate(terms, 1):
        places = list(matching_lines(repo, ["HEAD"], term))
        matches = matching_lines(repo, older, term)
        first = next(matches, None)
        needle = term.casefold()
        commits = [oid for oid, _, body in entries if needle in body.casefold()]
        if places or commits or first:
            hit = {"index": index, "lines": len(places), "first_line": places[0] if places else None,
                   "commits": len(commits), "first_commit": commits[0][:10] if commits else None}
            if history:
                hit.update(history_lines=int(bool(first)) + sum(1 for _ in matches), first_history=first)
            yield hit


def find_line(hit):
    parts = []
    if hit["lines"]:
        more = f" and {hit['lines'] - 1} more" if hit["lines"] > 1 else ""
        parts.append(hit["first_line"] + more)
    if hit.get("history_lines"):
        parts.append(f"history {hit['first_history']} ({hit['history_lines']} lines)")
    if hit["commits"]:
        count = hit["commits"]
        parts.append(f"{count} commit{'s' * (count != 1)} ({hit['first_commit']})")
    return f"find #{hit['index']}   " + ", ".join(parts)


def scan(args):
    if args.history and not args.find:
        raise CloakError("--history requires --find")
    if any(not term.strip() or len(term.splitlines()) != 1 or term.endswith(("\n", "\r")) for term in args.find):
        raise CloakError("--find requires non-empty single-line text")
    root = Path(args.folder).expanduser()
    repos = sorted(find_repos(root))
    if not repos:
        raise CloakError("no git repositories found")

    reports = []
    for repo in repos:
        if subprocess.run(["git", "-C", str(repo), "rev-parse", "-q", "--verify", "HEAD"], capture_output=True).returncode:
            continue
        report = repo_report(repo, root, args)
        if report:
            reports.append(report)

    if args.json:
        print(json.dumps({"checked": len(repos), "exposed": len(reports), "repositories": reports}))
    else:
        for report in reports:
            print(f"\n{report['repository']}")
            print("\n".join(f"  {line}" for line in report_lines(report)))
        print(f"\n{len(repos)} repositories checked, {len(reports)} with something to review.")
    return 1 if reports else 0


# Clean

def rewrite_tag(repo, oid, new_ids, pattern, replacement):
    """Follow annotations even when the inner tag has no ref of its own."""
    if oid in new_ids:
        return new_ids[oid]
    raw = git(repo, "cat-file", "tag", oid)
    first, rest = raw.split(b"\n", 1)
    target = first.split()[1].decode()
    if rest.startswith(b"type tag\n"):
        rewrite_tag(repo, target, new_ids, pattern, replacement)
    if target not in new_ids and not pattern.search(rest):
        return None
    rest = re.sub(rb"^-----BEGIN (PGP|SSH) SIGNATURE-----.*", b"", rest, flags=re.M | re.S)
    raw = b"object " + new_ids.get(target, target).encode() + b"\n" + pattern.sub(replacement.encode(), rest)
    new_ids[oid] = git(repo, "hash-object", "-t", "tag", "-w", "--stdin", data=raw).decode().strip()
    return new_ids[oid]


def objects(repo, ids):
    """Read length-delimited objects in batches without decoding their contents."""
    for start in range(0, len(ids), 128):
        group = ids[start:start + 128]
        data = git(repo, "cat-file", "--batch", data=("\n".join(group) + "\n").encode())
        offset = 0
        for expected in group:
            end = data.find(b"\n", offset)
            fields = data[offset:end].split()
            if len(fields) != 3 or fields[0] != expected.encode() or not fields[2].isdigit():
                raise CloakError("could not read a reachable object, nothing was pushed")
            offset = end + 1
            end = offset + int(fields[2])
            if data[end:end + 1] != b"\n":
                raise CloakError("incomplete Git object, nothing was pushed")
            yield expected, fields[1], data[offset:end]
            offset = end + 1


def history_objects(repo):
    ids = text(repo, "rev-list", "--objects", "--no-object-names", "--filter=tree:0",
               "--branches", "--tags", "--").splitlines()
    for oid, kind, raw in objects(repo, ids):
        if kind in (b"commit", b"tag"):
            yield oid, kind, raw


def check_other_refs(repo, pattern):
    affected = []
    command = ["git", "--no-replace-objects", "-C", str(repo)]
    for ref in text(repo, "for-each-ref", "--format=%(refname)").splitlines():
        if ref.startswith(("refs/heads/", "refs/tags/")):
            continue
        pull = ref.startswith("refs/pull/")
        walk = ["rev-list", "--objects", "--no-object-names"]
        if pull:
            walk.append("--filter=tree:0")
        # Stream both the object list and the contents. Keep enough bytes to
        # match an escaped literal that straddles two chunks of a large note.
        found = False
        with subprocess.Popen(command + walk + [ref, "--"], stdout=subprocess.PIPE) as revs:
            with subprocess.Popen(command + ["cat-file", "--batch"], stdin=revs.stdout,
                                  stdout=subprocess.PIPE) as batch:
                revs.stdout.close()
                for header in batch.stdout:
                    fields = header.split()
                    if len(fields) != 3 or not fields[2].isdigit():
                        raise CloakError(f"could not inspect {ref}, nothing was pushed")
                    inspect = not pull or fields[1] in (b"commit", b"tag")
                    remaining = int(fields[2])
                    tail = b""
                    while remaining:
                        block = batch.stdout.read(min(65536, remaining))
                        if not block:
                            raise CloakError(f"incomplete object in {ref}, nothing was pushed")
                        remaining -= len(block)
                        if inspect and not found:
                            chunk = tail + block
                            found = bool(pattern.search(chunk))
                            tail = chunk[-len(pattern.pattern):]
                    if batch.stdout.read(1) != b"\n":
                        raise CloakError(f"incomplete object in {ref}, nothing was pushed")
        if revs.returncode or batch.returncode:
            raise CloakError(f"could not inspect {ref}, nothing was pushed")
        if found:
            affected.append(ref)
    return affected


def write_commits(repo, pending):
    """Let Git write a batch and confirm every ID used in child headers."""
    if not pending:
        return
    with tempfile.TemporaryDirectory(dir=repo) as folder:
        paths = []
        for index, (_, raw) in enumerate(pending):
            path = Path(folder) / str(index)
            path.write_bytes(raw)
            paths.append(f"{path.parent.name}/{index}\n")
        actual = git(repo, "hash-object", "-t", "commit", "-w", "--stdin-paths",
                     data="".join(paths).encode()).splitlines()
        if actual != [oid.encode() for oid, _ in pending]:
            raise CloakError("Git returned unexpected commit IDs, nothing was pushed")
    pending.clear()


def rewrite(repo, emails, replacement):
    """Replace emails in every commit and tag. Return updates, leak count and unmanaged refs."""
    pattern = re.compile(b"|".join(re.escape(email.encode()) for email in emails), re.I)
    affected = check_other_refs(repo, pattern)
    new_ids = {}

    history = text(repo, "rev-list", "--reverse", "--topo-order", "--parents", "--branches", "--tags")
    leaking = set()
    pending = []
    parents_by_id = {}
    for line in history.splitlines():
        commit, *parents = line.split()
        parents_by_id[commit] = parents
    for commit, _, original in objects(repo, list(parents_by_id)):
        parents = parents_by_id[commit]
        if pattern.search(original):
            leaking.add(commit)
        elif not any(parent in new_ids for parent in parents):
            continue
        header, _, message = original.partition(b"\n\n")
        kept, skip = [], False
        for field in header.split(b"\n"):
            # Embedded tags and signatures describe the original history.
            skip = field.startswith((b"gpgsig", b"mergetag ")) or (skip and field.startswith(b" "))
            if skip:
                continue
            key, _, value = field.partition(b" ")
            if key == b"parent":
                value = new_ids.get(value.decode(), value.decode()).encode()
                field = key + b" " + value
            kept.append(field)
        raw = pattern.sub(replacement.encode(), b"\n".join(kept) + b"\n\n" + message)
        # Parents must be known before the batch is written, including in SHA-256 repos.
        algorithm = "sha256" if len(commit) == 64 else "sha1"
        oid = hashlib.new(algorithm, b"commit %d\0" % len(raw) + raw).hexdigest()
        new_ids[commit] = oid
        pending.append((oid, raw))
        if len(pending) == 128:
            write_commits(repo, pending)
    write_commits(repo, pending)

    changed = {}
    refs = text(repo, "for-each-ref", "--format=%(refname) %(objecttype) %(objectname)", "refs/heads", "refs/tags")
    for line in refs.splitlines():
        ref, kind, old = line.rsplit(" ", 2)
        new = new_ids.get(old)
        if kind == "tag":
            new = rewrite_tag(repo, old, new_ids, pattern, replacement)
        if new:
            before, after = (text(repo, "rev-parse", f"{item}^{{tree}}") for item in (old, new))
            if before != after:
                raise CloakError(f"the files of {ref} would change, nothing was pushed")
            git(repo, "update-ref", ref, new, old)
            changed[ref] = (old, new)
    for oid, kind, raw in history_objects(repo):
        if pattern.search(raw):
            raise CloakError(f"verification failed: email remains in {kind.decode()} {oid[:10]}, nothing was pushed")
    return changed, len(leaking), affected


def retry_readonly(function, path, error):
    """Git for Windows can leave read-only objects in the unused backup."""
    if os.name != "nt" or not isinstance(error[1], PermissionError):
        raise error[1]
    os.chmod(path, 0o600)
    function(path)


def clean(args):
    source = args.repo
    if Path(source).expanduser().is_dir() and not args.repo.endswith(".git"):
        source = text(Path(source).expanduser(), "remote", "get-url", "origin").strip()
    if "@" not in args.to or any(args.to.lower() == email.lower() for email in args.email):
        raise CloakError("--to must be a different email address")

    name = re.split(r"[/:]", source.replace("\\", "/").rstrip("/"))[-1]
    name = name[:-4] if name.endswith(".git") else name
    backups = Path(args.backup).expanduser()
    backups.mkdir(parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix=f"{name}-{time.strftime('%Y%m%d-%H%M%S')}-", dir=backups)) / f"{name}.git"

    print(f"Downloading {name}...")
    try:
        git(".", "clone", "-q", "--mirror", source, str(backup))
    except (CloakError, OSError, KeyboardInterrupt):
        shutil.rmtree(backup.parent, onerror=retry_readonly)
        raise
    print(f"Backup:   {backup.resolve()}", flush=True)

    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder) / f"{name}.git"
        shutil.copytree(backup, work)
        changed, commits, affected = rewrite(work, args.email, args.to)
        warning = "Warning: matching email remains in these unchanged refs: " + ", ".join(affected)
        if any(ref.startswith("refs/pull/") for ref in affected):
            warning += "\nFor read-only pull request refs, contact https://support.github.com/contact"
        if affected:
            print(warning)
        if not changed:
            shutil.rmtree(backup.parent, onerror=retry_readonly)
            print("Removed unused backup.")
            if affected:
                print("Matches only in unmanaged refs, nothing was pushed.")
            else:
                print("No matching email in the inspected commits and tags.")
            return 0

        print(f"Commits:  {commits} with your email")
        print(f"Updates:  {', '.join(ref.split('/', 2)[2] for ref in changed)}")
        print("Files:    identical")
        if args.dry_run:
            print("Dry run, nothing was pushed.")
            if affected:
                print(warning)
            return 0

        print("\nThis replaces the history of the remote repository.")
        print("Push pending work first, and clone again afterwards.")
        try:
            answer = input(f"Type {name} to continue: ")
        except EOFError:
            answer = ""
        if answer.strip() != name:
            print("Cancelled, nothing was pushed.")
            if affected:
                print(warning)
            return 1

        subprocess.run(["git", "-C", str(work), "config", "--unset-all", "remote.origin.mirror"], capture_output=True)
        push = []
        for ref, (old, _) in changed.items():
            # refuse to overwrite anything pushed since the download
            push += [f"--force-with-lease={ref}:{old}", f"{ref}:{ref}"]
        try:
            git(work, "push", "-q", "--atomic", "origin", *push)
        except CloakError:
            if affected:
                print(warning)
            raise
    print("Updated the listed branches and tags. Use the new address for future commits.")
    print(f'  git config --global user.email "{args.to}"')
    if affected:
        print(warning)
    return 0


# Guard

GUARD = br"""#!/bin/sh
# CommitCloak pre-commit
for role in GIT_AUTHOR_IDENT GIT_COMMITTER_IDENT
do
    ident=$(git var "$role") || exit 1
    email=${ident##*<}
    email=${email%%>*}
    if ! printf '%s\n' "$email" | grep -Eiq '^[^@[:space:]]+@users\.noreply\.github\.com$'
    then
        echo "CommitCloak: use a GitHub noreply address for both author and committer." >&2
        exit 1
    fi
done
"""


def guard_script(domains):
    if not domains:
        return GUARD
    label = r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
    if any(len(domain) > 253 or not re.fullmatch(rf"{label}(?:\.{label})+", domain)
           for domain in domains):
        raise CloakError("--allow requires an exact domain without wildcards")
    extra = sorted(set(domain.lower() for domain in domains))
    marker = b"# allow " + " ".join(extra).encode() + b"\n"
    pattern = "|".join(re.escape(domain) for domain in ["users.noreply.github.com"] + extra)
    return (GUARD.replace(b"#!/bin/sh\n", b"#!/bin/sh\n" + marker)
            .replace(br"users\.noreply\.github\.com", b"(" + pattern.encode() + b")")
            .replace(b"a GitHub noreply", b"an allowed private"))


def owned_hook(data):
    if data == GUARD:
        return True
    if not data.startswith(b"#!/bin/sh\n# allow "):
        return False
    domains = data.split(b"\n", 2)[1][8:].decode("ascii", "replace").split()
    return data == guard_script(domains)


def guard(args):
    if args.remove and args.allow:
        raise CloakError("--remove and --allow cannot be combined")
    script = guard_script(args.allow)
    repo = Path(args.folder).expanduser()
    if text(repo, "rev-parse", "--is-inside-work-tree").strip() != "true":
        raise CloakError("guard requires a working tree")
    config = subprocess.run(["git", "-C", str(repo), "config", "--get", "core.hooksPath"],
                            capture_output=True)
    if config.returncode != 1:
        raise CloakError("guard requires the default Git hooks directory")
    hook = repo / text(repo, "rev-parse", "--git-path", "hooks/pre-commit").rstrip("\n")
    try:
        if hook.parent.is_symlink() or hook.is_symlink():
            raise CloakError("refusing to modify a symlinked hook or hooks directory")
        if args.remove:
            if not hook.is_file() or not owned_hook(hook.read_bytes()):
                raise CloakError("no unmodified CommitCloak hook found")
            hook.unlink()
            print("Removed CommitCloak pre-commit hook.")
        else:
            hook.parent.mkdir(exist_ok=True)
            with hook.open("xb") as stream:
                stream.write(script)
            hook.chmod(0o755)
            print("Installed CommitCloak pre-commit hook.")
    except FileExistsError:
        raise CloakError("a pre-commit hook already exists")
    except OSError as error:
        raise CloakError(f"could not update pre-commit hook: {error.strerror}") from error
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="commitcloak", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    command = commands.add_parser("scan", help="report personal data in your local repositories")
    command.add_argument("folder", nargs="?", default=".", help="a repository, or a folder that contains some")
    command.add_argument("--show", action="store_true", help="print full email addresses")
    command.add_argument("--all", action="store_true", help="include every email, and usernames other than yours")
    command.add_argument("--find", action="append", default=[], metavar="TEXT",
                         help="find literal text in HEAD and commit messages, repeatable")
    command.add_argument("--json", action="store_true", help="write the report as JSON")
    command.add_argument("--history", action="store_true", help="also search past file snapshots (slow)")
    command.set_defaults(run=scan)

    command = commands.add_parser("clean", help="replace your email in the history of a remote repository")
    command.add_argument("repo", help="repository URL, or a local clone of it")
    command.add_argument("--email", action="append", required=True, help="address to remove, can be repeated")
    command.add_argument("--to", required=True, help="address to use instead")
    command.add_argument("--backup", default="~/commitcloak-backups", help="where to save the original history")
    command.add_argument("--dry-run", action="store_true", help="do everything except push")
    command.set_defaults(run=clean)

    command = commands.add_parser("guard", help="install a GitHub noreply pre-commit hook")
    command.add_argument("folder", nargs="?", default=".", help="local working tree")
    command.add_argument("--remove", action="store_true", help="remove an unchanged CommitCloak hook")
    command.add_argument("--allow", action="append", default=[], metavar="DOMAIN",
                         help="also allow this exact email domain, repeatable")
    command.set_defaults(run=guard)

    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except CloakError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
