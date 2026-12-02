import contextlib
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("viral_hooks", ROOT / "skills/viral-hooks/scripts/viral_hooks.py")
vh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vh)
FIXTURE = ROOT / "tests/fixtures/viral_hooks.json"


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = vh.main(list(args))
    return code, out.getvalue(), err.getvalue()


def fixture_with(**overrides):
    data = json.loads(FIXTURE.read_text())
    data.update(overrides)
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(data, f)
    f.close()
    return f.name


class HookTest(unittest.TestCase):
    def test_cutoff_and_music_tags(self):
        segs = [(0.5, "[Music]"), (1.0, "Stop buying"), (4.0, "cheap grinders."), (16.0, "Here's why.")]
        self.assertEqual(vh.hook_from_segments(segs, 15), "Stop buying cheap grinders.")

    def test_ratio_format(self):
        self.assertEqual(vh.fmt_ratio(205.63), "205.6×")
        self.assertEqual(vh.fmt_ratio(0.011), "0.01×")
        self.assertEqual(vh.fmt_ratio(None), "?")
        self.assertIsNone(vh.ratio(100, 0))


class TikTokTest(unittest.TestCase):
    def test_ranked_by_ratio_with_hooks(self):
        code, out, _ = run("tie a tie", "--platform", "tiktok", "--replay", str(FIXTURE))
        self.assertEqual(code, 0)
        table = [l for l in out.splitlines() if l.startswith("| 1 ")]
        self.assertIn("@jmossis", table[0])
        self.assertIn("205.6×", table[0])
        self.assertIn("## Opening hooks", out)
        self.assertIn("Credits used: 4", out)

    def test_json_rows_sorted(self):
        code, out, _ = run("tie a tie", "--platform", "tiktok", "--json", "--replay", str(FIXTURE))
        data = json.loads(out)
        ratios = [r["ratio"] for r in data["rows"]]
        self.assertEqual(ratios, sorted(ratios, reverse=True))
        self.assertEqual(data["credits_used"], 4)


class YouTubeTest(unittest.TestCase):
    def test_one_channel_lookup_per_channel(self):
        code, out, err = run("nasa", "--replay", str(FIXTURE))
        self.assertEqual(code, 0)
        # 1 search + 1 channel (all three videos share it) + 3 transcripts
        self.assertIn("Credits used: 5", out)
        self.assertIn("15.1M", out)
        self.assertIn("0.01×", out)

    def test_music_only_openings_reported(self):
        code, out, _ = run("nasa", "--replay", str(FIXTURE))
        self.assertIn("no spoken opening", out)
        self.assertNotIn("> [♪♪♪]", out)

    def test_credit_cap(self):
        code, out, _ = run("nasa", "--max-credits", "2", "--replay", str(FIXTURE))
        self.assertIn("credit cap reached", out)
        self.assertIn("Credits used: 2", out)

    def test_out_of_credits(self):
        path = fixture_with(**{"/v1/youtube/video/transcript": [402, {"success": False, "error": "insufficient_credits"}]})
        code, out, _ = run("nasa", "--replay", path)
        self.assertEqual(code, 0)
        self.assertIn("out of credits", out)

    def test_search_failure(self):
        path = fixture_with(**{"/v1/youtube/search": [502, {"success": False, "error": "upstream_error"}]})
        code, _, err = run("nasa", "--replay", path)
        self.assertEqual(code, 1)
        self.assertIn("upstream_error", err)


if __name__ == "__main__":
    unittest.main()
