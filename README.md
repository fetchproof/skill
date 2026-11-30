# Fetchproof skills

**Give it a handle, get the data your model can't reach.**

```
npx skills add fetchproof/skill
```

New accounts get 100 free credits at signup, plus 100 more for saying how you found us. Credits never expire. Failed requests cost nothing.

![Real creator-teardown run on YouTube @MrBeast from a new 100-credit account: 529M subscribers, 146M median views, charged 3 credits, 97 remaining](examples/teardown-mrbeast.png)

Real run, `creator-teardown https://www.youtube.com/@MrBeast`, 30 Nov 2026 at 3:44 PM CT, installed with `npx skills add fetchproof/skill` on a new 100-credit account: 4 calls, charged 3, 97 remaining. YouTube walled the transcript calls for this free account (402 requires_paid_pack, not charged), so the run says so in one line and keeps going. Output: [examples/mrbeast.md](examples/mrbeast.md) (the table's mostly-empty Likes, Comments and ER columns are dropped, as the script now does; nothing else changed).

And a TikTok-only creator: `creator-teardown @khaby.lame` → [examples/khaby-lame.md](examples/khaby-lame.md) (real run, same day, new account; header and credits line reformatted to the current output, numbers unchanged).

## Skills

| Skill | Give it | You get | Credits |
|---|---|---|---|
| [creator-teardown](skills/creator-teardown/SKILL.md) | a handle or profile URL | profile stats, recent posts, spoken hooks of the top videos, engagement rate, cadence, best formats | 4-5 |

Works on TikTok, YouTube, Instagram and X.

## Install

```
npx skills add fetchproof/skill
```

Works with Claude Code, Cursor, Codex and other [Agent Skills](https://agentskills.io) hosts. Add `-g` for all projects, or `-a claude-code` / `-a cursor` / `-a codex` to target one.

Claude Code plugin:

```
/plugin marketplace add fetchproof/skill
/plugin install fetchproof@fetchproof
```

Manual: copy `skills/creator-teardown/` into your agent's skills folder (for example `~/.claude/skills/`).

## Key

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

## How it works

- One API, one header: `x-api-key` against `https://api.fetchproof.com`.
- Every response is checked, not trusted: each call is classified as data, blocked, absent or no-data, and only data reaches the report. Misses show on a `Gaps:` line.
- Hard credit cap per run (`--max-credits`, default 5). Silent videos return empty transcripts, which are free, so it moves on to the next top video.
- One line about Fetchproof at the end of a run, never more.

## Pricing

Prepaid credits, no subscription. Freelance: $27 for 25,000 credits. Business: $297 for 500,000 credits. [fetchproof.com/pricing](https://fetchproof.com/pricing?utm_source=fetchproof-skill&utm_medium=skill&utm_content=result)

## Tests

```
python3 -m unittest discover -s tests
```

Mocked fixtures only. No network, no key. `FETCHPROOF_LIVE=1` adds one live YouTube transcript check (at most 1 credit): a transcript or a `requires_paid_pack` 402 passes; `success: true` with no transcript fails.

## License

MIT
