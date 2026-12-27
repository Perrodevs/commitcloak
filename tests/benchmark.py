"""Run explicitly with python3 tests/benchmark.py, outside normal discovery."""
import time
import unittest

import test_commitcloak as fixtures


class Benchmark(fixtures.CommitCloakTest):
    def test_5000_commits(self):
        # Run automatic maintenance synchronously so that fsck cannot race
        # a detached repack removing the pack it just opened.
        for key, value in (("gc.auto", "6700"), ("maintenance.auto", "true"),
                           ("gc.autoDetach", "false"), ("maintenance.autoDetach", "false")):
            fixtures.git(self.remote, "config", key, value)
        stream = bytearray()
        for n in range(5000):
            stream.extend((
                f"commit refs/heads/main\ncommitter Fixture <{fixtures.OLD}> {1000000000+n} +0000\n"
                f"data 5\n{n:04d}\nM 100644 inline sample.txt\ndata 5\n{n:04d}\n\n"
            ).encode())
        fixtures.commitcloak.git(self.local, "fast-import", "--quiet", data=bytes(stream))
        fixtures.git(self.local, "reset", "--hard", "main")
        self.push()
        self.assertEqual(fixtures.git(self.remote, "rev-list", "--count", "main"), "5000")
        tree = fixtures.git(self.remote, "rev-parse", "main^{tree}")
        start = time.perf_counter()
        code, report = self.run_tool("scan", str(self.local))
        print(f"scan: {time.perf_counter() - start:.3f}s")
        self.assertEqual(code, 1, report)
        self.assertIn("5000 commits", report)
        start = time.perf_counter()
        code, report = self.clean()
        print(f"clean: {time.perf_counter() - start:.3f}s")
        self.assertEqual(code, 0, report)
        self.assertIn("5000 with your email", report)
        self.assertEqual(fixtures.git(self.remote, "rev-parse", "main^{tree}"), tree)
        self.assertEqual(fixtures.git(self.remote, "rev-list", "--count", "main"), "5000")
        self.assertNotIn(fixtures.OLD, fixtures.git(self.remote, "log", "--format=%ae %ce"))
        for index in (self.remote / "objects" / "pack").glob("*.idx"):
            fixtures.git(self.remote, "verify-pack", str(index))
        self.assertEqual(fixtures.commitcloak.git(self.remote, "fsck", "--strict", "--no-dangling"), b"")


if __name__ == "__main__":
    unittest.main(defaultTest="Benchmark.test_5000_commits")
