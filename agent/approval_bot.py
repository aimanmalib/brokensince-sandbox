"""BrokenSince approval bot for this sandbox repo.

Two passes, both safe to run again:

  propose  For each open issue labelled `bug` with a ```python repro: run the repro on every release tag in a sandbox
           (docker, no network), find the first broken release with BrokenSince's bisect, then bisect the commits
           between the last good and the first broken release to name the culprit commit. Post that evidence and ONE
           proposed action on the issue, label it `awaiting-approval`, and stop. Nothing in the code changes.

  act      For each issue labelled `awaiting-approval`: look for a `/approve` or `/reject` comment written after the
           proposal by someone with write access (OWNER, MEMBER or COLLABORATOR). No such comment: do nothing.
           `/approve`: revert the culprit commit on a new branch, add the repro as a regression test, run the full test
           suite in the sandbox, and open a pull request only if it passes. `/reject`: label it and stop.

The bisect and the pytest status rules come from BrokenSince (github.com/aimanmalib/brokensince), imported unchanged:
`brokensince.bisect.bisect` and `brokensince.sandbox.parse_pytest`.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import textwrap
import time
import uuid
from pathlib import Path

from brokensince.bisect import bisect
from brokensince.sandbox import parse_pytest
from packaging.version import Version

ROOT = Path(__file__).resolve().parent.parent
DEPS = ROOT / ".cache" / "deps"  # pytest only, built once: see README
IMAGE = "python:3.12-slim"
MARK = "<!-- brokensince-proposal "
WRITERS = {"OWNER", "MEMBER", "COLLABORATOR"}
LABELS = {"awaiting-approval": "fbca04", "approved": "0e8a16", "rejected": "b60205", "pr-opened": "5319e7"}


def say(msg: str) -> None:
    print(msg, flush=True)


def sh(args: list[str], cwd: Path | None = None, check: bool = True, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=cwd, check=check, capture_output=True, text=True, **kw)


def gh_json(args: list[str]):
    return json.loads(sh(["gh", *args]).stdout or "null")


# ---------- sandbox ----------

def export_tree(rev: str, dest: Path) -> Path:
    """The source tree at one tag or commit, as plain files (git archive), so nothing from the work tree leaks in."""
    dest.mkdir(parents=True)
    arch = sh(["git", "archive", "--format=tar", rev], cwd=ROOT).stdout  # text mode is fine: plain ASCII sources
    subprocess.run(["tar", "-x", "-C", str(dest)], input=arch.encode(), check=True)
    return dest


def run_pytest(src: Path, test_path: str) -> dict:
    """pytest inside docker: no network, read-only root, non-root user, source and deps mounted read-only."""
    name = f"bs-sandbox-{uuid.uuid4().hex[:8]}"
    cmd = ["docker", "run", "--rm", "--name", name, "--network", "none", "--cpus", "1", "--memory", "512m",
           "--pids-limit", "128", "--read-only", "--tmpfs", "/tmp:rw,size=64m", "--user", "65534:65534",
           "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
           "-e", "PYTHONPATH=/deps:/src", "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "HOME=/tmp",
           "-v", f"{DEPS}:/deps:ro", "-v", f"{src}:/src:ro", "-w", "/src", IMAGE,
           "python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short", test_path]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-fv", name], capture_output=True)
        return {"status": "tamat_masa", "exc_type": None, "message": "timeout", "output": ""}
    out = (p.stdout + p.stderr)[-3000:]
    return {**parse_pytest(p.returncode, out), "output": out}


def run_repro(rev: str, test_src: str, work: Path) -> dict:
    src = export_tree(rev, work / f"src-{rev[:12]}-{uuid.uuid4().hex[:4]}")
    (src / "test_repro_issue.py").write_text(test_src)
    return run_pytest(src, "test_repro_issue.py")


# ---------- reading the issue ----------

def repro_test(body: str) -> str | None:
    m = re.search(r"```(?:python|py)\s*\n(.*?)```", body or "", re.S)
    if not m:
        return None
    code = m.group(1)
    if re.search(r"^def test_", code, re.M):
        return code
    return "def test_repro():\n" + textwrap.indent(code, "    ")


def release_tags() -> list[str]:
    tags = sh(["git", "tag", "--list", "v*"], cwd=ROOT).stdout.split()
    return sorted(tags, key=lambda t: Version(t[1:]))


# ---------- propose ----------

def investigate(test_src: str) -> dict:
    tags = release_tags()
    by_ver = {t[1:]: t for t in tags}
    with tempfile.TemporaryDirectory(prefix="bs-sandbox-") as tmp:
        work = Path(tmp)
        rel_log: dict[str, dict] = {}

        def rel_runner(v: str) -> dict:
            r = run_repro(by_ver[v], test_src, work)
            rel_log[v] = r
            say(f"  release {by_ver[v]:<8} {r['status']:<6} {r.get('exc_type') or ''}")
            return r

        say(f"  releases: {' '.join(tags)}  (latest {tags[-1]})")
        rel = bisect(list(by_ver), tags[-1][1:], rel_runner, confirm_runs=1)
        out = {"release_verdict": rel["verdict"], "release_runs": {by_ver[v]: s for v, s in rel["runs"].items()}}
        if rel["verdict"] != "broken_since":
            return out
        good, bad = by_ver[rel["last_good"]], by_ver[rel["first_broken"]]
        out.update(last_good=good, first_broken=bad,
                   symptom=rel_log[rel["first_broken"]].get("exc_type"),
                   symptom_msg=rel_log[rel["first_broken"]].get("message", ""))
        # Second pass: the same bisect over the commits between the two releases (pseudo-versions 0.0.i).
        shas = [sh(["git", "rev-parse", good + "^{commit}"], cwd=ROOT).stdout.strip()]
        shas += sh(["git", "rev-list", "--reverse", f"{good}..{bad}"], cwd=ROOT).stdout.split()
        pseudo = {f"0.0.{i}": s for i, s in enumerate(shas)}
        say(f"  commits between {good} and {bad}: {len(shas) - 1}")

        def commit_runner(v: str) -> dict:
            r = run_repro(pseudo[v], test_src, work)
            say(f"  commit  {pseudo[v][:7]}  {r['status']:<6} {r.get('exc_type') or ''}")
            return r

        com = bisect(list(pseudo), f"0.0.{len(shas) - 1}", commit_runner, confirm_runs=1)
        if com["verdict"] == "broken_since":
            sha = pseudo[com["first_broken"]]
            subj = sh(["git", "log", "-1", "--format=%s", sha], cwd=ROOT).stdout.strip()
            out.update(culprit=sha, culprit_subject=subj)
        return out


def proposal_comment(repo: str, ev: dict) -> str:
    runs = " · ".join(f"`{t}` {'pass' if s == 'lulus' else 'FAIL' if s == 'gagal' else 'n/a'}"
                      for t, s in sorted(ev["release_runs"].items(), key=lambda kv: Version(kv[0][1:])))
    c = ev["culprit"]
    data = {k: ev[k] for k in ("last_good", "first_broken", "culprit")}
    return "\n".join([
        f"**BrokenSince: broken since `{ev['first_broken']}`** (last good `{ev['last_good']}`)",
        "",
        f"I ran the repro from this issue as a pytest file in a sandbox (docker, no network) on the release tags: {runs}.",
        f"On `{ev['first_broken']}` it fails with `{ev.get('symptom') or 'AssertionError'}`. Bisecting the commits between the two "
        f"releases names the commit that broke it: https://github.com/{repo}/commit/{c} ({ev['culprit_subject']}).",
        "",
        "**Proposed action:** open a pull request that reverts that commit and adds this repro as "
        "a regression test, after the full test suite passes on the branch in the same sandbox.",
        "",
        "I have not changed anything. A maintainer can comment `/approve` to let me open the pull request, "
        "or `/reject` to close this proposal.",
        "",
        f"{MARK}{json.dumps(data)} -->",
    ])


def ensure_labels(repo: str) -> None:
    have = {l["name"] for l in gh_json(["label", "list", "--repo", repo, "--json", "name", "--limit", "100"])}
    for name, color in LABELS.items():
        if name not in have:
            sh(["gh", "label", "create", name, "--repo", repo, "--color", color])


def cmd_propose(repo: str) -> None:
    ensure_labels(repo)
    issues = gh_json(["issue", "list", "--repo", repo, "--state", "open", "--label", "bug",
                      "--json", "number,title,body,labels", "--limit", "50"])
    for it in sorted(issues, key=lambda i: i["number"]):
        labels = {l["name"] for l in it["labels"]}
        if labels & set(LABELS):
            say(f"#{it['number']}: already handled ({', '.join(sorted(labels & set(LABELS)))}), skipping")
            continue
        say(f"#{it['number']}: {it['title']}")
        test_src = repro_test(it["body"])
        if not test_src:
            say("  no ```python repro in the issue, skipping")
            continue
        ev = investigate(test_src)
        if "culprit" not in ev:
            say(f"  verdict {ev['release_verdict']}: no action to propose")
            continue
        say(f"  broken since {ev['first_broken']} (last good {ev['last_good']}), culprit {ev['culprit'][:7]} "
            f"\"{ev['culprit_subject']}\"")
        sh(["gh", "issue", "comment", str(it["number"]), "--repo", repo, "--body", proposal_comment(repo, ev)])
        sh(["gh", "issue", "edit", str(it["number"]), "--repo", repo, "--add-label", "awaiting-approval"])
        say("  proposal posted, labelled awaiting-approval; waiting for a maintainer")


# ---------- act ----------

def decision(comments: list[dict]) -> tuple[dict | None, dict | None]:
    """(proposal data, first /approve or /reject by a writer posted after the proposal)."""
    prop, verdict = None, None
    for cm in comments:
        body = cm.get("body") or ""
        if MARK in body:
            prop = json.loads(body.split(MARK, 1)[1].split(" -->", 1)[0])
            verdict = None  # only answers to the latest proposal count
            continue
        if prop and verdict is None and cm.get("author_association") in WRITERS:
            first = body.strip().split()[0].lower() if body.strip() else ""
            if first in {"/approve", "/reject"}:
                verdict = {"word": first, "user": cm["user"]["login"], "url": cm["html_url"]}
    return prop, verdict


def open_fix_pr(repo: str, number: int, title: str, body: str, prop: dict, approver: dict) -> str | None:
    test_src = repro_test(body)
    branch = f"brokensince/fix-{number}"
    with tempfile.TemporaryDirectory(prefix="bs-fix-") as tmp:
        wt = Path(tmp) / "wt"
        sh(["git", "fetch", "-q", "origin", "main"], cwd=ROOT)
        sh(["git", "worktree", "add", "-q", "-B", branch, str(wt), "origin/main"], cwd=ROOT)
        try:
            r = sh(["git", "revert", "--no-edit", prop["culprit"]], cwd=wt, check=False)
            if r.returncode:
                sh(["git", "revert", "--abort"], cwd=wt, check=False)
                say("  revert does not apply cleanly on main: no pull request")
                return None
            test_file = f"tests/test_issue_{number}.py"
            (wt / test_file).write_text(f"# Regression test for #{number}, from the repro in the issue.\n" + test_src)
            sh(["git", "add", test_file], cwd=wt)
            sh(["git", "commit", "-q", "-m", f"Add regression test for #{number}"], cwd=wt)
            head = sh(["git", "rev-parse", "HEAD"], cwd=wt).stdout.strip()
            check = export_tree(head, Path(tmp) / "check")
            res = run_pytest(check, "tests")
            summary = (res["output"].strip().splitlines() or ["?"])[-1]
            say(f"  full test suite on the branch: {res['status']} ({summary})")
            if res["status"] != "lulus":
                say("  suite does not pass: no pull request")
                return None
            sh(["git", "push", "-q", "-f", "origin", f"HEAD:refs/heads/{branch}"], cwd=wt)
        finally:
            sh(["git", "worktree", "remove", "--force", str(wt)], cwd=ROOT, check=False)
    pr_body = "\n".join([
        f"Fixes #{number}.",
        "",
        f"Approved by @{approver['user']} in {approver['url']}.",
        "",
        f"- Broken since `{prop['first_broken']}`, last good `{prop['last_good']}`.",
        f"- Reverts {prop['culprit']}, the commit the bisect named.",
        f"- Adds `tests/test_issue_{number}.py`, the repro from the issue.",
        f"- Full test suite on this branch, sandbox (docker, no network): `{summary}`.",
    ])
    url = sh(["gh", "pr", "create", "--repo", repo, "--head", branch, "--base", "main",
              "--title", f"Fix #{number}: revert {prop['culprit'][:7]} ({title})", "--body", pr_body]).stdout.strip()
    return url


def cmd_act(repo: str) -> int:
    issues = gh_json(["issue", "list", "--repo", repo, "--state", "open", "--label", "awaiting-approval",
                      "--json", "number,title,body", "--limit", "50"])
    acted = 0
    for it in sorted(issues, key=lambda i: i["number"]):
        n = it["number"]
        comments = gh_json(["api", f"repos/{repo}/issues/{n}/comments", "--paginate"])
        prop, verdict = decision(comments)
        if not prop:
            continue
        if not verdict:
            say(f"#{n}: awaiting approval, no /approve yet: nothing done")
            continue
        acted += 1
        say(f"#{n}: {verdict['word']} by @{verdict['user']}")
        if verdict["word"] == "/reject":
            sh(["gh", "issue", "edit", str(n), "--repo", repo, "--remove-label", "awaiting-approval", "--add-label", "rejected"])
            sh(["gh", "issue", "comment", str(n), "--repo", repo, "--body", "Proposal rejected. I will not change anything."])
            continue
        sh(["gh", "issue", "edit", str(n), "--repo", repo, "--remove-label", "awaiting-approval", "--add-label", "approved"])
        url = open_fix_pr(repo, n, it["title"], it["body"], prop, verdict)
        if url:
            say(f"  pull request opened: {url}")
            sh(["gh", "issue", "edit", str(n), "--repo", repo, "--add-label", "pr-opened"])
            sh(["gh", "issue", "comment", str(n), "--repo", repo, "--body",
                f"Approved by @{verdict['user']}. Pull request: {url}"])
        else:
            sh(["gh", "issue", "comment", str(n), "--repo", repo, "--body",
                "Approved, but the fix did not pass the checks, so I opened no pull request. Details are in the bot log."])
    return acted


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=["propose", "act", "watch"])
    ap.add_argument("--repo", default="aimanmalib/brokensince-sandbox")
    ap.add_argument("--every", type=int, default=10, help="watch: seconds between checks")
    ap.add_argument("--until-acted", type=int, default=0, help="watch: stop after this many decisions")
    a = ap.parse_args()
    if not DEPS.exists():
        sys.exit(f"missing {DEPS}: see README, 'Try it'")
    if a.command == "propose":
        cmd_propose(a.repo)
    elif a.command == "act":
        cmd_act(a.repo)
    else:
        done = 0
        while True:
            done += cmd_act(a.repo)
            if a.until_acted and done >= a.until_acted:
                break
            time.sleep(a.every)


if __name__ == "__main__":
    main()
