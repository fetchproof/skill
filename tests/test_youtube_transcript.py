import contextlib
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("youtube_transcript", ROOT / "skills/youtube-transcript/scripts/youtube_transcript.py")
yt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(yt)
FIXTURE = ROOT / "tests/fixtures/youtube_transcript.json"
RICK = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = yt.main(list(args))
    return code, out.getvalue(), err.getvalue()


def fixture_with(**overrides):
    data = json.loads(FIXTURE.read_text())
    data.update(overrides)
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(data, f)
    f.close()
    return f.name


class ParseTargetTest(unittest.TestCase):
    def test_video_forms(self):
        for raw in [RICK, "https://youtu.be/dQw4w9WgXcQ", "dQw4w9WgXcQ", "youtube.com/watch?v=dQw4w9WgXcQ&t=42",
                    "https://www.youtube.com/shorts/dQw4w9WgXcQ", "https://m.youtube.com/watch?v=dQw4w9WgXcQ"]:
            self.assertEqual(yt.parse_target(raw), ("video", RICK), raw)

    def test_channel_forms(self):
        self.assertEqual(yt.parse_target("@mkbhd"), ("channel", {"handle": "mkbhd"}))
        self.assertEqual(yt.parse_target("https://www.youtube.com/@mkbhd/videos"), ("channel", {"handle": "mkbhd"}))
        self.assertEqual(yt.parse_target("https://www.youtube.com/channel/UCBJycsmduvYEL83R_U4JriQ"),
                         ("channel", {"channelId": "UCBJycsmduvYEL83R_U4JriQ"}))

    def test_rejects_other_sites(self):
        with self.assertRaises(ValueError):
            yt.parse_target("https://vimeo.com/123")


class OutputTest(unittest.TestCase):
    def test_plain_text(self):
        code, out, err = run(RICK, "--replay", str(FIXTURE))
        self.assertEqual(code, 0)
        self.assertIn("We're no strangers to love", out)
        self.assertIn("1 credit(s) used", err)

    def test_timestamped_with_meta(self):
        code, out, err = run(RICK, "--meta", "--format", "timestamped", "--replay", str(FIXTURE))
        self.assertEqual(code, 0)
        self.assertIn("# Rick Astley - Never Gonna Give You Up", out)
        self.assertIn("[0:18] ♪ We're no strangers to love ♪", out)
        self.assertIn("2 credit(s) used", err)

    def test_chunks_are_json_lines(self):
        code, out, _ = run(RICK, "--format", "chunks", "--chunk-words", "5", "--replay", str(FIXTURE))
        lines = [json.loads(l) for l in out.strip().splitlines()]
        self.assertGreaterEqual(len(lines), 2)
        self.assertEqual(lines[0]["chunk"], 0)
        self.assertEqual(lines[0]["start"], "0:01")
        self.assertTrue(all(l["video_id"] == "dQw4w9WgXcQ" for l in lines))

    def test_channel_latest_skips_missing_captions(self):
        code, out, err = run("@NASA", "--latest", "3", "--replay", str(FIXTURE))
        self.assertEqual(code, 0)
        self.assertEqual(out.count("---"), 1)
        self.assertIn("no_transcript", err)
        self.assertIn("2 transcript(s), 1 failed, 3 credit(s) used", err)

    def test_out_of_credits_stops(self):
        path = fixture_with(**{f"/v1/youtube/video/transcript?url={RICK}": [402, {"success": False, "error": "insufficient_credits"}]})
        code, out, err = run(RICK, "--replay", path)
        self.assertEqual(code, 1)
        self.assertIn("Out of credits", err)

    def test_stamp(self):
        self.assertEqual(yt.stamp(61000), "1:01")
        self.assertEqual(yt.stamp(3723000), "1:02:03")


if __name__ == "__main__":
    unittest.main()
