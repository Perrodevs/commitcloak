"""Regenerate the README terminal capture with python3 tests/test_demo.py."""
import os
import subprocess
import unittest
from html import escape
from pathlib import Path
from xml.etree import ElementTree

import test_commitcloak as fixtures

DEMO = Path(__file__).resolve().parents[1] / "docs" / "demo.svg"


class Demo(unittest.TestCase):
    def test_demo(self):
        case = fixtures.CommitCloakTest()
        self.addCleanup(case.doCleanups)
        case.setUp()
        (case.local / "notes.md").write_text("/home/fixture42/app\nzone-42\n")
        (case.local / "sample.jpg").write_bytes(fixtures.jpeg(True))
        fixtures.commit(case.local, fixtures.OLD, "base")
        fixtures.commit(case.local, fixtures.OLD, "update")
        other = case.local.parent / "other"
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        fixtures.commit(other, fixtures.NEW, "base")
        args = ["scan", "work", "--find", "zone-42"]
        previous = Path.cwd()
        try:
            os.chdir(case.root)
            code, report = case.run_tool(*args)
        finally:
            os.chdir(previous)
        self.assertEqual(code, 1)
        self.assertNotIn(fixtures.OLD, report)
        self.assertIn("2 repositories checked", report)
        lines = ["$ python3 commitcloak.py " + " ".join(args)] + report.splitlines()
        height = 90 + 29 * len(lines)
        svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 {height}" '
               f'width="800" height="{height}" role="img" aria-labelledby="title desc">',
               '<title id="title">CommitCloak scan</title>',
               f'<desc id="desc">{escape(report.strip())}</desc>',
               f'<rect x="1" y="1" width="798" height="{height - 2}" rx="16" '
               'fill="#101722" stroke="#536578" stroke-width="2"/>',
               '<path stroke="#354457" d="M2 46H798"/>',
               '<circle cx="29" cy="24" r="6" fill="#fa8985"/>',
               '<circle cx="50" cy="24" r="6" fill="#f8ca72"/>',
               '<circle cx="71" cy="24" r="6" fill="#6adbb4"/>',
               '<g font-family="monospace" font-size="19" xml:space="preserve">',
               '<text x="400" y="30" text-anchor="middle" font-size="16" fill="#bccadc">CommitCloak</text>']
        for n, line in enumerate(lines):
            self.assertLessEqual(len(line), 62)
            color = "#70efc6" if n == 0 else "#a7cdff" if not line.startswith(" ") else "#edf3fb"
            svg.append(f'<text x="26" y="{83 + n * 29}" fill="{color}">{escape(line)}</text>')
        image = "\n".join(svg + ["</g>", "</svg>", ""])
        ElementTree.fromstring(image)
        if __name__ == "__main__":
            DEMO.write_bytes(image.encode())
        self.assertEqual(DEMO.read_text(encoding="utf-8"), image)


if __name__ == "__main__":
    unittest.main()
