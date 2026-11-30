import json
import os
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "skills", "creator-teardown", "scripts"))
import creator_teardown as ct  # noqa: E402

FIX = os.path.join(HERE, "fixtures")
NOW = 1796083200.0  # 2026-11-30 00:00 UTC, fixed so ages are stable


def fx(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        d = json.load(f)
    return d["status"], d["body"]


def paid(body, remaining=500, charged=1):
    """Re-stamp a fixture envelope as a paid (non-owner) key."""
    b = dict(body)
    b.update(credits_charged=charged, credits_remaining=remaining, billing_mode="credits", credits_comped=0)
    return b


class FakeTransport:
    def __init__(self, routes):
        self.routes = routes  # route -> (status, body) or callable(params)
        self.calls = []

    def __call__(self, route, params):
        self.calls.append((route, dict(params)))
        r = self.routes.get(route, (404, {"success": True, "credits_charged": 0, "error": "not_found"}))
        return r(params) if callable(r) else r


def transcript_ok(text="Today I bought every item in this store and you will not believe what happened next"):
    return lambda params: (200, {"success": True, "credits_charged": 1, "credits_remaining": 400,
                                 "billing_mode": "credits", "credits_comped": 0, "transcript": text})


def tiktok_routes(remaining=500):
    s, p = fx("tiktok_profile.json")
    s2, v = fx("tiktok_videos.json")
    return {
        "/v1/tiktok/profile": (s, paid(p, remaining)),
        "/v3/tiktok/profile/videos": (s2, paid(v, remaining - 1)),
        "/v1/tiktok/video/transcript": transcript_ok(),
    }


def youtube_routes(remaining=500):
    s, c = fx("youtube_channel.json")
    s2, v = fx("youtube_videos.json")
    return {
        "/v1/youtube/channel": (s, paid(c, remaining)),
        "/v1/youtube/channel-videos": (s2, paid(v, remaining - 1)),
        "/v1/youtube/video/transcript": lambda params: (200, {
            "success": True, "credits_charged": 1, "credits_remaining": remaining - 2, "billing_mode": "credits",
            "transcript": [{"text": "I just bought a Lamborghini"}, {"text": "and if you drive it around Earth"}]}),
        "/v1/youtube/video": lambda params: (200, {
            "success": True, "credits_charged": 1, "credits_remaining": remaining - 4, "billing_mode": "credits",
            "id": "x", "viewCountInt": 100, "likeCountInt": 5, "commentCountInt": 1}),
    }


def payload_any(body):
    return body.get("items")


class TestParseTarget(unittest.TestCase):
    def check(self, raw, platform, handle=None, channel_id=None, forced=None):
        t = ct.parse_target(raw, forced)
        self.assertEqual((t.platform, t.handle, t.channel_id), (platform, handle, channel_id), raw)

    def test_bare_handles_default_to_tiktok(self):
        self.check("@khaby.lame", "tiktok", "khaby.lame")
        self.check("khaby.lame", "tiktok", "khaby.lame")

    def test_platform_flag_and_prefix(self):
        self.check("@MrBeast", "youtube", "MrBeast", forced="youtube")
        self.check("@mrbeast", "instagram", "mrbeast", forced="ig")
        self.check("yt:MrBeast", "youtube", "MrBeast")
        self.check("twitter:@jack", "x", "jack")

    def test_tiktok_urls(self):
        self.check("https://www.tiktok.com/@khaby.lame", "tiktok", "khaby.lame")
        self.check("https://www.tiktok.com/@khaby.lame/video/7709194461913419038?lang=en", "tiktok", "khaby.lame")
        self.check("tiktok.com/@khaby.lame", "tiktok", "khaby.lame")

    def test_youtube_urls(self):
        self.check("https://www.youtube.com/@MrBeast/videos", "youtube", "MrBeast")
        self.check("https://m.youtube.com/@MrBeast", "youtube", "MrBeast")
        self.check("https://www.youtube.com/channel/UCX6OQ3DkcsbYNE6H8uQQuVA", "youtube", None, "UCX6OQ3DkcsbYNE6H8uQQuVA")
        self.check("youtube.com/c/MrBeast6000", "youtube", "MrBeast6000")

    def test_instagram_and_x_urls(self):
        self.check("https://www.instagram.com/mrbeast/", "instagram", "mrbeast")
        self.check("https://x.com/MrBeast", "x", "MrBeast")
        self.check("https://twitter.com/MrBeast/status/1", "x", "MrBeast")

    def test_rejects(self):
        for raw in ["", "https://www.youtube.com/watch?v=abc", "https://youtu.be/abc",
                    "https://www.instagram.com/p/abc/", "https://example.com/@x",
                    "https://www.tiktok.com/foryou", "bad handle with spaces"]:
            with self.assertRaises(ct.BadInput, msg=raw):
                ct.parse_target(raw)
        with self.assertRaises(ct.BadInput):
            ct.parse_target("@x", "myspace")


class TestClassify(unittest.TestCase):
    def test_data(self):
        self.assertEqual(ct.classify(200, {"success": True, "items": [1]}, payload_any), ct.DATA)

    def test_success_true_but_not_found(self):
        body = {"success": True, "credits_charged": 0, "error": "not_found", "message": "no results"}
        self.assertEqual(ct.classify(404, body, payload_any), ct.ABSENT)
        self.assertEqual(ct.classify(200, body, payload_any), ct.ABSENT)
        self.assertEqual(ct.classify(200, {"success": True, "notFound": True, "items": [1]}, payload_any), ct.ABSENT)

    def test_success_true_but_empty(self):
        self.assertEqual(ct.classify(200, {"success": True, "items": []}, payload_any), ct.NO_DATA)
        self.assertEqual(ct.classify(200, {"success": True}, payload_any), ct.NO_DATA)

    def test_blocked(self):
        for status, body in [(403, {"success": False, "error": "upstream_denied"}),
                             (502, {"success": False, "error": "upstream_blocked"}),
                             (429, {"success": False}), (599, {"success": False, "error": "network_timeout"}),
                             (200, {"success": False, "items": [1]}),
                             (200, {"success": True, "error": "upstream_timeout", "items": [1]}),
                             (200, "not a dict")]:
            self.assertEqual(ct.classify(status, body, payload_any), ct.BLOCKED, (status, body))

    def test_payload_errors_are_no_data(self):
        self.assertEqual(ct.classify(200, {"success": True, "items": None}, lambda b: b["missing"]["x"]), ct.NO_DATA)

    def test_paid_gate_shapes(self):
        s, b = fx("requires_paid_pack.json")
        self.assertEqual(ct.classify(s, b, payload_any), ct.PAID)
        self.assertTrue(ct.is_paid_gate(402, {"error": {"code": "requires_paid_pack"}}))
        self.assertTrue(ct.is_paid_gate(402, {"code": "requires_paid_pack"}))
        s2, b2 = fx("insufficient_credits.json")
        self.assertFalse(ct.is_paid_gate(s2, b2))


class TestPaidGate(unittest.TestCase):
    def test_fixture_matches_api_contract(self):
        s, b = fx("requires_paid_pack.json")
        self.assertEqual(s, 402)
        for k in ("success", "credits_charged", "error", "errorStatus", "message"):
            self.assertIn(k, b)
        self.assertIs(b["success"], False)
        self.assertEqual(b["credits_charged"], 0)
        self.assertEqual(b["errorStatus"], 402)

    def test_fixture_is_the_exact_shipped_shape(self):
        _, b = fx("requires_paid_pack.json")
        self.assertEqual(set(b), {"success", "credits_remaining", "credits_charged", "error",
                                  "errorStatus", "message", "upgrade_url"})
        self.assertEqual(b["error"], "requires_paid_pack")
        self.assertEqual(b["upgrade_url"], "https://fetchproof.com/pricing")
        self.assertEqual(b["credits_remaining"], 100)  # live capture from a fresh 100-credit account
        self.assertEqual(b["credits_charged"], 0)

    def test_gate_with_known_balance_counts_balance_but_prints_one_line(self):
        routes = tiktok_routes(remaining=12)
        s, b = fx("requires_paid_pack.json")
        routes["/v1/tiktok/video/transcript"] = (s, dict(b, credits_remaining=10))
        text, data = ct.run("@khaby.lame", None, FakeTransport(routes), now=NOW)
        self.assertEqual(data["credits"]["remaining"], 10)
        nudges = [ln for ln in text.splitlines() if "fetchproof.com" in ln]
        self.assertEqual(len(nudges), 1)
        self.assertIn("utm_content=paidgate", nudges[0])
        self.assertEqual(data["credits"]["used"], 2)

    def test_url_gets_utm(self):
        _, b = fx("requires_paid_pack.json")
        url = ct.paid_gate_url(b)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        self.assertTrue(url.startswith("https://fetchproof.com/pricing?"))
        self.assertEqual(q, {"utm_source": "fetchproof-skill", "utm_medium": "skill", "utm_content": "paidgate"})

    def test_url_keeps_own_query_and_replaces_utm(self):
        url = ct.paid_gate_url({"upgrade_url": "https://fetchproof.com/pricing?plan=freelance&utm_source=x"})
        q = urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query)
        self.assertIn(("plan", "freelance"), q)
        self.assertEqual([v for k, v in q if k == "utm_source"], ["fetchproof-skill"])

    def test_offsite_or_missing_url_falls_back(self):
        self.assertEqual(ct.paid_gate_url({"upgrade_url": "https://evil.example/pricing"}), ct.PAIDGATE_URL)
        self.assertEqual(ct.paid_gate_url({}), ct.PAIDGATE_URL)
        self.assertEqual(ct.paid_gate_url({"upgrade_url": "javascript:alert(1)"}), ct.PAIDGATE_URL)

    def test_line(self):
        self.assertEqual(ct.paid_gate_line("U"), "This source needs a paid pack ($27 for 25,000 credits): U")

    def test_run_continues_prints_once_and_never_retries(self):
        routes = youtube_routes()
        routes["/v1/youtube/video/transcript"] = fx("requires_paid_pack.json")
        tr = FakeTransport(routes)
        text, data = ct.run("@MrBeast", "youtube", tr, now=NOW)
        self.assertEqual(data["status"], ct.DATA)
        self.assertEqual(text.count("This source needs a paid pack"), 1)
        self.assertEqual(sum(1 for r, _ in tr.calls if r == "/v1/youtube/video/transcript"), 1)
        self.assertIn("## Top ", text)
        self.assertNotIn("Data from Fetchproof", text)  # one nudge per run: the gate line was it
        self.assertNotIn("left, about", text)
        self.assertIn("utm_content=paidgate", data["paid_gate"])

    def test_plain_402_is_out_of_credits(self):
        routes = tiktok_routes()
        routes["/v1/tiktok/profile"] = fx("insufficient_credits.json")
        with self.assertRaises(ct.OutOfCredits):
            ct.run("@khaby.lame", None, FakeTransport(routes), now=NOW)

    def test_401_is_bad_key(self):
        with self.assertRaises(ct.BadKey):
            ct.run("@a", None, FakeTransport({"/v1/tiktok/profile": (401, {"success": False})}), now=NOW)


class TestNudge(unittest.TestCase):
    def ledger(self, remaining):
        led = ct.Ledger()
        led.remaining = remaining
        return led

    def test_null_balance_gets_result_line_only(self):
        line = ct.closing_line(self.ledger(None), None, 5)
        self.assertTrue(line.startswith("Data from Fetchproof"))
        self.assertIn("utm_content=result", line)

    def test_low_balance(self):
        line = ct.closing_line(self.ledger(12), None, 5)
        self.assertTrue(line.startswith("12 credits left, about 2 more runs."))
        self.assertIn("https://fetchproof.com/pricing?", line)
        self.assertIn("utm_content=lowcredit", line)
        self.assertIn("less than 1 more run", ct.closing_line(self.ledger(3), None, 5))
        self.assertTrue(ct.closing_line(self.ledger(1), None, 5).startswith("1 credit left"))

    def test_high_balance_gets_result_line(self):
        self.assertIn("utm_content=result", ct.closing_line(self.ledger(25), None, 5))
        self.assertIn("utm_content=result", ct.closing_line(self.ledger(24000), None, 5))

    def test_paid_gate_suppresses_closing_line(self):
        self.assertIsNone(ct.closing_line(self.ledger(3), "https://fetchproof.com/pricing", 5))

    def test_all_links_carry_utm(self):
        for url, content in [(ct.LOWCREDIT_URL, "lowcredit"), (ct.RESULT_URL, "result"), (ct.PAIDGATE_URL, "paidgate")]:
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
            self.assertEqual(q, {"utm_source": "fetchproof-skill", "utm_medium": "skill", "utm_content": content})

    def test_exactly_one_nudge_in_a_low_balance_run(self):
        text, _ = ct.run("@khaby.lame", None, FakeTransport(tiktok_routes(remaining=10)), now=NOW)
        nudges = [ln for ln in text.splitlines() if "fetchproof.com" in ln]
        self.assertEqual(len(nudges), 1)
        self.assertIn("utm_content=lowcredit", nudges[0])

    def test_exactly_one_nudge_in_owner_mode(self):
        s, p = fx("tiktok_profile.json")
        s2, v = fx("tiktok_videos.json")
        tr = FakeTransport({"/v1/tiktok/profile": (s, p), "/v3/tiktok/profile/videos": (s2, v)})
        text, data = ct.run("@khaby.lame", None, tr, now=NOW)
        nudges = [ln for ln in text.splitlines() if "fetchproof.com" in ln]
        self.assertEqual(len(nudges), 1)
        self.assertIn("utm_content=result", nudges[0])
        self.assertIsNone(data["credits"]["remaining"])


class TestBudget(unittest.TestCase):
    def test_plans_fit_budget(self):
        for platform in ct.PLAN:
            self.assertLessEqual(ct.planned_cost(platform), ct.DEFAULT_MAX_CREDITS, platform)
        self.assertEqual(ct.planned_cost("tiktok"), 4)
        self.assertEqual(ct.planned_cost("youtube"), 5)

    def test_every_planned_route_is_priced(self):
        for routes in ct.PLAN.values():
            for r in routes:
                self.assertIn(r, ct.COST)

    def test_tiktok_run_uses_four_credits(self):
        tr = FakeTransport(tiktok_routes())
        text, data = ct.run("@khaby.lame", None, tr, now=NOW)
        self.assertEqual([r for r, _ in tr.calls], ct.PLAN["tiktok"])
        self.assertEqual(data["credits"]["used"], 4)
        self.assertIn("Credits: charged 4 · ", text)
        self.assertIn("## Hooks", text)

    def test_youtube_run_uses_five_credits(self):
        tr = FakeTransport(youtube_routes())
        text, data = ct.run("@MrBeast", "youtube", tr, now=NOW)
        self.assertEqual(sorted(r for r, _ in tr.calls), sorted(ct.PLAN["youtube"]))
        self.assertEqual(data["credits"]["used"], 5)

    def test_max_calls_caps_free_retries(self):
        routes = tiktok_routes()
        routes["/v1/tiktok/video/transcript"] = (200, {"success": True, "credits_charged": 0, "transcript": ""})
        tr = FakeTransport(routes)
        text, data = ct.run("@khaby.lame", None, tr, max_calls=4, now=NOW)
        self.assertEqual(len(tr.calls), 4)
        self.assertIn("skipped (budget)", text)

    def test_cap_drops_optional_calls(self):
        tr = FakeTransport(youtube_routes())
        text, data = ct.run("@MrBeast", "youtube", tr, max_credits=3, now=NOW)
        self.assertEqual(len(tr.calls), 3)
        self.assertLessEqual(data["credits"]["used"], 3)
        self.assertIn("skipped (budget)", text)

    def test_owner_comped_credits_count_as_used(self):
        s, p = fx("tiktok_profile.json")
        led = ct.Ledger()
        led.settle("/v1/tiktok/profile", "profile", s, p, ct.DATA)
        self.assertEqual((led.used, led.charged, led.comped, led.owner_mode), (1, 0, 1, True))

    def test_empty_transcript_costs_nothing_and_is_no_data(self):
        routes = tiktok_routes()
        routes["/v1/tiktok/video/transcript"] = (200, {"success": True, "credits_charged": 0,
                                                       "credits_remaining": 498, "transcript": ""})
        tr = FakeTransport(routes)
        text, data = ct.run("@khaby.lame", None, tr, now=NOW)
        self.assertEqual(data["credits"]["used"], 2)
        self.assertNotIn("## Hooks", text)
        self.assertIn("transcript: no-data", text)
        # empty transcripts are free, so it tries the next top videos, up to the limit
        tries = sum(1 for r, _ in tr.calls if r == "/v1/tiktok/video/transcript")
        self.assertEqual(tries, ct.MAX_TRANSCRIPT_TRIES)

    def test_silent_video_is_skipped_for_the_next_one(self):
        routes = tiktok_routes()
        seen = []

        def tr_route(params):
            seen.append(params["url"])
            if len(seen) == 1:
                return 200, {"success": True, "credits_charged": 0, "credits_remaining": 498, "transcript": ""}
            return transcript_ok()(params)
        routes["/v1/tiktok/video/transcript"] = tr_route
        text, data = ct.run("@khaby.lame", None, FakeTransport(routes), now=NOW)
        self.assertEqual(len(seen), 3)
        self.assertEqual(data["credits"]["used"], 4)
        self.assertEqual(text.count("views · \""), 2)

    def test_blocked_transcripts_stop_after_first(self):
        routes = youtube_routes()
        routes["/v1/youtube/video/transcript"] = (502, {"success": False, "credits_charged": 0,
                                                        "error": "internal_server_error"})
        tr = FakeTransport(routes)
        text, data = ct.run("@MrBeast", "youtube", tr, now=NOW)
        self.assertEqual(sum(1 for r, _ in tr.calls if r == "/v1/youtube/video/transcript"), 1)
        self.assertIn("transcript: blocked", text)
        self.assertEqual(data["credits"]["used"], 3)


class TestOutputFormat(unittest.TestCase):
    def test_header_is_the_handle(self):
        text, _ = ct.run("@khaby.lame", None, FakeTransport(tiktok_routes()), now=NOW)
        lines = text.splitlines()
        self.assertEqual(lines[0], "# @khaby.lame · TikTok")
        self.assertTrue(lines[1].startswith("Khabane lame ✓ · 162.9M followers"))

    def test_youtube_header(self):
        text, _ = ct.run("yt:MrBeast", None, FakeTransport(youtube_routes()), now=NOW)
        self.assertEqual(text.splitlines()[0], "# @MrBeast · YouTube")

    def test_credits_line_with_balance(self):
        led = ct.Ledger()
        led.charged, led.remaining = 3, 97
        led.calls = [ct.CallRecord("r", "l", ct.DATA, 1, 0, 200)] * 4
        self.assertEqual(ct.credits_line(led, 2.2), "Credits: charged 3 · 97 remaining · 4 calls · 2s")

    def test_credits_line_owner_key(self):
        led = ct.Ledger()
        led.comped = 4
        led.calls = [ct.CallRecord("r", "l", ct.DATA, 0, 1, 200)] * 4
        self.assertEqual(ct.credits_line(led, 2), "Credits: charged 0 · owner key, comped · 4 calls · 2s")

    def test_paid_run_footer(self):
        text, _ = ct.run("@khaby.lame", None, FakeTransport(tiktok_routes(remaining=500)), now=NOW)
        lines = text.splitlines()
        self.assertTrue(lines[-2].startswith("Credits: charged 4 · "))
        self.assertEqual(lines[-1], "Data from Fetchproof: https://fetchproof.com/?utm_source=fetchproof-skill"
                                    "&utm_medium=skill&utm_content=result")

    def test_mostly_empty_metric_columns_are_dropped(self):
        top = [ct.Post(id=str(i), url="u", text=f"t{i}", views=100 * (5 - i), duration_s=60, ts=NOW - 86400)
               for i in range(5)]
        top[0].likes = 10  # 1 of 5 rows has likes, none has comments: drop Likes, Comments and ER
        lines = ct.posts_table(top, NOW)
        self.assertEqual(lines[0], "| # | Post | Age | Views | Length |")
        self.assertEqual(lines[1], "|---|---|---|---|---|")
        self.assertEqual(len(lines), 7)
        self.assertTrue(all(ln.count("|") == 6 for ln in lines))

    def test_filled_metric_columns_stay(self):
        top = [ct.Post(id=str(i), url="u", text="t", views=1000, likes=50, comments=5 if i < 3 else None,
                       duration_s=30, ts=NOW) for i in range(5)]
        self.assertEqual(ct.posts_table(top, NOW)[0], "| # | Post | Age | Views | Likes | Comments | ER | Length |")
        top[2].comments = None  # now 2 of 5 have comments: more than half empty
        self.assertEqual(ct.posts_table(top, NOW)[0], "| # | Post | Age | Views | Likes | ER | Length |")

    def test_youtube_run_without_likes_has_no_empty_columns(self):
        routes = youtube_routes()
        routes["/v1/youtube/video"] = (404, {"success": True, "credits_charged": 0, "error": "not_found"})
        text, _ = ct.run("@MrBeast", "youtube", FakeTransport(routes), now=NOW)
        self.assertIn("| # | Post | Age | Views | Length |", text)
        self.assertNotIn("Likes", text)
        self.assertNotIn("paid pack", text.split("## Top ")[1].split("##")[0])

    def test_table_has_ten_rows_and_states_its_denominator(self):
        posts = [ct.Post(id=str(i), url="u", text=f"Win ${i} vs {i}" if i < 6 else f"post {i}",
                         views=1000 * (31 - i), duration_s=600, ts=NOW - i * 86400) for i in range(30)]
        a = ct.analyze("youtube", ct.Profile(followers=10 ** 6), posts, NOW)
        self.assertEqual(len(a["top"]), 10)
        self.assertEqual(len(ct.posts_table(a["top"], NOW)), 12)
        for w in a["works"]:
            self.assertRegex(w, r"of the last 30 posts|over the last 30 posts|Of the last 30 posts", w)
        self.assertTrue(any("the 15 most-viewed titles" in w and "of 15" in w for w in a["works"]))

    def test_rendered_table_heading(self):
        text, _ = ct.run("@khaby.lame", None, FakeTransport(tiktok_routes()), now=NOW)
        self.assertIn("## Top 8 of the last 8 posts, by views", text)
        text, _ = ct.run("@khaby.lame", None, FakeTransport(tiktok_routes()), now=NOW, rows=3)
        self.assertIn("## Top 3 of the last 8 posts, by views", text)

    def test_save_raw_and_replay_round_trip(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "calls.jsonl")
            live_text, live = ct.run("@khaby.lame", None, ct.recording_transport(FakeTransport(tiktok_routes()), path), now=NOW)
            with open(path, encoding="utf-8") as f:
                raw = f.read()
            self.assertNotIn("x-api-key", raw)
            text, data = ct.run("@khaby.lame", None, ct.replay_transport(path), now=NOW)
            strip = lambda t: "\n".join(ln for ln in t.splitlines() if not ln.startswith("Credits:"))
            self.assertEqual(strip(text), strip(live_text))
            self.assertEqual(data["credits"]["charged"], live["credits"]["charged"])

    def test_absent_header(self):
        tr = FakeTransport({"/v1/tiktok/profile": (404, {"success": True, "credits_charged": 1,
                                                          "credits_remaining": 99, "error": "not_found"})})
        text, _ = ct.run("@nobody_here_123", None, tr, now=NOW)
        self.assertTrue(text.startswith("# @nobody_here_123 · TikTok: not found"))


class TestTeardown(unittest.TestCase):
    def test_absent_profile_stops_early(self):
        tr = FakeTransport({"/v1/tiktok/profile": (404, {"success": True, "credits_charged": 1,
                                                          "credits_remaining": 99, "error": "not_found"})})
        text, data = ct.run("@nobody_here_123", None, tr, now=NOW)
        self.assertEqual(data["status"], ct.ABSENT)
        self.assertEqual(len(tr.calls), 1)
        self.assertIn("not found", text)

    def test_blocked_data_is_never_surfaced(self):
        routes = tiktok_routes()
        _, v = fx("tiktok_videos.json")
        routes["/v3/tiktok/profile/videos"] = (502, dict(v, success=False, error="upstream_blocked"))
        text, data = ct.run("@khaby.lame", None, FakeTransport(routes), now=NOW)
        self.assertEqual(data["posts"], [])
        self.assertIn("recent videos: blocked", text)

    def test_sections(self):
        text, _ = ct.run("@khaby.lame", None, FakeTransport(tiktok_routes()), now=NOW)
        for h in ("## Numbers", "Cadence:", "Engagement rate:", "Formats:", "## Top ", "## What works"):
            self.assertIn(h, text)

    def test_engagement_rate(self):
        p = ct.Post(id="1", url="", text="", views=1000, likes=50, comments=10, shares=40)
        self.assertAlmostEqual(p.engagement(), 0.1)
        self.assertIsNone(ct.Post(id="1", url="", text="", views=None, likes=5).engagement())

    def test_relative_age(self):
        self.assertEqual(ct.parse_relative_age("2d ago"), 2)
        self.assertEqual(ct.parse_relative_age("3 weeks ago"), 21)
        self.assertAlmostEqual(ct.parse_relative_age("1mo ago"), 30.4)
        self.assertEqual(ct.parse_relative_age("Streamed 1 year ago"), 365)
        self.assertIsNone(ct.parse_relative_age(None))

    def test_pinned_posts_excluded_from_cadence(self):
        posts = [ct.Post(id=str(i), url="", text="", ts=NOW - d * 86400) for i, d in enumerate([400, 2, 4, 6, 8])]
        ct.mark_pinned(posts, NOW)
        self.assertTrue(posts[0].pinned)
        cad = ct.cadence(posts, NOW)
        self.assertEqual(cad["n"], 4)
        self.assertAlmostEqual(cad["per_week"], 3.5)

    def test_fmt(self):
        self.assertEqual(ct.fmt_num(529000000), "529M")
        self.assertEqual(ct.fmt_num(1500), "1.5K")
        self.assertEqual(ct.fmt_dur(2980), "49:40")
        self.assertEqual(ct.fmt_dur(3700), "1:01:40")
        self.assertEqual(ct.fmt_pct(0.0005), "0.05%")
        self.assertEqual(ct.fmt_pct(0.125), "12.5%")

    def test_format_median_needs_most_posts_to_have_views(self):
        posts = [ct.Post(id=str(i), url="", text="", views=v, duration_s=20, ts=NOW - i * 86400)
                 for i, v in enumerate([800000, 8000, None, None, None])]
        a = ct.analyze("tiktok", ct.Profile(), posts, NOW)
        self.assertEqual(a["formats"], [("15-35s", 5, None)])


if __name__ == "__main__":
    unittest.main()


class TestTranscriptVerdict(unittest.TestCase):
    """Install-test rules for a direct YouTube transcript call. YouTube letting us through is never a failure."""

    def test_real_transcript_passes(self):
        body = {"success": True, "credits_charged": 1, "transcript": [{"text": "hello"}]}
        self.assertEqual(ct.transcript_verdict(200, body), ("pass", "transcript"))
        self.assertEqual(ct.transcript_verdict(200, {"success": True, "transcript_only_text": "hi"})[0], "pass")

    def test_paid_gate_passes(self):
        s, b = fx("requires_paid_pack.json")
        self.assertEqual(ct.transcript_verdict(s, b), ("pass", "requires_paid_pack"))

    def test_success_without_data_is_flagged(self):
        for body in ({"success": True, "transcript": []}, {"success": True}, {"success": True, "transcript_only_text": ""}):
            self.assertEqual(ct.transcript_verdict(200, body)[0], "flag", body)

    def test_other_errors_reported_as_is(self):
        v = ct.transcript_verdict(502, {"success": False, "error": "internal_server_error"})
        self.assertEqual(v, ("error", "HTTP 502: internal_server_error"))
        self.assertEqual(ct.transcript_verdict(402, {"error": "insufficient_credits"})[0], "error")


@unittest.skipUnless(os.environ.get("FETCHPROOF_LIVE") == "1" and os.environ.get("FETCHPROOF_API_KEY"),
                     "live check: set FETCHPROOF_LIVE=1 and FETCHPROOF_API_KEY (1 call, at most 1 credit)")
class TestLiveYoutubeTranscript(unittest.TestCase):
    def test_direct_call(self):
        call = ct.http_transport(os.environ["FETCHPROOF_API_KEY"])
        status, body = call("/v1/youtube/video/transcript", {"url": "https://www.youtube.com/watch?v=plN7JMbadRg"})
        verdict, why = ct.transcript_verdict(status, body)
        print(f"\nlive youtube transcript: {verdict} ({why})", file=sys.stderr)
        self.assertNotEqual(verdict, "flag", why)


class TestTranscriptCleaning(unittest.TestCase):
    def test_webvtt(self):
        vtt = "WEBVTT\n\n00:00:00.120 --> 00:00:01.240\nesta aquí mira\n\n00:00:01.280 --> 00:00:02.240\nes la teja\n"
        self.assertEqual(ct.clean_transcript(vtt), "esta aquí mira es la teja")

    def test_srt_and_plain(self):
        srt = "1\n00:00:01,000 --> 00:00:02,000\nHello there\n2\n00:00:02,000 --> 00:00:03,000\n<i>friend</i>\n"
        self.assertEqual(ct.clean_transcript(srt), "Hello there friend")
        self.assertEqual(ct.clean_transcript("  plain   text "), "plain text")

    def test_tiktok_prefers_timestamped_segments(self):
        body = {"transcript": "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nx", "transcript_with_timestamp": [
            {"start": 0, "end": 1, "text": "Hi"}, {"start": 1, "end": 2, "text": "all"}]}
        self.assertEqual(ct._tt_transcript(body), "Hi all")
