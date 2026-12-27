"""Linux RSS probe. Run python3 tests/memory.py separately from discovery."""
import subprocess
import sys
import unittest

import test_commitcloak as fixtures


class MemoryProbe(fixtures.CommitCloakTest):
    def test_peak(self):
        for index in range(90):
            (self.local / str(index)).write_bytes(bytes([index]) * (4 * 1024 * 1024))
        fixtures.commit(self.local, fixtures.NEW, "base")
        for ref in ("refs/pull/1/head", "refs/notes/demo"):
            fixtures.git(self.local, "push", "origin", "HEAD:" + ref)
            subprocess.run([sys.executable, __file__, "probe", str(self.remote), ref], check=True)
            fixtures.git(self.remote, "update-ref", "-d", ref)


if __name__ == "__main__":
    if sys.argv[1:2] == ["probe"]:
        import re
        import resource

        assert not fixtures.commitcloak.check_other_refs(sys.argv[2], re.compile(fixtures.OLD.encode(), re.I))
        print(sys.argv[3], "peak KiB (Python, largest Git child)",
              resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
              resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    else:
        unittest.main(defaultTest="MemoryProbe.test_peak")
