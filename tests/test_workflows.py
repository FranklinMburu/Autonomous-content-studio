"""Checks on the GitHub workflows and the polish tickets that run before anything reaches the schedule.

Added 6 Nov 2026 after every "Story schedule" run failed for 4 days: its "Pick the topic" step installed
requirements.txt (pycairo) without the cairo library. Nothing ran that step before the merge, so no test saw it.
Run: python tests/test_workflows.py
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
WF = ROOT / ".github" / "workflows"
FAILS = []


def check(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def jobs_of(path):
    """{job name: text of that job} without a YAML library (the runner's tests install nothing extra)."""
    text = path.read_text(encoding="utf-8")
    m = re.search(r"^jobs:\n(.*)", text, re.S | re.M)
    body = m.group(1) if m else ""
    parts = re.split(r"^  ([A-Za-z0-9_-]+):\s*$", body, flags=re.M)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def test_requirements_need_cairo():
    for wf in sorted(WF.glob("*.yml")):
        for job, text in jobs_of(wf).items():
            i = text.find("-r requirements.txt")
            if i < 0:
                continue
            check("libcairo2-dev" in text[:i], f"{wf.name}/{job}: installs the cairo library before requirements.txt")


def test_workflow_syntax():
    try:
        import yaml
    except ImportError:
        print("skip YAML parse (PyYAML not installed)")
        return
    for wf in sorted(WF.glob("*.yml")):
        try:
            d = yaml.safe_load(wf.read_text(encoding="utf-8"))
            check(isinstance(d, dict) and "jobs" in d, f"{wf.name}: valid YAML with jobs")
        except Exception as e:  # noqa: BLE001
            check(False, f"{wf.name}: YAML error {e}")


def test_schedule_slots_match():
    s = (WF / "story-schedule.yml").read_text(encoding="utf-8")
    slots = re.search(r'SLOTS="([0-9 ]+)"', s)
    check(bool(slots), "story-schedule: has the SLOTS list")
    hours = [int(h) for h in slots.group(1).split()] if slots else []
    check(len(hours) == 5, "story-schedule: 5 slots a day (agreed with Franklin)")
    head = re.search(r"Slots \(UTC\): ([0-9:, ]+)", s)
    check(bool(head) and [int(x.split(":")[0]) for x in head.group(1).split(",")] == hours,
          "story-schedule: the slot comment and the SLOTS list agree")
    check('cron: "23 * * * *"' in s, "story-schedule: wakes hourly (catches up dropped runs)")


def test_story_clock():
    c = (WF / "story-clock.yml").read_text(encoding="utf-8")
    s = (WF / "story-schedule.yml").read_text(encoding="utf-8")
    import re as _re
    sl = lambda t: _re.search(r'SLOTS="([0-9 ]+)"', t).group(1)
    check(sl(c) == sl(s), "story-clock: same slots as story-schedule")
    check("-f catchup=true" in c and "inputs.catchup" in s, "story-clock: wakes the schedule in catch-up mode (guardrails apply)")
    check("gh workflow run story-clock.yml" in c and "if: always()" in c, "story-clock: always hands over to the next run")
    check("select(.id <" in c, "story-clock: only the oldest clock keeps running")
    check("GH_REPO:" in c or "actions/checkout" in c, "story-clock: gh knows the repo (it has no checkout)")


def test_shell_scripts():
    for sh in ["tools/polish_continue.sh", "tools/commit_to_main.sh", "tools/film_produce.sh", "tools/ready_issue.sh"]:
        p = ROOT / sh
        if not p.exists():
            continue
        r = subprocess.run(["bash", "-n", str(p)], capture_output=True, text=True)
        check(r.returncode == 0, f"{sh}: bash syntax ok {r.stderr.strip()}")


def test_polish_return_triggers():
    s = (WF / "polish-return.yml").read_text(encoding="utf-8")
    for t in ["issue_comment:", "push:", "pull_request:"]:
        check(t in s, f"polish-return: listens to {t[:-1]}")
    for wf in sorted(WF.glob("*.yml")):   # 2 Dec 2026: GitHub blocks this trigger in public repos, the run never starts
        check(not re.search(r"^\s+pull_request_target:", wf.read_text(encoding="utf-8"), re.M),
              f"{wf.name}: doesn't use the blocked pull_request_target trigger")
    check("ref: main" in s, "polish-return: runs trusted code from main (never PR code)")
    check("head.repo.full_name == github.repository" in s, "polish-return: ignores pull requests from forks")
    check("repository_owner" in s, "polish-return: comments are read only from the owner")
    # 10 Nov: after a video was made, ffmpeg read jobs.tsv from stdin and the next job ran with shifted fields.
    # Run the workflow's own loop with a stand-in job that swallows stdin, plus an empty field, and check every job.
    loop = re.search(r"\n( *)made=0; fix=0; failed=0\n(.*?done < jobs\.tsv)", s, re.S)
    check(loop is not None, "polish-return: job loop found")
    if loop:
        body = "\n".join(l[len(loop.group(1)):] for l in loop.group(2).splitlines())
        body = body.replace("tools/polish_continue.sh", "fake")
        with tempfile.TemporaryDirectory() as d:
            Path(d, "jobs.tsv").write_text("1\tepisodes/x/001-a\tdraft-a\tanswers/1.txt\t-\tpr\n"
                                           "2\tepisodes/x/002-b\tdraft-b\tanswers/2.txt\tpolish/film/002-b\tpr\n"
                                           "3\tepisodes/x/003-c\tdraft-c\tanswers/3.txt\t-\towner\n")
            script = ('fake() { cat > /dev/null; echo "JOB $1|$2|$5|$6" >> seen.txt; }\n'
                      "made=0; fix=0; failed=0\n" + body + "\n")
            subprocess.run(["bash", "-c", script], cwd=d, capture_output=True, text=True)
            seen = Path(d, "seen.txt").read_text().splitlines() if Path(d, "seen.txt").exists() else []
        check(seen == ["JOB 1|episodes/x/001-a||pr", "JOB 2|episodes/x/002-b|polish/film/002-b|pr",
                       "JOB 3|episodes/x/003-c||owner"],
              f"polish-return: every job keeps its own fields even if a step reads stdin ({seen})")


def test_ticket_and_offline_check():
    """A real draft (Lister, 003) + its real polished answer must pass the offline check; a broken answer must not."""
    from studio.story import filmkit as F
    arch = ROOT / "polish" / "archive" / "draft-003-why-joseph-lister-sprayed-carbolic-acid--run10"
    final = ROOT / "episodes" / "hidden_reasons" / "003-why-joseph-lister-sprayed-carbolic-acid-"
    if not arch.exists() or not (final / "film.json").exists():
        print("skip ticket test (archive not present)")
        return
    with tempfile.TemporaryDirectory() as tmp:
        ep = Path(tmp) / "episodes" / "hidden_reasons" / final.name
        shutil.copytree(arch, ep)
        t = F.make_ticket(ep, "draft-test", 99, root=Path(tmp) / "polish" / "film")
        check((t / "PROMPT.md").read_text(encoding="utf-8").startswith("You are the polish step"), "ticket: PROMPT.md written")
        check(json.loads((t / "ticket.json").read_text())["issue"] == 99, "ticket: ticket.json links the issue")
        check(not any(p.suffix in {".wav", ".mp4"} for p in (t / "files").iterdir()), "ticket: text files only")
        script = json.loads((final / "script.json").read_text(encoding="utf-8"))
        film = json.loads((final / "film.json").read_text(encoding="utf-8"))
        (t / "answer.json").write_text(json.dumps({"script": {k: script[k] for k in ("title", "beats", "key_words", "claims") if k in script},
                                                   "film": film}), encoding="utf-8")
        probs = F.check_answer(t, log=lambda *a: None)
        check(not [p for p in probs if not p.startswith("script:")], f"check-answer: the real polished Lister film passes the film checks {probs[:3]}")
        (t / "answer.json").write_text('{"script": {"title": "x"}}', encoding="utf-8")
        check(bool(F.check_answer(t, log=lambda *a: None)), "check-answer: a broken answer is refused")
        tm = F.estimate_timing(script)
        check(len(tm["words"]) == sum(len(l.split()) for b in script["beats"] for l in b["lines"]),
              "estimate_timing: one entry per spoken word")


def test_issue_body_fits_github():
    """12-18 Dec 2026: four drafts were lost because the issue text was over GitHub's 65,536 characters."""
    from studio.story import filmkit as F
    real = F.polish_prompt
    try:
        with tempfile.TemporaryDirectory() as d:
            ep = Path(d) / "046-long"; ep.mkdir()
            (ep / "script.json").write_text('{"title": "Long"}', encoding="utf-8")
            for retry in (False, True):
                F.polish_prompt = lambda *a, **k: "x" * 90000
                b = F.issue_body(ep, "draft-046-long-run1", problems=["p"] if retry else None, retry=retry)
                check(len(b) < 65536 and "polish/film/046-long/PROMPT.md" in b and b.startswith("<!-- polish: episode="),
                      f"issue_body: a too-long prompt becomes a link to the ticket (retry={retry})")
                F.polish_prompt = lambda *a, **k: "short prompt"
                b = F.issue_body(ep, "draft-046-long-run1", problems=["p"] if retry else None, retry=retry)
                check("short prompt" in b and "PROMPT.md" not in b, f"issue_body: a normal prompt stays in the box (retry={retry})")
    finally:
        F.polish_prompt = real


def test_fixing_a_polish_pr_causes_no_conflict():
    """25 Dec 2026: an answer that needs fixes must not land on main, or the PR's corrected answer conflicts with it
    and GitHub never re-checks the pull request. An accepted answer must land on main (the PR is closed, not merged)."""
    sh = (ROOT / "tools" / "polish_continue.sh").read_text(encoding="utf-8")
    fn = sh[sh.index("save_ticket() {"):sh.index("\n}\n", sh.index("save_ticket() {")) + 3]
    ident = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    for who, status, on_main in [("pull request #7 by x", "needs-fix", False), ("pull request #7 by x", "accepted", True),
                                 ("the owner's pasted answer", "needs-fix", True)]:
        with tempfile.TemporaryDirectory() as d:
            env = {**os.environ, **ident, "GH_TOKEN": "t", "GITHUB_REPOSITORY": "o/r", "GIT_CONFIG_COUNT": "1",
                   "GIT_CONFIG_KEY_0": f"url.{d}/bare.insteadOf",
                   "GIT_CONFIG_VALUE_0": "https://x-access-token:t@github.com/o/r.git",
                   "WHO": who, "TICKET": "polish/film/001-a", "NAME": "001-a", "REPLY": f"{d}/v1.json", "STATUS": status}
            script = f"""set -e
            git init -q -b main {d}/w; cd {d}/w; mkdir -p polish/film/001-a; echo '{{}}' > polish/film/001-a/ticket.json
            git add -A; git commit -qm base; git clone -q --bare {d}/w {d}/bare; git remote add origin {d}/bare
            echo v1 > {d}/v1.json; echo r > {d}/result.md
            git checkout -q -b pr; echo v2 > polish/film/001-a/answer.json; git add -A; git commit -qm v2
            """ + "\n" + fn + f"""
            save_ticket "$STATUS" {d}/result.md
            git fetch -q {d}/bare main:main-now
            git cat-file -e main-now:polish/film/001-a/answer.json 2>/dev/null && echo ONMAIN=yes || echo ONMAIN=no
            git merge -q main-now >/dev/null 2>&1 && echo MERGE=clean || echo MERGE=conflict"""
            out = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True)
            check(("ONMAIN=yes" in out.stdout) == on_main and "ONMAIN=" in out.stdout
                  and (status != "needs-fix" or on_main or "MERGE=clean" in out.stdout),
                  f"polish_continue: {status} by {who!r}: answer on main = {on_main} {out.stderr[-200:]}")


def test_halt_watch():
    import datetime as dt
    from tools import halt_watch as H
    now = dt.datetime(2026, 12, 30, tzinfo=dt.timezone.utc)
    film = lambda d: [{"tag_name": "film-001-a-run1", "published_at": d}, {"tag_name": "draft-002-b-run2", "published_at": "2026-12-30T00:00:00Z"}]
    run = lambda *c: [{"conclusion": x, "created_at": "2026-12-29T00:00:00Z", "html_url": "u"} for x in c]
    p = lambda f, r: H.problems(film(f), {"Polish return": r}, now)
    ok, old = "2026-12-29T00:00:00Z", "2026-12-18T00:00:00Z"
    check(not p(ok, run("success", "failure", "failure")), "halt watch: quiet when films come out and the last run worked")
    check(len(p(old, run("success"))) == 1, "halt watch: a new draft doesn't hide that films stopped")
    check(len(p(ok, run("startup_failure", "skipped", "startup_failure", "startup_failure"))) == 1, "halt watch: sees runs that die at startup")
    check(not p(ok, run("failure", "failure", "success")), "halt watch: two failures are not an alert yet")


def test_accents_in_titles():
    from studio.paths import slugify
    check(slugify("Why Kekulé's Snake Dream") == "why-kekule-s-snake-dream" and slugify("Кто") == "video",
          "slugify: accents become plain letters (28 Dec: a ticket the pipeline refused)")


def test_no_retired_models():
    """Models whose free endpoint is gone must not come back into the lists the films depend on."""
    cfg = json.loads((ROOT / "pipeline" / "config.json").read_text(encoding="utf-8"))
    for k in ("draft_models", "story_script_models", "story_storyboard_models"):
        check(len(set(cfg[k])) >= 3 and not [m for m in cfg[k] if "deepseek-v4.1-flash" in m or "minimax-m3.1" in m],
              f"config {k}: at least 3 models, none of them retired or silent")


def test_open_tickets_are_well_formed():
    for tj in (ROOT / "polish" / "film").glob("*/ticket.json"):
        t = json.loads(tj.read_text(encoding="utf-8"))
        ok = re.fullmatch(r"episodes/[a-z0-9_]+/[0-9]{3}-[a-z0-9-]+", t.get("episode", "")) and t.get("draft") and t.get("issue")
        check(bool(ok), f"{tj.parent.name}: ticket.json has episode, draft and issue")
        check((tj.parent / "PROMPT.md").exists() and (tj.parent / "files" / "script.json").exists(),
              f"{tj.parent.name}: PROMPT.md and files/script.json present")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print(f"\n{len(FAILS)} failure(s)" if FAILS else "\nall workflow checks pass")
    sys.exit(1 if FAILS else 0)
