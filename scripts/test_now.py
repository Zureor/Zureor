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

    def test_bad_push_event_is_skipped(self):
        events = [
            {"type": "PushEvent", "created_at": "2026-12-04T00:00:00Z", "repo": {"name": "Zureor/gone"}, "payload": {"head": "dead"}},
            {"type": "PushEvent", "created_at": "2026-12-04T00:00:00Z", "repo": {"name": "Zureor/nohead"}, "payload": {}},
            {"type": "PushEvent", "created_at": "2026-12-04T00:00:00Z", "repo": {"name": "Zureor/Zureor"}, "payload": {"commits": [{"message": "readme tweak"}]}},
            {"type": "PushEvent", "created_at": "2026-12-02T00:00:00Z", "repo": {"name": "Zureor/ok"}, "payload": {"head": "abc"}},
        ]

        def fake_get(path, token):
            if "/repos?" in path:
                return []
            if path.endswith("/events/public?per_page=50"):
                return events
            if "/gone/" in path:
                raise OSError("404")
            return {"commit": {"message": "feat: works"}}
        with mock.patch.object(now, "get", fake_get):
            data = now.fetch("Zureor", None)
        self.assertEqual(data["last_commit"], {"repo": "ok", "message": "feat: works"})

    def test_strips_control_chars(self):
        svg = now.render(dict(DATA, last_commit={"repo": "x", "message": "a\x1bb\x0bc"}))
        xml.dom.minidom.parseString(svg)
        self.assertIn("abc", svg)

    def test_column_widths(self):
        svg = now.render(dict(DATA, repos=[{"name": "R" * 40, "pushed_at": "2026-12-01T00:00:00Z"}],
                              last_commit={"repo": "x", "message": "M" * 60}))
        self.assertIn("R" * 26 + "…", svg)
        self.assertNotIn("R" * 27, svg)
        self.assertIn("M" * 40 + "…", svg)
        self.assertNotIn("M" * 41, svg)

    def test_api_failure_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "now.svg")
            with open(out, "w") as f:
                f.write("OLD")
            with mock.patch("urllib.request.urlopen", side_effect=OSError("down")),                     mock.patch.object(now, "ASSETS", d),                     mock.patch.dict(os.environ, {"LIGHTHOUSE_JSON": os.path.join(d, "missing.json")}):
                with self.assertRaises(SystemExit) as cm:
                    now.main()
            self.assertNotEqual(cm.exception.code, 0)
            with open(out) as f:
                self.assertEqual(f.read(), "OLD")
            self.assertEqual(sorted(os.listdir(d)), ["now.svg"])

    def test_one_failing_panel_keeps_others(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(now, "PANELS", {
                "a.svg": lambda u, t: "<svg/>",
                "b.svg": lambda u, t: (_ for _ in ()).throw(OSError("down")),
            }), mock.patch.object(now, "ASSETS", d):
                now.main()  # no SystemExit: at least one panel worked
            self.assertEqual(sorted(os.listdir(d)), ["a.svg"])


def days(counts, start="2026-01-01"):
    import datetime
    d0 = datetime.date.fromisoformat(start)
    return [{"date": (d0 + datetime.timedelta(i)).isoformat(), "count": c} for i, c in enumerate(counts)]


class TestCalendar(unittest.TestCase):
    def test_stats(self):
        s = now.calendar_stats(days([1, 2, 0, 3, 4, 5, 0, 7, 1]))
        self.assertEqual(s, {"total": 23, "longest": 3, "current": 2, "best": 7, "best_date": "2026-01-08"})

    def test_current_streak_ignores_empty_today(self):
        self.assertEqual(now.calendar_stats(days([1, 1, 0]))["current"], 2)

    def test_render_calendar(self):
        svg = now.render_calendar(days([i % 5 for i in range(364)]))
        xml.dom.minidom.parseString(svg)
        self.assertIn(">726<", svg)  # total contributions shown

    def test_render_calendar_all_zero(self):
        xml.dom.minidom.parseString(now.render_calendar(days([0] * 364)))


class TestLanguages(unittest.TestCase):
    def test_share(self):
        totals = {"TypeScript": 600, "Python": 200, "Java": 100, "C#": 40, "PHP": 30, "HTML": 20, "CSS": 6, "Shell": 4}
        share = now.language_share(totals)
        self.assertEqual([n for n, _ in share], ["TypeScript", "Python", "Java", "C#", "PHP", "HTML", "Other"])
        self.assertAlmostEqual(sum(p for _, p in share), 100.0)
        self.assertAlmostEqual(dict(share)["Other"], 1.0)

    def test_unreadable_repo_is_skipped(self):
        def fake_get(path, token):
            if "/repos?" in path:
                return [{"name": "ok", "full_name": "Zureor/ok", "fork": False},
                        {"name": "blocked", "full_name": "Zureor/blocked", "fork": False},
                        {"name": "forked", "full_name": "Zureor/forked", "fork": True}]
            if "blocked" in path:
                raise OSError("HTTP Error 403")
            if "forked" in path:
                return {"Go": 999}
            return {"Python": 10}
        with mock.patch.object(now, "get", fake_get):
            svg = now.languages_panel("Zureor", None)
        self.assertIn("Python", svg)
        self.assertNotIn("Go", svg)

    def test_render_languages(self):
        svg = now.render_languages([("TypeScript", 60.0), ("C#", 25.0), ("Other", 15.0)])
        xml.dom.minidom.parseString(svg)
        self.assertIn("TypeScript", svg)
        self.assertIn("C#", svg)
        self.assertIn("60.0%", svg)


class TestPagespeed(unittest.TestCase):
    REPORT = {"categories": {
        "performance": {"score": 0.91}, "accessibility": {"score": 1},
        "best-practices": {"score": 0.96}, "seo": {"score": 0.92}}}

    def test_scores(self):
        self.assertEqual(now.lighthouse_scores(self.REPORT),
                         [("Accessibility", 100), ("Best Practices", 96), ("SEO", 92)])

    def test_performance_not_required(self):
        report = {"categories": {"accessibility": {"score": 1}, "best-practices": {"score": 1}, "seo": {"score": 1}}}
        self.assertEqual(len(now.lighthouse_scores(report)), 3)

    def test_missing_score_fails(self):
        bad = {"categories": {"accessibility": {"score": None}}}
        with self.assertRaises(ValueError):
            now.lighthouse_scores(bad)

    def test_render_pagespeed(self):
        svg = now.render_pagespeed(now.lighthouse_scores(self.REPORT))
        xml.dom.minidom.parseString(svg)
        for v in ("100", "96", "92"):
            self.assertIn(f">{v}<", svg)
        self.assertNotIn("Performance", svg)
        self.assertNotIn(">91<", svg)

if __name__ == "__main__":
    unittest.main()
