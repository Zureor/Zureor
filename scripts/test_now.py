import os
import sys
import tempfile
import unittest
import xml.dom.minidom
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import now  # noqa: E402

DATA = {
    "repos": [
        {"name": "portfolio.v2", "pushed_at": "2026-12-04T10:00:00Z"},
        {"name": "liminal", "pushed_at": "2026-12-01T10:00:00Z"},
        {"name": "Nibona-Note", "pushed_at": "2026-11-20T10:00:00Z"},
    ],
    "last_commit": {"repo": "portfolio.v2", "message": "tune hero sphere"},
    "active": "2026-12-04",
}


class TestNow(unittest.TestCase):
    def test_render_contains_repos(self):
        svg = now.render(DATA)
        for name in ("portfolio.v2", "liminal", "Nibona-Note", "tune hero sphere", "2026-12-04"):
            self.assertIn(name, svg)
        xml.dom.minidom.parseString(svg)

    def test_escapes_xml(self):
        data = dict(DATA, last_commit={"repo": "x", "message": 'a<b&"c"'})
        svg = now.render(data)
        self.assertIn("a&lt;b&amp;&quot;c&quot;", svg)
        xml.dom.minidom.parseString(svg)

    def test_truncates_long_text(self):
        self.assertEqual(now.clip("x" * 60), "x" * 48 + "…")
        self.assertEqual(now.clip("short"), "short")

    def test_render_without_commit(self):
        svg = now.render(dict(DATA, last_commit=None))
        xml.dom.minidom.parseString(svg)

    def test_active_uses_newest_push_event(self):
        def fake_get(path, token):
            if "/repos?" in path:
                return [{"name": "liminal", "pushed_at": "2026-11-14T00:00:00Z"}]
            return [{"type": "PushEvent", "created_at": "2026-12-03T09:00:00Z",
                     "repo": {"name": "PAC-D/tool"}, "payload": {"commits": [{"message": "fix: x\n\nbody"}]}}]
        with mock.patch.object(now, "get", fake_get):
            data = now.fetch("Zureor", None)
        self.assertEqual(data["active"], "2026-12-03")
        self.assertEqual(data["last_commit"], {"repo": "tool", "message": "fix: x"})

    def test_api_failure_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "now.svg")
            with open(out, "w") as f:
                f.write("OLD")
            with mock.patch("urllib.request.urlopen", side_effect=OSError("down")), \
                    mock.patch.object(now, "OUT", out):
                with self.assertRaises(SystemExit) as cm:
                    now.main()
            self.assertNotEqual(cm.exception.code, 0)
            with open(out) as f:
                self.assertEqual(f.read(), "OLD")


if __name__ == "__main__":
    unittest.main()
