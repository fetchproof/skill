import contextlib
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("reddit_pain_points", ROOT / "skills/reddit-pain-points/scripts/reddit_pain_points.py")
rpp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rpp)
FIXTURE = ROOT / "tests/fixtures/reddit_pain_points_invoicing.json"
ARGS = ["invoicing", "--sub", "freelance", "--sub", "smallbusiness", "--replay", str(FIXTURE)]


def run(*args):
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        code = rpp.main(list(args))
    return code, buf.getvalue(), err.getvalue()


def fixture_with(changes):
    data = json.loads(FIXTURE.read_text())
    data.update(changes)
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(data, f)
    f.close()
    return f.name


class RedditPainPointsTest(unittest.TestCase):
    def test_markdown_report(self):
        code, out, _ = run(*ARGS)
        self.assertEqual(code, 0)
        self.assertIn("# Reddit pain points: invoicing", out)
        self.assertIn("Credits used: 4", out)
        self.assertIn("## Signal mix", out)
        self.assertIn("## What people complain about", out)
        self.assertIn("reddit.com/r/", out)
        self.assertNotIn("Gaps:", out)

    def test_json_items_are_tagged(self):
        code, out, _ = run(*ARGS, "--json")
        items = json.loads(out)
        self.assertTrue(items)
        self.assertTrue(all({"tags", "quotes", "tools", "promo", "url"} <= set(i) for i in items))
        self.assertTrue(any(i["tags"] for i in items))

    def test_needs_a_subreddit(self):
        code, _, err = run("invoicing", "--replay", str(FIXTURE))
        self.assertEqual(code, 2)
        self.assertIn("--sub", err)

    def test_strips_r_prefix(self):
        code, out, _ = run("invoicing", "--sub", "r/freelance", "--comments-only", "--replay", str(FIXTURE))
        self.assertEqual(code, 0)
        self.assertIn("r/freelance.", out)
        self.assertIn("Credits used: 1", out)

    def test_self_promo_is_dropped(self):
        promo = {"id": "x1", "subreddit": "freelance", "score": 99, "permalink": "https://www.reddit.com/r/freelance/x1/",
                 "selftext": "I built an invoicing app because I hate the ones out there. Free trial at my site."}
        path = fixture_with({"/v1/reddit/search?subreddit=freelance&filter=comments": [200, {"success": True, "credits_charged": 1, "posts": [promo]}]})
        code, out, _ = run("invoicing", "--sub", "freelance", "--comments-only", "--replay", path)
        self.assertIn("1 self-promo dropped", out)
        self.assertNotIn("I built an invoicing app", out)

    def test_errors_become_gaps(self):
        path = fixture_with({"/v1/reddit/search?subreddit=freelance&filter=posts": [502, {"success": False, "error": "internal_server_error", "message": "Reddit search is rate limited right now. Retry shortly."}]})
        code, out, _ = run(*ARGS[:-1], path)
        self.assertEqual(code, 0)
        self.assertIn("Gaps: r/freelance posts: HTTP 502 Reddit search is rate limited", out)

    def test_out_of_credits_stops(self):
        path = fixture_with({"/v1/reddit/search?subreddit=freelance&filter=comments": [402, {"success": False, "error": "insufficient_credits"}]})
        code, out, _ = run(*ARGS[:-1], path)
        self.assertEqual(code, 0)
        self.assertIn("out of credits", out)
        self.assertIn("Credits used: 0", out)

    def test_retry_on_rate_limit(self):
        calls = []
        def flaky(route, params):
            calls.append(1)
            return (502, {}) if len(calls) < 2 else (200, {"posts": [{"id": "a"}]})
        status, _ = rpp.with_retry(flaky, sleep=lambda s: None)("/v1/reddit/search", {})
        self.assertEqual(status, 200)
        self.assertEqual(len(calls), 2)

    def test_retry_on_empty_page(self):
        calls = []
        def flaky(route, params):
            calls.append(1)
            return (200, {"posts": []}) if len(calls) < 2 else (200, {"posts": [{"id": "a"}]})
        _, body = rpp.with_retry(flaky, sleep=lambda s: None)("/v1/reddit/search", {})
        self.assertEqual(len(body["posts"]), 1)

    def test_tool_mentions(self):
        item = rpp.tag({"text": "I switched from Harvest to Keito last month. Also tried Zoho Books.", "kind": "comment"}, rpp.stems("invoicing"))
        self.assertEqual(item["tools"], ["Harvest", "Keito", "Zoho Books"])
        self.assertIn("switch", item["tags"])


if __name__ == "__main__":
    unittest.main()
