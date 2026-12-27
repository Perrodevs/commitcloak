import contextlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import commitcloak

OLD = "private.fixture@mail.demo.local"
NEW = "123+fixture@users.noreply.github.com"
OTHER = "other@mail.demo.local"


def git(folder, *args):
    return subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True, text=True).stdout.strip()


def commit(folder, email, message):
    file = folder / "file.txt"
    file.write_text(file.read_text() + message if file.exists() else message)
    git(folder, "add", "-A")
    git(folder, "-c", f"user.email={email}", "-c", "user.name=Someone", "commit", "-qm", message)


def jpeg(with_gps):
    pointer = struct.pack("<HHII", 0x8825, 4, 1, 26) if with_gps else struct.pack("<HHII", 0x0112, 3, 1, 1)
    gps = struct.pack("<H", 1) + struct.pack("<HHII", 2, 5, 3, 0) + bytes(4)
    exif = b"Exif\0\0II*\0" + struct.pack("<I", 8) + struct.pack("<H", 1) + pointer + bytes(4) + gps
    return b"\xff\xd8\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif + b"\xff\xda"


class CommitCloakTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.remote = self.root / "demo.git"
        self.local = self.root / "work" / "demo"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.remote)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.local)], check=True)
        git(self.local, "remote", "add", "origin", str(self.remote))

    def push(self):
        git(self.local, "push", "-q", "origin", "--all")
        git(self.local, "push", "-q", "origin", "--tags")

    def run_tool(self, *args, answer=""):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output), \
                mock.patch("getpass.getuser", return_value="fixture42"), \
                mock.patch("builtins.input", return_value=answer):
            code = commitcloak.main(list(args))
        return code, output.getvalue()

    def clean(self, *extra, answer="demo"):
        return self.run_tool("clean", str(self.remote), "--email", OLD, "--to", NEW,
                             "--backup", str(self.root / "backup"), *extra, answer=answer)

    def test_retry_readonly(self):
        remove = mock.Mock()
        with mock.patch.object(os, "name", "nt"), mock.patch.object(os, "chmod") as chmod:
            commitcloak.retry_readonly(remove, "object", (None, PermissionError()))
            chmod.assert_called_once_with("object", 0o600)
            remove.assert_called_once_with("object")
        with self.assertRaises(FileNotFoundError):
            commitcloak.retry_readonly(remove, "object", (None, FileNotFoundError()))

    def test_scan_reports_and_masks_emails(self):
        commit(self.local, OLD, "one")
        code, output = self.run_tool("scan", str(self.root / "work"))
        self.assertEqual(code, 1)
        self.assertIn("pr***@mail.demo.local in 1 commit", output)
        self.assertNotIn(OLD, output)

    def test_scan_reports_usernames_and_photo_locations(self):
        (self.local / "notes.md").write_text("/Users/fixture42/app and /Users/example/app")
        (self.local / "beach.jpg").write_bytes(jpeg(True))
        (self.local / "logo.jpg").write_bytes(jpeg(False))
        commit(self.local, NEW, "one")
        code, output = self.run_tool("scan", str(self.local))
        self.assertEqual(code, 1)
        self.assertIn("fixture42 in notes.md:1", output)
        self.assertNotIn("example", output)
        self.assertIn("beach.jpg", output)
        self.assertNotIn("logo.jpg", output)

    def test_scan_handles_unusual_line_separators_and_file_names(self):
        filename = "a b.txt" if os.name == "nt" else "a:b.txt"
        (self.local / filename).write_bytes("one\r/Users/fixture42/app\x0ctwo\u2028three\n".encode())
        commit(self.local, NEW, "one")
        code, output = self.run_tool("scan", str(self.root / "work"))
        self.assertEqual(code, 1)
        self.assertIn(f"fixture42 in {filename}:1", output)

    def test_scan_is_short_unless_all_is_used(self):
        (self.local / "log.txt").write_text("/Users/fixture42/a\n/Users/fixture42/b\n/home/someone/c\n")
        for number in range(5):
            commit(self.local, f"p{number}@mail.demo.local", str(number))
        commit(self.local, "bot@fixture.invalid", "bot")
        _, output = self.run_tool("scan", str(self.local))
        self.assertIn("fixture42 in log.txt:1 and 1 more", output)
        self.assertNotIn("someone", output)
        self.assertEqual(output.count("email "), 3)
        self.assertIn("and 2 more", output)
        _, output = self.run_tool("scan", str(self.local), "--all")
        self.assertIn("someone in log.txt:3", output)
        self.assertEqual(output.count("email "), 5)
        self.assertNotIn("invalid", output)

    def test_find_repeated_literal_and_short(self):
        commit(self.local, NEW, "prefix\n\nSECTOR.42")
        (self.local / "file.txt").write_text("sector.42\nSector.42\nGRID+7\n")
        (self.local / "data.bin").write_bytes(b"\0GRID+7")
        commit(self.local, NEW, "next")
        code, output = self.run_tool("scan", str(self.local), "--find", "SeCtor.42", "--find", "grid+7")
        self.assertEqual(code, 1)
        self.assertIn("find #1", output)
        self.assertIn("file.txt:1 and 1 more", output)
        self.assertIn("1 commit", output)
        self.assertIn("find #2", output)
        self.assertIn("file.txt:3", output)
        self.assertNotIn("SECTOR", output)
        self.assertNotIn("data.bin", output)
        self.assertEqual(self.run_tool("scan", str(self.local), "--find", "sector.*")[0], 0)

    def test_find_unicode(self):
        (self.local / "data.txt").write_bytes("ZÓNA".encode())
        commit(self.local, NEW, "base")
        self.assertIn("data.txt:1", self.run_tool("scan", str(self.local), "--find", "zóna")[1])

    def test_find_message_only_and_invalid_term(self):
        commit(self.local, NEW, "base")
        git(self.local, "-c", "user.name=Fixture", "-c", f"user.email={NEW}",
            "commit", "--allow-empty", "-m", "archive", "-m", "GRID-9")
        code, output = self.run_tool("scan", str(self.local), "--find", "grid-9")
        self.assertEqual(code, 1)
        self.assertIn(git(self.local, "rev-parse", "HEAD")[:10], output)
        self.assertEqual(self.run_tool("scan", str(self.local), "--find", " ")[0], 2)

    def test_json_matches_text_and_masks_paths(self):
        (self.local / (OLD + ".jpg")).write_bytes(jpeg(True))
        (self.local / "notes").write_text("/home/fixture42/project")
        commit(self.local, OLD, "zone")
        args = ("scan", str(self.local), "--json", "--find", "zone")
        code, output = self.run_tool(*args)
        self.assertEqual(code, 1)
        self.assertNotIn(OLD, output)
        report = json.loads(output)
        self.assertEqual((report["checked"], report["exposed"]), (1, 1))
        repo = report["repositories"][0]
        self.assertEqual(repo["emails"], [{"email": commitcloak.mask(OLD), "commits": 1}])
        self.assertEqual(repo["usernames"][0]["first_line"], "notes:1")
        self.assertEqual(repo["locations"], [commitcloak.mask(OLD) + ".jpg"])
        self.assertEqual(repo["matches"][0]["commits"], 1)
        shown = json.loads(self.run_tool(*args, "--show")[1])["repositories"][0]
        self.assertEqual(shown["emails"][0]["email"], OLD)
        self.assertEqual(shown["locations"], [OLD + ".jpg"])

    def test_json_empty_and_all(self):
        args = ("scan", str(self.local), "--json")
        code, output = self.run_tool(*args)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output), {"checked": 1, "exposed": 0, "repositories": []})
        for n in range(4):
            commit(self.local, f"p{n}@mail.demo.local", "zone")
        self.assertEqual(json.loads(self.run_tool(*args)[1])["repositories"][0]["hidden_emails"], 1)
        repo = json.loads(self.run_tool(*args, "--all")[1])["repositories"][0]
        self.assertEqual(len(repo["emails"]), 4)
        self.assertEqual(repo["hidden_emails"], 0)

    def test_guard_install_enforce_remove(self):
        args = ("guard", str(self.local))
        self.assertEqual(self.run_tool(*args)[0], 0)
        self.assertEqual(self.run_tool(*args)[0], 2)
        for author, committer in [(OLD, NEW), (NEW, OLD), (NEW, "noreply@fixture.invalid")]:
            with mock.patch.dict(os.environ, GIT_AUTHOR_EMAIL=author, GIT_COMMITTER_EMAIL=committer):
                with self.assertRaises(subprocess.CalledProcessError) as error:
                    commit(self.local, NEW, "blocked")
                self.assertIn("CommitCloak", error.exception.stderr)
        with self.assertRaises(subprocess.CalledProcessError) as error:
            git(self.local, "-c", "user.name=Fixture", "-c", f"user.email={NEW}",
                "commit", "--allow-empty", "--author", f"Fixture <{OLD}>", "-m", "blocked")
        self.assertIn("CommitCloak", error.exception.stderr)
        commit(self.local, NEW, "allowed")
        self.assertEqual(self.run_tool(*args, "--remove")[0], 0)
        commit(self.local, OLD, "allowed")
        self.assertEqual(git(self.local, "rev-list", "--count", "HEAD"), "2")

    def test_guard_preserves_existing_and_edited_hooks(self):
        hook = self.local / ".git" / "hooks" / "pre-commit"
        args = ("guard", str(self.local))
        hook.parent.mkdir(exist_ok=True)
        for data in (b"custom", commitcloak.GUARD + b"# edited"):
            hook.write_bytes(data)
            self.assertEqual(self.run_tool(*args)[0], 2)
            self.assertEqual(self.run_tool(*args, "--remove")[0], 2)
            self.assertEqual(hook.read_bytes(), data)

    def test_guard_refuses_custom_paths_and_bare_repos(self):
        git(self.local, "config", "core.hooksPath", "shared")
        for repo in (self.local, self.remote, self.root):
            self.assertEqual(self.run_tool("guard", str(repo))[0], 2)
        self.assertFalse((self.local / "shared").exists())

    def test_scan_passes_clean_repositories(self):
        commit(self.local, NEW, "one")
        self.assertEqual(self.run_tool("scan", str(self.local))[0], 0)

    def merge_with_annotation(self, tagger, side):
        commit(self.local, NEW, "base")
        git(self.local, "checkout", "-qb", "side")
        commit(self.local, side, "side")
        target = git(self.local, "rev-parse", "HEAD")
        git(self.local, "checkout", "-q", "main")
        git(self.local, "-c", "user.name=Fixture", "-c", f"user.email={NEW}",
            "merge", "--no-ff", "-m", "merge", "side")
        head = git(self.local, "cat-file", "commit", "HEAD").split("\n\n")[0]
        raw = (f"{head}\nmergetag object {target}\n type commit\n tag sample\n"
               f" tagger Fixture <{tagger}> 1000000000 +0000\n \n annotation\n\nmerge\n")
        oid = commitcloak.git(self.local, "hash-object", "-t", "commit", "-w", "--stdin", data=raw.encode())
        git(self.local, "update-ref", "refs/heads/main", oid.decode().strip())
        self.push()

    def test_clean_only_mergetag_leaks(self):
        self.merge_with_annotation(OLD, NEW)
        code, output = self.clean()
        self.assertEqual(code, 0, output)
        self.assertNotIn("not in this repository", output)
        self.assertNotIn(OLD, git(self.remote, "cat-file", "commit", "main"))

    def test_clean_drops_stale_mergetag(self):
        self.merge_with_annotation(OTHER, OLD)
        code, output = self.clean()
        self.assertEqual(code, 0, output)
        raw = git(self.remote, "cat-file", "commit", "main")
        self.assertNotIn("mergetag ", raw)
        self.assertNotIn("annotation", raw)
        self.assertEqual(git(self.remote, "rev-parse", "main^2"), git(self.remote, "rev-parse", "side"))

    def test_clean_warns_about_notes_and_pull_refs(self):
        commit(self.local, NEW, "base")
        git(self.local, "-c", "user.name=Fixture", "-c", f"user.email={NEW}",
            "notes", "add", "-m", OLD)
        self.push()
        git(self.local, "push", "origin", "refs/notes/commits")
        commit(self.local, OLD, "review")
        git(self.local, "push", "origin", "HEAD:refs/pull/7/head")
        code, output = self.clean()
        self.assertEqual(code, 0, output)
        self.assertIn("only in", output)
        self.assertIn("nothing was pushed", output)
        self.assertIn("refs/notes/commits", output)
        self.assertIn("refs/pull/7/head", output)
        self.assertNotIn("not in this repository", output)
        self.assertNotIn(OLD, output)
        self.assertEqual(git(self.remote, "notes", "show", "main"), OLD)

    def test_clean_verifies_rewritten_objects_before_confirmation(self):
        commit(self.local, NEW, "base")
        git(self.local, "-c", "user.name=Fixture", "-c", f"user.email={OLD}",
            "tag", "-a", "check", "-m", "annotation")
        self.push()
        for target in ("tag", "commit"):
            if target == "commit":
                git(self.local, "push", "origin", ":refs/tags/check")
                git(self.local, "tag", "-d", "check")
                commit(self.local, OLD, "private")
                commit(self.local, NEW, "tip")
                self.push()
            before = git(self.remote, "show-ref")
            with mock.patch("builtins.input", return_value="demo") as prompt, \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
                code = commitcloak.main(["clean", str(self.remote), "--email", OLD, "--to", "x" + OLD,
                                         "--backup", str(self.root / "backup")])
            self.assertEqual(code, 2, target)
            self.assertIn("verification", err.getvalue())
            prompt.assert_not_called()
            self.assertEqual(git(self.remote, "show-ref"), before)

    def test_scan_extra_identities(self):
        self.merge_with_annotation(OLD, NEW)
        git(self.local, "-c", "user.name=Fixture", "-c", f"user.email={OTHER}",
            "tag", "-a", "check", "-m", "annotation")
        commit(self.local, NEW, f"change\n\nCo-Authored-By: Fixture <{OLD}>\nCo-authored-by: Fixture <{OLD}>")
        code, output = self.run_tool("scan", str(self.local))
        self.assertEqual(code, 1)
        self.assertNotIn(OTHER, output)
        self.assertIn("in 1 tag", output)
        self.assertIn("in 2 commits", output)
        _, data = self.run_tool("scan", str(self.local), "--json", "--show")
        self.assertIn({"email": OTHER, "commits": 0, "tags": 1},
                      json.loads(data)["repositories"][0]["emails"])

    def test_find_history_opt_in(self):
        old = self.local / "old.txt"
        old.write_bytes(b"GRID-42\nGRID-42\n")
        (self.local / "raw.bin").write_bytes(b"\0GRID-42")
        commit(self.local, NEW, "base")
        oid = git(self.local, "rev-parse", "HEAD")
        old.unlink()
        commit(self.local, NEW, "remove")
        args = ("scan", str(self.local), "--find", "grid-42")
        self.assertEqual(self.run_tool(*args)[0], 0)
        code, output = self.run_tool(*args, "--history")
        self.assertEqual(code, 1)
        self.assertIn(oid[:10] + ":old.txt:1", output)
        self.assertNotIn("GRID-42", output)
        _, output = self.run_tool(*args, "--history", "--json")
        hit = json.loads(output)["repositories"][0]["matches"][0]
        self.assertEqual(hit["history_lines"], 2)
        self.assertEqual(self.run_tool("scan", str(self.local), "--history")[0], 2)

    def test_guard_extra_domains(self):
        args = ("guard", str(self.local))
        code, output = self.run_tool(*args, "--allow", "users.noreply.gitlab.com",
                                     "--allow", "PRIVATE.INVALID")
        self.assertEqual(code, 0, output)
        for address in (NEW, "test@users.noreply.gitlab.com", "test@private.invalid"):
            commit(self.local, address, "ok")
        for address in ("test@privateXinvalid", "test@sub.private.invalid", OLD):
            with self.assertRaises(subprocess.CalledProcessError):
                commit(self.local, address, "blocked")
        hook = self.local / ".git" / "hooks" / "pre-commit"
        original = hook.read_bytes()
        hook.write_bytes(original + b"# changed")
        self.assertEqual(self.run_tool(*args, "--remove")[0], 2)
        hook.write_bytes(original)
        self.assertEqual(self.run_tool(*args, "--remove")[0], 0)

    def test_guard_rejects_bad_domains(self):
        for domain in ("*.invalid", "a.invalid|.*", "bad'quote.invalid", "a..invalid", "-a.invalid"):
            self.assertEqual(self.run_tool("guard", str(self.local), "--allow=" + domain)[0], 2)
        self.assertFalse((self.local / ".git" / "hooks" / "pre-commit").exists())

    @unittest.skipUnless(shutil.which("ssh-keygen"), "ssh-keygen unavailable")
    def test_clean_real_ssh_signatures(self):
        key = self.root / "ephemeral"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "fixture",
                        "-f", str(key)], check=True)
        allowed = self.root / "allowed"
        allowed.write_bytes(b"fixture " + key.with_suffix(".pub").read_bytes())
        for field, value in [("user.name", "Fixture"), ("user.email", NEW), ("gpg.format", "ssh"),
                             ("gpg.ssh.program", "ssh-keygen"),
                             ("user.signingkey", key.as_posix()),
                             ("gpg.ssh.allowedSignersFile", allowed.as_posix())]:
            git(self.local, "config", field, value)
        commit(self.local, NEW, "base")
        git(self.local, "checkout", "-qb", "side")
        git(self.local, "-c", f"user.email={OLD}", "commit", "-S", "--allow-empty", "-m", "signed")
        git(self.local, "verify-commit", "HEAD")
        git(self.local, "-c", f"user.email={OLD}", "tag", "-s", "signed", "-m", "annotation")
        git(self.local, "verify-tag", "signed")
        git(self.local, "checkout", "-q", "main")
        git(self.local, "merge", "--no-ff", "-m", "merge", "signed")
        self.assertIn("mergetag ", git(self.local, "cat-file", "commit", "main"))
        self.push()
        code, output = self.clean()
        self.assertEqual(code, 0, output)
        for kind, ref in [("commit", "main"), ("commit", "side"), ("tag", "signed")]:
            raw = git(self.remote, "cat-file", kind, ref)
            self.assertNotIn("SSH SIGNATURE", raw)
            self.assertNotIn("mergetag ", raw)
            self.assertNotIn(OLD, raw)
        self.assertEqual(git(self.remote, "rev-parse", "main^2"),
                         git(self.remote, "rev-parse", "signed^{commit}"))
        self.assertEqual(git(self.remote, "fsck", "--strict", "--no-dangling"), "")

    def test_clean_rejects_intervening_push_atomically(self):
        commit(self.local, OLD, "base")
        git(self.local, "tag", "keep")
        self.push()
        original = git(self.remote, "rev-parse", "keep")

        def advance_remote(prompt):
            commit(self.local, NEW, "other push")
            git(self.local, "push", "origin", "main")
            return "demo"

        with mock.patch("builtins.input", side_effect=advance_remote) as prompt, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            code = commitcloak.main(["clean", str(self.remote), "--email", OLD, "--to", NEW,
                                     "--backup", str(self.root / "backup")])
        prompt.assert_called_once()
        self.assertEqual(code, 2, err.getvalue())
        self.assertIn("rejected", err.getvalue())
        self.assertEqual(git(self.remote, "rev-parse", "main"), git(self.local, "rev-parse", "main"))
        self.assertNotEqual(original, git(self.remote, "rev-parse", "main"))
        self.assertEqual(git(self.remote, "rev-parse", "keep"), original)

    def test_write_commits_checks_git_ids(self):
        commit(self.local, NEW, "base")
        oid = git(self.local, "rev-parse", "HEAD")
        raw = commitcloak.git(self.local, "cat-file", "commit", oid)
        with self.assertRaisesRegex(commitcloak.CloakError, "unexpected commit IDs"):
            commitcloak.write_commits(self.remote, [("0" * len(oid), raw)])
        pending = [(oid, raw)]
        commitcloak.write_commits(self.remote, pending)
        self.assertEqual(pending, [])
        self.assertEqual(commitcloak.git(self.remote, "cat-file", "commit", oid), raw)

    def test_clean_continues_despite_unmanaged_refs(self):
        commit(self.local, OLD, "shared")
        git(self.local, "tag", "release")
        self.push()
        refs = ["refs/pull/7/head", "refs/notes/review", "refs/archive/example"]
        for ref in refs:
            git(self.local, "push", "origin", "HEAD:" + ref)
        original = git(self.remote, "rev-parse", "main")
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output), \
                mock.patch("builtins.input", side_effect=lambda _: print("CONFIRMED") or "demo"):
            code = commitcloak.main(["clean", str(self.remote), "--email", OLD, "--to", NEW,
                                     "--backup", str(self.root / "backup")])
        self.assertEqual(code, 0, output.getvalue())
        before, after = output.getvalue().split("CONFIRMED")
        for part in (before, after):
            self.assertIn("https://support.github.com/contact", part)
            for ref in refs:
                self.assertIn(ref, part)
        self.assertNotIn("Done.", after)
        for ref in refs:
            self.assertEqual(git(self.remote, "rev-parse", ref), original)
        for ref in ("main", "release"):
            self.assertEqual(git(self.remote, "log", "-1", "--format=%ae", ref), NEW)

    def test_pull_ignores_file_contents_but_notes_cross_chunk_boundary(self):
        (self.local / "sample").write_bytes(b"x" * 65532 + OLD.upper().encode())
        commit(self.local, NEW, "base")
        git(self.local, "push", "origin", "HEAD:refs/pull/1/head")
        git(self.local, "push", "origin", "HEAD:refs/notes/demo")
        git(self.local, "-c", "user.name=Fixture", "-c", f"user.email={OLD}",
            "tag", "-a", "annotation", "-m", "note")
        git(self.local, "push", "origin", "refs/tags/annotation:refs/pull/2/head")
        code, output = self.clean()
        self.assertEqual(code, 0, output)
        self.assertNotIn("refs/pull/1/head", output)
        self.assertIn("refs/pull/2/head", output)
        self.assertIn("refs/notes/demo", output)

    def test_backup_reported_on_rewrite_failure_and_cancellation(self):
        commit(self.local, OLD, "base")
        self.push()
        with mock.patch.object(commitcloak, "rewrite", side_effect=commitcloak.CloakError("failed")):
            code, output = self.clean()
        self.assertEqual(code, 2)
        backup = next((self.root / "backup").glob("*/demo.git"))
        self.assertIn(str(backup.resolve()), output)
        code, output = self.clean(answer="")
        self.assertEqual(code, 1)
        second, = set((self.root / "backup").glob("*/demo.git")) - {backup}
        self.assertIn(str(second.resolve()), output)
        for path in (backup, second):
            self.assertEqual(git(path, "log", "-1", "--format=%ae"), OLD)

    def test_failed_clone_removes_partial_backup(self):
        with mock.patch.object(commitcloak, "git", side_effect=commitcloak.CloakError("clone failed")):
            code, _ = self.clean()
        self.assertEqual(code, 2)
        self.assertEqual(list((self.root / "backup").iterdir()), [])

    def test_clean_empty_remote(self):
        code, output = self.clean()
        self.assertEqual(code, 0, output)
        self.assertEqual(git(self.remote, "for-each-ref"), "")

    def test_clean_nested_annotations(self):
        commit(self.local, OLD, "base")
        for name, target in [("inner", "HEAD"), ("outer", "inner")]:
            git(self.local, "-c", "user.name=Fixture", "-c", f"user.email={OTHER}",
                "tag", "-a", name, target, "-m", name)
        self.push()
        code, output = self.clean()
        self.assertEqual(code, 0, output)
        self.assertEqual(git(self.remote, "rev-parse", "outer^{commit}"),
                         git(self.remote, "rev-parse", "main"))
        self.assertIn(git(self.remote, "rev-parse", "inner"),
                      git(self.remote, "cat-file", "tag", "outer"))

    def test_clean_signed_merge_and_legacy_message(self):
        commit(self.local, NEW, "base")
        git(self.local, "checkout", "-qb", "side")
        commit(self.local, OLD, "side")
        git(self.local, "checkout", "-q", "main")
        git(self.local, "-c", "user.name=Fixture", "-c", f"user.email={NEW}",
            "merge", "--no-ff", "-m", "merge", "side")
        head = git(self.local, "cat-file", "commit", "HEAD").split("\n\n")[0]
        raw = (head.encode() + b"\nencoding ISO-8859-1\ngpgsig -----BEGIN SSH SIGNATURE-----\n"
               b" fixture\n -----END SSH SIGNATURE-----\n\ncaf\xe9 " + OLD.encode() + b"\n")
        oid = commitcloak.git(self.local, "hash-object", "-t", "commit", "-w", "--stdin", data=raw)
        git(self.local, "update-ref", "refs/heads/main", oid.decode().strip())
        self.push()
        code, output = self.clean()
        self.assertEqual(code, 0, output)
        result = commitcloak.git(self.remote, "cat-file", "commit", "main")
        self.assertNotIn(b"gpgsig", result)
        self.assertNotIn(b"fixture\n ", result)
        self.assertTrue(result.endswith(b"caf\xe9 " + NEW.encode() + b"\n"))
        self.assertEqual(git(self.remote, "rev-parse", "main^2"), git(self.remote, "rev-parse", "side"))
        self.assertEqual(git(self.remote, "rev-parse", "main^1"), git(self.local, "rev-parse", "main^1"))

    def test_clean_replaces_the_email_everywhere(self):
        commit(self.local, OTHER, "base")
        base = git(self.local, "rev-parse", "HEAD")
        commit(self.local, OLD, "mine")
        git(self.local, "tag", "light")
        git(self.local, "-c", f"user.email={OLD}", "-c", "user.name=Someone", "tag", "-a", "v1", "-m", "first")
        commit(self.local, OTHER, f"theirs\n\nCo-authored-by: Someone <{OLD}>")
        git(self.local, "branch", "extra")
        tree = git(self.local, "rev-parse", "HEAD^{tree}")
        self.push()

        code, output = self.clean()
        self.assertEqual(code, 0, output)
        self.assertNotIn(OLD, git(self.remote, "log", "--branches", "--tags", "--format=%ae %ce %B"))
        self.assertNotIn(OLD, git(self.remote, "for-each-ref", "--format=%(taggeremail)"))
        self.assertEqual(git(self.remote, "rev-parse", "main^{tree}"), tree)
        self.assertEqual(git(self.remote, "rev-parse", "main~2"), base)
        self.assertEqual(git(self.remote, "rev-parse", "v1^{commit}"), git(self.remote, "rev-parse", "light"))
        self.assertEqual(git(self.remote, "rev-parse", "extra"), git(self.remote, "rev-parse", "main"))
        self.assertEqual(git(self.remote, "fsck", "--strict", "--no-dangling"), "")
        backup = next((self.root / "backup").glob("*/demo.git"))
        self.assertIn(OLD, git(backup, "log", "--all", "--format=%ae"))

    def test_nothing_is_pushed_without_confirmation(self):
        commit(self.local, OLD, "mine")
        self.push()
        before = git(self.remote, "rev-parse", "main")
        self.assertEqual(self.clean(answer="yes")[0], 1)
        self.assertEqual(self.clean("--dry-run")[0], 0)
        self.assertEqual(git(self.remote, "rev-parse", "main"), before)

    def test_clean_with_an_unknown_email_changes_nothing(self):
        commit(self.local, OTHER, "theirs")
        self.push()
        code, output = self.clean()
        self.assertEqual(code, 0)
        self.assertIn("No matching email", output)


if __name__ == "__main__":
    unittest.main()
