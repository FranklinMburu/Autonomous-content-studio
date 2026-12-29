"""29 Dec 2026 (Clipping Lab #6): run production's find steps from .github/workflows/clips-stream.yml AS WRITTEN on a saved
Twitch stream, zero AI, and score them against that stream's fan-clip key.

Arms (media downloaded once): "chat" = the steps as written (Twitch chat now downloaded); "nochat" = the same steps with
the chat file removed (what production Twitch got before 29 Dec). Each arm runs the real recall.py --cands-out and the
real find.py pick with an EMPTY judge (a quota-out day; normal days are measured by the pool reach only). Also a
forced bad VOD id through the chat step: it must fail soft.

  python lab/clips/prod_find_check.py --key <saved twitch.json> --name drlupo [--work w]
"""
import argparse, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

import yaml

WF = Path(".github/workflows/clips-stream.yml")


def steps():
    job = yaml.safe_load(WF.read_text())["jobs"]["find"]["steps"]
    return {s["name"]: s.get("run", "") for s in job if "name" in s}


def bash(script, env=None, timeout=3600):
    s0 = time.time()
    # a file, as Actions runs a step (with -c the script text would be on the command line and pgrep would match it)
    Path("f").mkdir(exist_ok=True); sf = Path("f/_step.sh"); sf.write_text(script)
    p = subprocess.run(["bash", "-e", "-o", "pipefail", str(sf)], env={**os.environ, **(env or {})},
                       capture_output=True, text=True, timeout=timeout)
    out = (p.stdout + p.stderr)[-3000:]
    return p.returncode, out, round(time.time() - s0)


def strict(key, picks, k=10):
    return sum(1 for c in key if any(c["offset"] - 10 <= p <= c["offset"] + (c.get("duration") or 30) + 10 for p in picks[:k]))


def reach(key, pool, w=75):
    return sum(1 for c in key if any(c["offset"] - w <= t <= c["offset"] + (c.get("duration") or 30) + w for t in pool))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", required=True); ap.add_argument("--name", required=True); ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--saved-chat", help="diagnostic arm: the chat saved by the original lab run, in place of today's download")
    a = ap.parse_args()
    K = json.loads(Path(a.key).read_text())
    key = [c for c in K["key"] if c.get("views")]
    S = steps()
    cand = S["Candidates (every signal family) and the AI judge (watches and hears each one)"]
    # the step as written, cut before the judge call: the empty judge stands for a quota-out day
    pre = cand.split("s0=$(date +%s)")[0]
    pick = next(l for l in cand.splitlines() if "find.py pick" in l)
    job = {"platform": "twitch", "url": K["vod"]["url"], "streamer": a.name, "lane": "SC", "top": a.top, "slug": a.name}
    Path("lab/clips/stream_job.json").write_text(json.dumps(job))
    Path("f").mkdir(exist_ok=True)
    res = {"name": a.name, "key": len(key)}
    for nm in ("Which stream", "Chat replay (in the background while the media downloads)", "Media (160p with sound, whole stream) and audio"):
        rc, out, sec = bash(S[nm])
        print(f"== {nm}: exit {rc}, {sec} s\n{out[-800:]}")
        if rc:
            sys.exit(f"PRODCHECK {a.name} VOID: step '{nm}' failed")
    arms = {}
    def stats(p):
        if not Path(p).exists():
            return None
        d = json.loads(Path(p).read_text()); c = d if isinstance(d, list) else d.get("comments", [])
        ts = sorted(float(m.get("content_offset_seconds", m.get("time_in_seconds", 0))) for m in c)
        return {"msgs": len(ts), "first": ts[0] if ts else None, "last": ts[-1] if ts else None}
    res["chat_today"], res["chat_saved"] = stats("f/chat.json"), (stats(a.saved_chat) if a.saved_chat else None)
    print("CHATSTATS", res["chat_today"], res["chat_saved"])
    for arm in ("chat", "savedchat", "nochat"):
        if arm == "savedchat":
            if not a.saved_chat:
                continue
            Path("f/chat.json").rename("f/chat.json.today"); shutil.copy(a.saved_chat, "f/chat.json")
        if arm == "nochat":
            for f in ("f/chat.json", "f/chat_twitch.json"):
                Path(f).exists() and Path(f).rename(f + ".off")
        t0 = time.time()
        rc, out, sec = bash(pre + "\necho '{\"judged\": []}' > f/judged.json\n" + pick)
        print(f"== arm {arm}: exit {rc}, {sec} s\n{out[-1500:]}")
        if rc:
            arms[arm] = {"error": out[-300:]}
            continue
        cands = json.loads(Path("f/cands.json").read_text())
        moms = json.loads(Path("f/moments.json").read_text())
        by = sorted({c.get("by") for c in cands})
        arms[arm] = {"strict10": strict(key, [m["t"] for m in moms]), "moments": len(moms), "pool": len(cands),
                     "pool_reach75": reach(key, [c["t"] for c in cands]), "by": by, "sec": sec,
                     "chat_msgs": (re.findall(r"chat messages (\d+)", out) or [None])[0]}
        shutil.copy("f/moments.json", f"f/moments_{arm}.json"); shutil.copy("f/cands.json", f"f/cands_{arm}.json")
    res["arms"] = arms
    log = Path("f/chat.log").read_text() if Path("f/chat.log").exists() else ""
    res["chat_time"] = (re.findall(r"twitch chat exit \d+ after (\d+) s", log) or [None])[0]
    # forced bad VOD id: the chat step must not fail the run, and no chat file may appear
    st = json.loads(Path("f/stream.json").read_text()); st["vod"]["id"] = "1"
    Path("f/stream.json").write_text(json.dumps(st))
    for f in ("f/chat.json", "f/chat.log"):
        Path(f).unlink(missing_ok=True)
    rc1, out1, _ = bash(S["Chat replay (in the background while the media downloads)"])
    wait = pre.split("A=")[0]
    rc2, out2, sec2 = bash(wait)
    res["bad_id"] = {"chat_step_exit": rc1, "wait_exit": rc2, "wait_sec": sec2, "chat_file": Path("f/chat.json").exists(),
                     "log": (Path("f/chat.log").read_text()[-300:] if Path("f/chat.log").exists() else "")}
    print("PRODCHECK", json.dumps(res))
    Path(f"f/prodcheck_{a.name}.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
