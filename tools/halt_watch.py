"""Is the studio really producing? A green tick on a run isn't enough: a story run that only leaves an unfinished draft is
green, and a workflow that dies at startup tells nobody. On 4-30 Dec 2026 both happened and it took weeks to notice.

Two checks, on results only:
  1. the newest finished film (release "film-...") is at most MAX_DAYS old;
  2. no workflow ended its last FAILS finished runs in failure.
If something is halted, ONE issue (label "halted") is opened and kept up to date without new notifications; it is closed
when everything moves again. Runs daily from .github/workflows/halt-watch.yml.

    python tools/halt_watch.py --dry-run     # print only
"""
import datetime as dt, json, os, subprocess, sys, urllib.request

REPO = os.environ.get("GITHUB_REPOSITORY", "FranklinMburu/Autonomous-content-studio")
MAX_DAYS, FAILS, WINDOW_DAYS = 3, 3, 14
BAD = {"failure", "startup_failure", "timed_out"}
LAB = ("Clips lab", "Clips recall", "Clips judge", "Clips quota", "Clips chat", "Clips gated", "Clips uncapped",
       "Clips production find")          # one-off experiments: failing is part of the work


def get(path):
    h = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GH_TOKEN"):
        h["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    return json.load(urllib.request.urlopen(urllib.request.Request(f"https://api.github.com/repos/{REPO}/{path}", headers=h), timeout=60))


def when(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def problems(releases, runs_by_workflow, now):
    out = []
    films = sorted(when(r["published_at"]) for r in releases if r["tag_name"].startswith("film-") and r.get("published_at"))
    if not films or (now - films[-1]).days >= MAX_DAYS:
        last = f"{films[-1]:%d %b}, {(now - films[-1]).days} days ago" if films else "not in the last releases"
        out.append(f"No finished Hidden Reasons film: the last one was {last}.")
    for name, runs in sorted(runs_by_workflow.items()):
        done = [r for r in runs if r.get("conclusion") in BAD | {"success"}]      # newest first; skipped/cancelled don't count
        last = done[:FAILS]
        if (not name.startswith(LAB) and len(last) == FAILS and all(r["conclusion"] in BAD for r in last)
                and (now - when(last[0]["created_at"])).days <= WINDOW_DAYS):
            out.append(f"\"{name}\" failed its last {FAILS} runs ({last[0]['conclusion']}): {last[0]['html_url']}")
    return out


def fetch():
    releases = [r for p in (1, 2) for r in get(f"releases?per_page=100&page={p}")]
    runs = {}
    for w in get("actions/workflows?per_page=100")["workflows"]:
        if w["state"] == "active":
            runs[w["name"]] = get(f"actions/workflows/{w['id']}/runs?per_page=20")["workflow_runs"]
    return releases, runs


def gh(*a):
    return subprocess.run(["gh", *a, "--repo", REPO], capture_output=True, text=True, check=True).stdout


def main():
    found = problems(*fetch(), dt.datetime.now(dt.timezone.utc))
    print("\n".join(found) or "Everything is moving.")
    if "--dry-run" in sys.argv:
        return
    n = gh("issue", "list", "--label", "halted", "--state", "open", "--json", "number", "--jq", ".[0].number // empty").strip()
    if found:
        body = ("The daily check found something that has stopped:\n\n" + "\n".join(f"- {x}" for x in found) +
                "\n\nThis list updates itself once a day, and the issue closes when everything moves again.")
        if n:
            gh("issue", "edit", n, "--body", body)
        else:
            subprocess.run(["gh", "label", "create", "halted", "--color", "B60205", "--repo", REPO], capture_output=True)
            gh("issue", "create", "--label", "halted", "--title", "Studio halted: something stopped producing", "--body", body)
    elif n:
        gh("issue", "close", n, "--comment", "Everything is moving again.")


if __name__ == "__main__":
    main()
