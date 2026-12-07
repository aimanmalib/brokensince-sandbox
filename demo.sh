#!/usr/bin/env bash
# The recorded run: propose, show the gate holding, one maintainer approval, act.
set -e
BOT="uv run -q --project $HOME/brokensince python agent/approval_bot.py --repo aimanmalib/brokensince-sandbox"
step() { printf '\n\033[1;36m$ %s\033[0m\n' "$*"; }
step "gh issue list --label bug"; gh issue list --repo aimanmalib/brokensince-sandbox --label bug
step "approval_bot.py propose"; $BOT propose
step "approval_bot.py act      # before approval"; $BOT act
step "gh issue comment 1 --body /approve      # a maintainer approves issue 1 only"
gh issue comment 1 --repo aimanmalib/brokensince-sandbox --body "/approve"
step "approval_bot.py act      # after approval"; $BOT act
step "gh pr list"; gh pr list --repo aimanmalib/brokensince-sandbox
step "gh issue list --label bug"; gh issue list --repo aimanmalib/brokensince-sandbox --label bug
