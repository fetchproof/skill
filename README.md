# Creator Teardown

[![License: MIT](https://img.shields.io/github/license/fetchproof/skill)](LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/fetchproof/skill)](https://github.com/fetchproof/skill/stargazers)

**An Agent Skill for Claude Code, Codex, and Cursor that analyzes any YouTube, TikTok, Instagram, or X creator — profile stats, recent posts, transcripts, engagement rate, and posting cadence.**

```
npx skills add fetchproof/skill
```

Claude Code plugin:

```
/plugin marketplace add fetchproof/skill
/plugin install fetchproof@fetchproof
```

Works with Claude Code, Cursor, Codex, and other [Agent Skills](https://agentskills.io) hosts. Add `-g` for all projects, or `-a claude-code` / `-a cursor` / `-a codex` to target one. Manual install: copy `skills/creator-teardown/` into your agent's skills folder (for example `~/.claude/skills/`).

![Real creator-teardown run on YouTube @MrBeast from a new account: 529M subscribers, top 10 of the last 30 videos by views, charged 3 credits, 94 remaining](examples/teardown-mrbeast.png)

Real run, `creator-teardown https://www.youtube.com/@MrBeast`, 30 Nov 2026 at 3:51 PM CT, installed with `npx skills add fetchproof/skill` on a new account: 4 calls, charged 3, 94 remaining. YouTube walled the transcript call for this free account (402 requires_paid_pack, not charged), so the run says so in one line and keeps going. Unedited output: [examples/mrbeast.md](examples/mrbeast.md).

And a TikTok-only creator: `creator-teardown @khaby.lame` → [examples/khaby-lame.md](examples/khaby-lame.md) (real run, same day, new account; header and credits line reformatted to the current output, numbers unchanged).

## What you get

Give it a handle or profile URL. You get:

- Profile stats (subscribers or followers)
- Posting cadence and median views over the recent posts
- Engagement rate
- The top 10 of the last 30 posts, by views (change the table size with `--rows`)
- Spoken hooks from transcripts of the top videos, when they're available
- A short "what works" teardown, with the denominator behind every claim
- A `Gaps:` line when a call is blocked or returns no data

Works on **YouTube, TikTok, Instagram, and X**.

| Platform | Calls | Credits |
|---|---|---|
| YouTube | channel, recent videos, 2 transcripts, top video stats | about 3, at most 5 |
| TikTok | profile, recent videos, 2 transcripts | about 3, at most 4 |
| Instagram | profile (includes the recent grid) | 1–2 |
| X | profile, recent posts | 2 |

## Cost

A typical YouTube or TikTok run costs about 3 credits — the MrBeast example above was charged 3. Each run is capped at 5 credits by default (`--max-credits`). Empty transcripts, errors, and blocked calls cost nothing.

New accounts get 100 free credits at signup, plus 100 more for saying how you found us. Credits are prepaid and never expire. There is no subscription.

Packs: $27 for 25,000 credits, or $297 for 500,000 credits. [fetchproof.com/pricing](https://fetchproof.com/pricing?utm_source=fetchproof-skill&utm_medium=skill&utm_content=result)

## Get an API key

1. Sign up at [app.fetchproof.com](https://app.fetchproof.com/?utm_source=fetchproof-skill&utm_medium=skill&utm_content=result) and copy your API key.
2. `export FETCHPROOF_API_KEY=...` in your shell profile, or set it in your agent's environment.

Don't paste the key into a chat.

## Use

Ask your agent:

> tear down @khaby.lame
> what's working for youtube.com/@MrBeast?
> creator teardown of @nike on instagram

Or run the script yourself (Python 3.8+, no dependencies):

```
cd skills/creator-teardown
python3 scripts/creator_teardown.py @khaby.lame
python3 scripts/creator_teardown.py https://www.youtube.com/@MrBeast
python3 scripts/creator_teardown.py nike --platform instagram
python3 scripts/creator_teardown.py @khaby.lame --plan        # calls + worst-case credits, spends nothing
python3 scripts/creator_teardown.py @khaby.lame --json        # normalised data
python3 scripts/creator_teardown.py @khaby.lame --max-calls 4 # hard cap on calls, free ones included
```

## FAQ

**How do I analyze a YouTube or TikTok competitor with Claude Code?**
Install the skill, set `FETCHPROOF_API_KEY`, and ask something like "what's working for youtube.com/@MrBeast?" or "tear down @khaby.lame".

**Does this work with Codex and Cursor?**
Yes. `npx skills add fetchproof/skill` works with Claude Code, Cursor, Codex, and other Agent Skills hosts. Claude Code can also install it as a plugin with the `/plugin` commands above.

**Does creator-teardown work on Instagram and X?**
Yes. Pass a profile URL, or a bare handle with `--platform instagram` or `--platform x`. A bare handle defaults to TikTok.

**How much does a creator teardown cost?**
About 3 credits for a typical run. New accounts get 100 free credits, plus 100 for saying how you found us. Credits are prepaid, never expire, and failed requests cost nothing. Packs are $27 for 25,000 credits and $297 for 500,000 credits.

**How do I get a Fetchproof API key?**
Create an account at [app.fetchproof.com](https://app.fetchproof.com/?utm_source=fetchproof-skill&utm_medium=skill&utm_content=result) and copy the key. Keep it in your environment, not in a chat.

**What if a YouTube transcript or another call is blocked?**
The run continues. Misses show on a `Gaps:` line. A free account may see `requires_paid_pack` on some transcript calls; those calls are not charged.

## How it works

- One API, one header: `x-api-key` against `https://api.fetchproof.com`.
- Every response is checked, not trusted: each call is classified as data, blocked, absent or no-data, and only data reaches the report. Misses show on a `Gaps:` line.
- Hard credit cap per run (`--max-credits`, default 5). Silent videos return empty transcripts, which are free, so it moves on to the next top video.
- One line about Fetchproof at the end of a run, never more.

## Tests

```
python3 -m unittest discover -s tests
```

Mocked fixtures only. No network, no key. `FETCHPROOF_LIVE=1` adds one live YouTube transcript check (at most 1 credit): a transcript or a `requires_paid_pack` 402 passes; `success: true` with no transcript fails.

## License

MIT
