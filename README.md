# brokensince-sandbox: a human-approved fix, end to end

[BrokenSince](https://github.com/aimanmalib/brokensince) triages pandas bug reports, and it never posts on pandas: the pandas
maintainers do not want bots acting on their issues. This repo shows the next step on a project we own. The bot finds when a
bug started and which commit caused it, proposes one action on the issue, waits for a maintainer to approve it, and only then
opens the pull request.

`tinystats` is a small statistics package with five release tags (`v0.1.0` to `v0.5.0`) and two regressions committed on purpose:

| Issue | Symptom | Broken since | Culprit commit |
|---|---|---|---|
| [#1](https://github.com/aimanmalib/brokensince-sandbox/issues/1) | `median([1, 2, 3, 4])` returns 3, not 2.5 | `v0.3.0` | "Simplify median(): index the sorted list directly" |
| [#2](https://github.com/aimanmalib/brokensince-sandbox/issues/2) | `percentile(xs, 100)` raises `IndexError` | `v0.4.0` | "percentile(): drop the redundant upper-index clamp" |

## What the bot does

1. **`propose`**: for each open `bug` issue with a ```python repro, it runs the repro as a pytest file in docker with no network
   on the release tags that BrokenSince's `bisect` needs to find the first broken release, then runs the same bisect over the commits
   between the last good and the first broken release. It posts the evidence and one proposed action (revert the culprit commit,
   add the repro as a regression test) and labels the issue `awaiting-approval`. Nothing in the code changes.
2. **Wait**: `act` reads the comments. Without a `/approve` or `/reject` from someone with write access, posted after the
   proposal, it does nothing.
3. **`/approve`**: it reverts the culprit on a new branch, adds `tests/test_issue_<n>.py`, runs the whole suite in the same
   sandbox, and opens the pull request only if the suite passes. `/reject` labels the issue and stops.

Run recorded on 7 December 2026: issue #1 was approved and got
[pull request #3](https://github.com/aimanmalib/brokensince-sandbox/pull/3); issue #2 was not approved, so the bot left it alone.
Recording: [demo.mp4 in the release](https://github.com/aimanmalib/brokensince-sandbox/releases/tag/demo-20261207).

![Terminal recording: propose, act before approval does nothing, /approve on issue 1, act opens pull request 3](https://github.com/aimanmalib/brokensince-sandbox/releases/download/demo-20261207/demo.gif)

The bot prints BrokenSince's status words, which are Malay: `lulus` = pass, `gagal` = fail, `lain` = other (here an
`ImportError` on `v0.1.0`, which has no `percentile`; such a run bounds the range and never counts as evidence).

The bisect and the pytest status rules are imported unchanged from BrokenSince (`brokensince.bisect.bisect`,
`brokensince.sandbox.parse_pytest`). The bot itself is one file: [`agent/approval_bot.py`](agent/approval_bot.py).

## Try it on your own fork

You need Docker, [uv](https://docs.astral.sh/uv/) and the GitHub CLI (`gh auth login`). No API key.

```bash
gh repo fork aimanmalib/brokensince-sandbox --clone && cd brokensince-sandbox
git fetch --tags upstream && git push origin --tags
uv pip install --target .cache/deps --python-version 3.12 --python-platform x86_64-unknown-linux-gnu pytest==8.3.4
bs() { uv run -q --no-project --with 'brokensince @ git+https://github.com/aimanmalib/brokensince' python agent/approval_bot.py --repo <you>/brokensince-sandbox "$@"; }
gh issue create --label bug --title "median of an even list" --body $'```python\nfrom tinystats import median\nassert median([1, 2, 3, 4]) == 2.5\n```'
bs propose     # posts the evidence and the proposal, labels the issue awaiting-approval
bs act         # nothing happens yet
gh issue comment <n> --body /approve
bs act         # opens the pull request
```

(Create the `bug` label first if your fork has none: `gh label create bug`.)

License: Apache-2.0.

## Work with Sasa Teguh

[![Work with Sasa Teguh: book a call](https://raw.githubusercontent.com/sasateguh/.github/main/assets/work-with-sasa-teguh.png)](https://sasateguh.com/book)

I built this project. I run [Sasa Teguh](https://sasateguh.com), a studio in Malaysia that builds websites found on Google and in AI answers, and sets up systems like this one for businesses.

[Book a call](https://sasateguh.com/book) · hello@sasateguh.com · [More from Sasa Teguh](https://github.com/sasateguh)
