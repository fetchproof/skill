import contextlib
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("meta_ad_spy", ROOT / "skills/meta-ad-spy/scripts/meta_ad_spy.py")
mas = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mas)
FIXTURE = ROOT / "tests/fixtures/meta_ad_spy_nike.json"


def run(*args):
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        code = mas.main(list(args))
    return code, buf.getvalue(), err.getvalue()


class MetaAdSpyTest(unittest.TestCase):
    def test_markdown_report(self):
        code, out, _ = run("Nike", "--replay", str(FIXTURE))
        self.assertEqual(code, 0)
        self.assertIn("# Meta ad teardown: Nike", out)
        self.assertIn("3 active ads", out)
        self.assertIn("Credits used: 2", out)
        self.assertIn("## Longest-running ads", out)
        self.assertNotIn("{{", out)

    def test_json_rows(self):
        code, out, _ = run("Nike", "--replay", str(FIXTURE), "--json")
        rows = json.loads(out)
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r["url"].startswith("https://") for r in rows))
        self.assertTrue(all(r["days"] is not None for r in rows))

    def test_page_id_skips_lookup(self):
        data = json.loads(FIXTURE.read_text())
        del data["/v1/facebook/adLibrary/search/companies"]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(data, f)
        code, out, _ = run("Nike", "--page-id", "15087023444", "--replay", f.name)
        self.assertEqual(code, 0)
        self.assertIn("Credits used: 1", out)

    def test_unknown_brand(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"/v1/facebook/adLibrary/search/companies": [200, {"success": True, "credits_charged": 0, "searchResults": []}]}, f)
        code, _, err = run("NoSuchBrandXyz", "--replay", f.name)
        self.assertEqual(code, 1)
        self.assertIn("No Facebook page found", err)

    def test_out_of_credits(self):
        data = json.loads(FIXTURE.read_text())
        data["/v1/facebook/adLibrary/company/ads"] = [402, {"success": False, "error": "insufficient_credits"}]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(data, f)
        code, out, err = run("Nike", "--replay", f.name)
        self.assertEqual(code, 0)
        self.assertIn("Out of credits", err)
        self.assertIn("No active ads found", out)

    def test_run_buckets(self):
        self.assertEqual(mas.bucket(3), "under 1 week")
        self.assertEqual(mas.bucket(45), "1-3 months")
        self.assertEqual(mas.bucket(200), "3+ months")


if __name__ == "__main__":
    unittest.main()
