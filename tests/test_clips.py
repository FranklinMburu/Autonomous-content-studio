"""Clipping engine checks. Offline: no keys, no network, no models. Needs ffmpeg (and tesseract for the caption
OCR check; that one check is skipped where tesseract is missing).
Run: python tests/test_clips.py
"""
import hashlib, json, re, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from studio.clips import edit as E, gates as G, moments as MO, signals as SG, sources as S  # noqa: E402
from studio.clips.__main__ import bar, find, make_one  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


SENTENCES = ["okay so this is a normal part of the stream", "nothing much happening here at all",
             "we just keep playing and talking", "alright chat here we go one more time",
             "forty minutes on this level and I never beat it", "no no no are you serious?",
             "I pressed it! I pressed the button!", "okay that was painful", "let's keep going chat",
             "another quiet moment in the stream"]


def fixture(d, dur=120, burst=60):
    """A tiny 'stream': grey test picture, quiet tone, one loud burst at `burst` s with reaction words and a chat spike,
    plus a decoy chat spike of bot commands at 25 s that must NOT be picked."""
    d.mkdir(parents=True, exist_ok=True)
    vol = f"if(between(t,{burst},{burst + 4}),0.8,0.08)"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=30:duration={dur}",
                    "-f", "lavfi", "-i", f"sine=frequency=220:sample_rate=48000:duration={dur}",
                    "-af", f"volume='{vol}':eval=frame", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                    "-shortest", str(d / "stream.mp4")], check=True)
    words, t = [], 2.0
    i = 0
    while t < dur - 6:
        s = SENTENCES[i % len(SENTENCES)]
        if abs(t - (burst - 7)) < 4:      # put the setup + reaction right before/at the burst
            s = SENTENCES[4]
        if burst - 0.5 <= t < burst + 3:
            s = SENTENCES[5] if t < burst + 1.5 else SENTENCES[6]
        for w in s.split():
            words.append({"w": w, "start": round(t, 3), "end": round(t + 0.32, 3)})
            t += 0.36
        t += 1.4 if abs(t - burst) > 10 else 0.3
        i += 1
    (d / "words.json").write_text(json.dumps({"words": words}))
    chat = [{"content_offset_seconds": k * 0.7, "commenter": {"display_name": "a"}, "message": {"body": "hi chat"}}
            for k in range(int(dur / 0.7))]
    chat += [{"content_offset_seconds": burst + 4 + k * 0.1, "commenter": {"display_name": "b"}, "message": {"body": "KEKW"}}
             for k in range(80)]
    chat += [{"content_offset_seconds": 25 + k * 0.1, "commenter": {"display_name": "c"}, "message": {"body": "!enter"}}
             for k in range(120)]
    (d / "chat.json").write_text(json.dumps({"comments": chat}))
    (d / "rights.json").write_text(json.dumps({"source": "own", "owner": "test", "title": "test stream"}))
    return d


def test_rights_are_required():
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "stream.mp4").write_bytes(b"x")
        try:
            S.load(d)
            check(False, "a stream without rights.json is refused")
        except S.RightsError:
            check(True, "a stream without rights.json is refused")
        (d / "rights.json").write_text(json.dumps({"source": "found it on youtube"}))
        try:
            S.load(d)
            check(False, "an unknown rights kind is refused")
        except S.RightsError:
            check(True, "an unknown rights kind is refused")
        (d / "rights.json").write_text(json.dumps({"source": "program", "program": "X clipping"}))
        try:
            S.load(d)
            check(False, "a clipping program without its terms link is refused")
        except S.RightsError:
            check(True, "a clipping program without its terms link is refused")


def test_chat_formats():
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "chat.json").write_text(json.dumps([{"time_in_seconds": 3.5, "author": {"name": "x"}, "message": "W"}]))
        check(S.chat(d) == [(3.5, "x", "W")], "chat-downloader format read")
        (d / "chat.json").write_text(json.dumps({"messages": [{"offset_s": 2, "sender": "k", "content": "L"}]}))
        check(S.chat(d) == [(2.0, "k", "L")], "Kick export format read")
        (d / "chat.json").write_text(json.dumps({"comments": [{"content_offset_seconds": 1, "commenter": {"display_name": "t"},
                                                               "message": {"body": "KEKW"}}]}))
        check(S.chat(d) == [(1.0, "t", "KEKW")], "TwitchDownloader format read")


def test_chat_lag_is_estimated():
    import numpy as np
    a = np.zeros(600)
    c = np.ones(600)
    for p in (100, 250, 400, 520):
        a[p] = 12
        c[p + 7: p + 20] = np.linspace(8, 20, 13)   # chat keeps growing after the onset: the onset is what counts
    lag, corr = SG.estimate_lag(c, a)
    check(lag in (7, 8, 9), f"chat lag found from the data (got {lag} s, corr {corr:.2f})")


def test_utterances_and_window():
    words = [{"w": w, "start": i * 0.4, "end": i * 0.4 + 0.3} for i, w in enumerate("one two three. four five six".split())]
    u = MO.utterances(words)
    check(len(u) == 2 and u[1]["text"] == "four five six", "utterances split at sentence ends")


def test_edit_never_cuts_the_payoff():
    words = [{"w": "a", "start": 0.0, "end": 0.3}, {"w": "b", "start": 3.0, "end": 3.3},
             {"w": "c", "start": 10.0, "end": 10.3}, {"w": "d", "start": 12.5, "end": 12.8}]
    segs = E.edit_list(words, 0.0, 13.0, 11.0, {"max_pause_s": 0.6})
    check(len(segs) == 2 and segs[0][1] < 3.0 and any(s[0] <= 10.0 and s[1] >= 12.8 for s in segs),
          f"dead air is cut, but never the 3 s around the payoff {segs}")


def test_end_to_end():
    b = bar()
    with tempfile.TemporaryDirectory() as tmp:
        st = fixture(Path(tmp) / "s")
        out = Path(tmp) / "out"
        dirs, src = find(st, 1, out, log=lambda *a: None, ask=None)
        cands = json.loads((out / "candidates.json").read_text())["candidates"]
        top = cands[0]
        check(55 <= top["peak"] <= 68, f"the moment finder picks the real burst, not the bot spam (peak {top['peak']} s)")
        check(not any(20 <= c["peak"] <= 32 and c["score"] >= top["score"] for c in cands), "the !enter spam does not win")
        clip = json.loads((dirs[0] / "clip.json").read_text())
        check(clip["captions"] and all(1 <= len(c["words"]) <= b["captions"]["max_words"] for c in clip["captions"]),
              "captions are chunks of 1-3 words")
        ok, nbad = G.captions_in_sync(clip, src["words"])
        check(ok, f"every caption word is where it is spoken ({nbad} out of sync)")
        check(clip["hook"]["text"] != "" and all(w in " ".join(x["w"] for x in src["words"]).upper().replace(",", "")
                                                 for w in re.sub(r"\.\.\.$", "", clip["hook"]["text"]).replace("40", "FORTY").split()),
              f"the heuristic hook only uses words from the transcript ({clip['hook']['text']!r})")
        check(clip["source"]["rights"]["source"] == "own" and "Our own stream" in clip["description"], "rights travel into the description")
        rep = make_one(dirs[0], src["words"], b, log=lambda *a: None)
        m = rep["measures"]
        check(1080 == m["w"] and 1920 == m["h"], "output is 1080x1920")
        check(abs(m["lufs"] - (-14)) <= 1.0, f"loudness normalised to -14 LUFS (got {m['lufs']})")
        check(rep["gates"]["rights_recorded"] and rep["gates"]["subject_in_frame"] and rep["gates"]["text_outside_ui_zones"],
              "rights, framing and UI-zone gates pass")
        # determinism: same clip.json -> the same frames
        from studio.clips.render import render
        v2 = render(clip, dirs[0] / "again.mp4", log=lambda *a: None)

        def frames_hash(v):
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(v), "-vf", "fps=2,scale=108:192", "-f", "rawvideo", "-"],
                                 capture_output=True).stdout
            return hashlib.md5(raw).hexdigest()
        check(frames_hash(dirs[0] / "video.mp4") == frames_hash(v2), "same clip.json -> the same frames")


def test_isolated():
    hits = [str(p.relative_to(ROOT)) for p in list((ROOT / "studio").rglob("*.py")) + list((ROOT / ".github" / "workflows").glob("*.yml"))
            if ("studio.clips" in p.read_text(encoding="utf-8", errors="ignore") or "studio/clips" in p.read_text(encoding="utf-8", errors="ignore"))]
    engine_wf = lambda h: h.startswith(".github/workflows/") and (h.endswith("make-clips.yml") or "/clips-" in h)  # noqa: E731  the engine's own workflows
    # the Studio app's two control workflows use only the board module (studio.clips.board) on purpose (13 Nov 2026)
    app_wf = {".github/workflows/studio-action.yml", ".github/workflows/site-feed.yml", ".github/workflows/tech-radar.yml"}
    hits = [h for h in hits if not h.startswith("studio/clips/") and h != ".github/workflows/pipeline-tests.yml" and not engine_wf(h) and h not in app_wf]
    check(hits == [], f"nothing outside the clipping engine uses it {hits}")
    for p in (ROOT / "studio" / "clips").glob("*.py"):
        txt = p.read_text(encoding="utf-8")
        if p.name == "upload.py":  # the one shared YouTube client lives once (PR #159, 30 Nov 2026); nothing else from pipeline
            txt = txt.replace("from studio.pipeline.youtube import", "")
        bad = [m for m in ("studio.story", "from ..story", "studio.motion", "from ..motion", "studio.pipeline", "from ..pipeline")
               if m in txt]
        check(not bad, f"{p.name} imports no other engine {bad}")
    wf = (ROOT / ".github" / "workflows" / "make-clips.yml").read_text()
    check("group: make-clips" in wf and "workflow_dispatch" in wf and "schedule:" not in wf,
          "own workflow: manual only, own concurrency group")
    check("review-clips" in wf and "--prerelease" in wf, "a failed gate becomes a REVIEW pre-release + a review-clips issue")


def test_dataset_offline():
    """The winners/baseline collector with a fake API: labels within each channel, statistics with CIs."""
    from datetime import datetime, timezone, timedelta
    from studio.clips import dataset as D
    now = datetime(2026, 11, 12, tzinfo=timezone.utc)
    vids = [{"id": f"v{i}", "snippet": {"title": ("NO WAY he did this \U0001F631 #shorts" if i % 2 else "stream clip part " + str(i)),
                                        "publishedAt": (now - timedelta(days=10 + i)).isoformat().replace("+00:00", "Z")},
             "statistics": {"viewCount": str((100000 if i % 2 else 5000) + i)}, "contentDetails": {"duration": "PT35S"}}
            for i in range(20)]

    def get(path, **p):
        if path == "channels":
            return {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}, "snippet": {"title": "ch"}, "statistics": {}}]}
        if path == "playlistItems":
            return {"items": [{"contentDetails": {"videoId": v["id"], "videoPublishedAt": v["snippet"]["publishedAt"]}} for v in vids]}
        return {"items": [v for v in vids if v["id"] in p["id"].split(",")]}
    rows = D.collect(["UCx"], days=90, now=now, get=get)
    win = [r for r in rows if r["group"] == "winner"]
    check(len(rows) == 20 and len(win) == 5 and all(r["t_has_emoji"] for r in win), "collector labels the top quartile per channel")
    st = {x["feature"]: x for x in D.stats(rows)}
    check(st["t_has_emoji"]["cliffs_delta"] == 1.0 and st["t_has_emoji"]["vpd_ratio"] and st["t_has_emoji"]["vpd_ratio"] > 10,
          f"stats find the separating feature with an effect size and a CI {st['t_has_emoji']}")
    check(D.iso_seconds("PT1M5S") == 65 and D.iso_seconds("PT45S") == 45, "ISO 8601 durations read")


def test_bar_cites_evidence():
    b = bar()
    for k, v in b.items():
        if isinstance(v, dict) and k not in ("rubric",):
            check("_why" in v, f"bar.json '{k}' says why (cites the research)")
    check(abs(sum(v["weight"] for v in b["rubric"].values()) - 1.0) < 1e-6, "rubric weights sum to 1")


def test_pool_fills_the_largest_gaps():
    # 6 Dec 2026 (Clipping Lab): the judge's pool keeps the signal picks and fills the rest at the largest gaps
    import importlib.util
    spec = importlib.util.spec_from_file_location("recall", Path(__file__).resolve().parents[1] / "lab/clips/recall.py")
    r = importlib.util.module_from_spec(spec); spec.loader.exec_module(r)
    pts = r.fill_gaps([100, 110, 120], 8, 1000)
    check(len(pts) == 8 and {100, 110, 120} <= set(pts), "gap fill keeps the signal picks and reaches the pool size")
    check(max(b - a for a, b in zip([0] + pts, pts + [1000])) <= 220, "gap fill leaves no gap wider than 220 s here")
    check(r.fill_gaps([], 0, 1000) == [], "an empty pool stays empty")


def test_pool_is_an_even_grid():
    # 11 Dec 2026 (Clipping Lab): the judge's pool is an evenly spaced grid; the signals only set its size
    import importlib.util
    spec = importlib.util.spec_from_file_location("recall", Path(__file__).resolve().parents[1] / "lab/clips/recall.py")
    r = importlib.util.module_from_spec(spec); spec.loader.exec_module(r)
    check(r.POOL_FILL == 0, "the pool's default is the even grid")
    g = r.even_grid(10, 1000)
    check(g == [50, 150, 250, 350, 450, 550, 650, 750, 850, 950], "even grid: one point in the middle of each slice")
    check(r.even_grid(0, 1000) == [], "an empty grid stays empty")


def test_chat_rank_orders_the_pool_by_burst():
    # 14 Dec 2026 (Clipping Lab): the grid pool ranked by its busiest 10 s of chat; picks are deduplicated
    import importlib.util
    spec = importlib.util.spec_from_file_location("recall", Path(__file__).resolve().parents[1] / "lab/clips/recall.py")
    r = importlib.util.module_from_spec(spec); spec.loader.exec_module(r)
    ts = sorted([float(500 + i * 0.1) for i in range(50)] + [float(800 + i) for i in range(5)])
    ranked = r.chat_rank([100, 450, 520, 800, 1200], ts)
    check(ranked[0][1] == 50 and abs(ranked[0][0] - (502.5 - r.CHAT_LAG)) <= 1, "the biggest burst ranks first, pick = burst median - lag")
    check(len([x for x in ranked if abs(x[0] - ranked[0][0]) < 30]) == 1, "two grid points sharing one burst give one pick")
    check(ranked[-1][1] == 0, "a point with no chat ranks last")
    o = r.chat_rank([100, 450, 800], ts, order=[800, 100, 450])
    check([x[2] for x in o] == [800, 100, 450], "a given order (the random control) is kept")


def test_chat_rank_ties_are_deterministic():
    # 19 Dec 2026 (Clipping Lab): equal 10 s bursts are ordered by the busier 30 s around them, never by a coin flip
    from lab.clips import recall as r
    blip = [float(300 + i * 0.5) for i in range(20)]                         # 20 msgs in 10 s, nothing around
    long = [float(900 + i * 0.5) for i in range(20)] + [float(888 + i) for i in range(10)]   # same 20, plus a build-up
    ts = sorted(blip + long)
    a = r.chat_rank([300, 900], ts)
    check(a[0][2] == 900 and a == r.chat_rank([300, 900], ts), "a tie goes to the sustained reaction, the same every time")
    check({tuple(x[2] for x in r.chat_rank([300, 900], ts, seed=s)) for s in range(20)} == {(300, 900), (900, 300)},
          "the old seeded shuffle (diagnostic) still flips ties")


def test_chat_saturation_gate():
    from lab.clips import recall as r
    n = 3000
    flat = sorted(float(s + i / 13) for s in range(0, n, 1) for i in range(13))     # 13 msg/s everywhere (Kai's ceiling)
    check(r.chat_saturation(flat, n)[0], "a flat ceiling of chat is saturated")
    quiet = sorted([float(t) for t in range(0, n, 5)] + [float(1500 + i * 0.2) for i in range(50)])   # quiet + one spike
    sat, med, p95, mx, nw = r.chat_saturation(quiet, n)
    check(not sat and mx >= 50 and med < 0.6, "quiet chat with one spike is not saturated")
    check(r.chat_saturation([], n)[0], "no chat counts as saturated (fall back to today's ranking)")

# --- An unreviewed Short still ships (24 Dec 2026) -------------------------------------------------------------------
# 17 Dec (run 49987611843): the reviewer timed out on Lacy Short 3, its scores were None, `f"{v:g}"` crashed the
# publish step, and Franklin got 0 of 3 Shorts. These are that run's three post.json files, rebuilt from its log
# (Shorts 1-2 as printed there; Short 3 exactly as lab/clips/shorts.py writes an unreviewed Short).
SCORE_KEYS = ["moment", "hook", "title", "framing", "captions", "audio", "pacing", "ending", "originality", "overall"]


def _post(i, title, scores, checks, dur, fix):
    reviewed = scores is not None
    sc = dict(zip(SCORE_KEYS, scores)) if reviewed else {k: None for k in SCORE_KEYS}
    band = ("250K+" if sc["overall"] >= 9 else "50K-250K" if sc["overall"] >= 8 else "10K-50K" if sc["overall"] >= 6.5
            else "under 10K") if reviewed else ""
    return {"id": f"SC-20261217-0{i}", "title": title, "hook": title, "description": title, "hashtags": ["lacy"],
            "duration_s": dur, "layout": "band" if i < 3 else "speaker", "gates_failed": [], "checks": [],
            "checks_passed": checks, "scores": sc, "reviewed": reviewed, "fix": fix, "predicted_views": band,
            "viewer": {"score": None, "passed": "", "failed": [], "angle": "", "answers": {}}, "angle": "",
            "before_you_post": "Rights NOT verified." + ("" if reviewed else " NOT REVIEWED by the AI (its free quota ran out): judge it yourself."),
            "source": {"vod": "https://www.twitch.tv/videos/0", "start": 23350.4, "peak": 23365.0, "end": 23371.0}}


LACY_17DEC = [
    _post(1, "The moment Lacy saw Lucia in GTA 6 😳🔥", [4, 2, 6, 5, 6, 5, 3, 4, 2, 4], "3/7", 23.4,
          "Start the clip at second 12 right before Lucia appears so the screaming reaction hits immediately."),
    _post(2, "No way Lacy got CAUGHT doing this in GTA 😳😭", [3, 3, 2, 5, 6, 4, 3, 3, 2, 3], "2/7", 20.5,
          "Feature an actual confrontation where another player catches and calls him out."),
    _post(3, "No way Lacy was SHOCKED by GTA 6 😳😭", None, "0/7", 20.5, ""),
]


def heredocs(workflow_text, step):
    """The python heredoc(s) of one named step of a workflow, dedented, in order."""
    body = workflow_text.split(f"- name: {step}", 1)[1].split("\n      - ", 1)[0]
    out = []
    for m in re.finditer(r"<<'PY'\n(.*?)\n\s*PY\n", body, re.S):
        lines = m.group(1).split("\n")
        ind = min(len(l) - len(l.lstrip()) for l in lines if l.strip())
        out.append("\n".join(l[ind:] for l in lines))
    return out


def replay(workflow_text, posts, job_cfg, root=ROOT):
    """Run a workflow's publish + board-card python on saved posts, offline: `python -m studio.clips.board` is faked
    and only logged. Returns (ok, stdout+stderr, number of board cards, posts.json written)."""
    import os
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for p in posts:
            (td / "shorts" / p["id"]).mkdir(parents=True)
            (td / "shorts" / p["id"] / "post.json").write_text(json.dumps(p, ensure_ascii=False))
        for rel in ("lab/clips/clips_shorts.json", "f/shorts_job.json"):
            (td / rel).parent.mkdir(parents=True, exist_ok=True)
            (td / rel).write_text(json.dumps(job_cfg))
        fake = td / "bin"; fake.mkdir()
        (fake / "python").write_text(f"#!/bin/sh\necho \"$@\" >> {td}/cards.log\n"); (fake / "python").chmod(0o755)
        env = {k: v for k, v in os.environ.items() if k not in ("NOTION_TOKEN", "GH_TOKEN", "GITHUB_TOKEN")}  # never a real card
        env.update(PYTHONPATH=str(root), PATH=f"{fake}:{os.environ['PATH']}", GITHUB_RUN_ID="49987611843",
                   TAG="shorts-replay", GITHUB_REPOSITORY="FranklinMburu/Autonomous-content-studio")
        log, ok = "", True
        for step in ("Publish for review (GitHub pre-release, not YouTube)", "Cards on the Studio Board (Review)"):
            for code in heredocs(workflow_text, step):
                r = subprocess.run([sys.executable, "-"], input=code, text=True, capture_output=True, cwd=td, env=env)
                log += r.stdout + r.stderr
                ok = ok and r.returncode == 0
            if not ok:
                break
        cards = (td / "cards.log").read_text().count(" add ") if (td / "cards.log").exists() else 0
        pj = json.loads((td / "shorts/posts.json").read_text()) if (td / "shorts/posts.json").exists() else []
        return ok, log, cards, pj


def test_unreviewed_short_still_ships():
    from studio.clips.fmt import score, scores_line
    check(score(None) == "n/a" and score(8.0) == "8" and score(7.5, ".1f") == "7.5" and score(0.0) == "0",
          "score() prints n/a for a missing score and the old :g text otherwise")
    check(scores_line({"hook": 2.0, "overall": None}, ", ") == "hook 2, overall n/a", "scores_line() survives None")
    cfg = {"streamer": "Lacy", "lane": "SC", "page": "https://www.twitch.tv/videos/0", "tag": "lacy"}
    for wf in ("clips-shorts.yml", "clips-stream.yml"):
        ok, log, cards, pj = replay((ROOT / ".github/workflows" / wf).read_text(), LACY_17DEC, cfg)
        check(ok and cards == 3 and len(pj) == 3, f"{wf}: the 17 Dec run (Short 3 unreviewed) publishes 3/3 Shorts and 3 cards"
              + ("" if ok else f" | {log[-300:]}"))
        check("SC-20261217-03  overall n/a" in log, f"{wf}: the unreviewed Short is listed as n/a, not 0")
    raw = re.compile(r"""(\bv:g\}|\[['"]\w+['"]\]:g\}|\[['"]overall['"]\] or 0:\.1f\})""")
    for f in [*(ROOT / ".github/workflows").glob("clips-*.yml"), *(ROOT / "lab/clips").glob("*.py"), *(ROOT / "studio/clips").glob("*.py")]:
        hits = [i + 1 for i, l in enumerate(f.read_text().splitlines()) if raw.search(l)]
        check(not hits, f"{f.name}: no raw score format that crashes on None {hits or ''}")


def test_quota_out_still_picks():
    """27 Dec: a day when the judge gets no answer at all (every model out of quota) used to choose 0 moments."""
    import argparse
    sys.path.insert(0, str(ROOT / "lab" / "clips"))
    import find as F
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "judged.json").write_text(json.dumps({"model": "x", "judged": []}))
        (tmp / "cands.json").write_text(json.dumps([{"t": t} for t in (900, 120, 4000, 130, 2500)]))
        a = argparse.Namespace(judged=str(tmp / "judged.json"), cands=str(tmp / "cands.json"), out=str(tmp / "m.json"),
                               top=3, gap=60, min_score=0, fill_pct=25)
        F.pick(a)
        ms = json.loads((tmp / "m.json").read_text())
        check([m["t"] for m in ms] == [900, 120, 4000] and all(m.get("unjudged") for m in ms),
              f"judge answered nothing: the signals' candidates are kept in their order, tagged unjudged ({[m['t'] for m in ms]})")


def test_quota_out_follows_rank():
    """28 Dec: the cands file is an even grid in time order; an empty judge must follow the quota-out rank, not the file."""
    import argparse
    import numpy as np
    from lab.clips import recall as r
    sys.path.insert(0, str(ROOT / "lab" / "clips"))
    import find as F
    grid = r.even_grid(20, 3000)                                   # 75, 225, ..., 2925 (windows touch)
    # chat: a quiet stream with big bursts near 2100 and 1200 (2100 bigger)
    ts = sorted([float(t) for t in range(0, 3000, 7)] + [2100 + i * 0.1 for i in range(80)] + [1200 + i * 0.2 for i in range(40)])
    fr = r.fallback_rank(grid, ts)
    check(fr[0]["by"] == "chat" and abs(fr[0]["pick"] - (2104 - r.CHAT_LAG)) <= 2 and abs(fr[1]["pick"] - (1204 - r.CHAT_LAG)) <= 2,
          f"fallback_rank orders the grid by chat burst and names the burst's second ({[(c['t'], c['pick']) for c in fr[:3]]})")
    check(sorted(c["t"] for c in fr) == sorted(grid) and [c["rank"] for c in fr] == list(range(len(grid))), "every grid point gets one rank")
    fused = np.zeros(3000); fused[2700] = 9; fused[400] = 5
    fs = r.fallback_rank(grid, [], fused)
    check(fs[0]["by"] == "signals" and fs[0]["pick"] == 2700 and fs[1]["pick"] == 400, f"no chat: ranked by the fused signals' best second ({[(c['t'], c['pick']) for c in fs[:2]]})")
    check([c["t"] for c in r.fallback_rank(grid)] == sorted(grid), "no chat and no signals: time order")
    flat = sorted(float(s + i / 13) for s in range(0, 3000) for i in range(13))        # saturated chat (Kai's ceiling)
    check(r.fallback_rank(grid, flat, fused)[0]["by"] == "signals", "saturated chat with signals: ranked by the signals (the 16 Dec gate)")
    check(r.fallback_rank(grid, flat)[0]["by"] == "chat", "saturated chat and no signals: the chat is still better than time order")
    long_ts = sorted([float(t) for t in range(0, 12000, 7)] + [6100 + i * 0.1 for i in range(80)])   # 3.3 h, quiet + one burst
    long_f = np.zeros(12000); long_f[300] = 9
    lr = r.fallback_rank(r.even_grid(80, 12000), long_ts, long_f)
    check(lr[0]["by"] == "chat" and abs(lr[0]["pick"] - (6104 - r.CHAT_LAG)) <= 2, f"chat that isn't saturated beats the signals ({lr[0]})")
    check(r.fallback_rank(r.even_grid(80, 12000), [100.0, 4000.0, 9000.0], long_f)[0]["by"] == "signals", "a chat of 3 messages is too thin: the signals rank")
    check(all(c["pick"] >= 0 for c in r.fallback_rank(r.even_grid(80, 12000), sorted(long_ts + [1.0 + i * 0.05 for i in range(60)]))), "no pick second before the stream starts")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "judged.json").write_text(json.dumps({"model": "x", "judged": []}))
        (tmp / "cands.json").write_text(json.dumps([{"t": c["t"], "rank": c["rank"], "pick": c["pick"], "by": c["by"]}
                                                    for c in sorted(fr, key=lambda c: c["t"])]))
        a = argparse.Namespace(judged=str(tmp / "judged.json"), cands=str(tmp / "cands.json"), out=str(tmp / "m.json"),
                               top=2, gap=60, min_score=0, fill_pct=25)
        F.pick(a)
        ms = json.loads((tmp / "m.json").read_text())
        check([m["t"] for m in ms] == [fr[0]["pick"], fr[1]["pick"]] and all(m.get("unjudged") for m in ms),
              f"empty judge: pick follows the rank and its pick second, not the file's time order ({[m['t'] for m in ms]})")
        # a judge that answered once: the cands' new fields change nothing (same output as a cands file without them)
        (tmp / "judged.json").write_text(json.dumps({"model": "x", "judged": [{"t": 1350, "score": 7, "title": "A big one"}]}))
        a.top = 5
        F.pick(a)
        with_rank = (tmp / "m.json").read_bytes()
        (tmp / "cands.json").write_text(json.dumps([{"t": c["t"]} for c in sorted(fr, key=lambda c: c["t"])]))
        F.pick(a)
        check(with_rank == (tmp / "m.json").read_bytes(), "a judge that answered: moments.json is byte-identical with or without the rank fields")


def test_quota_out_editor_still_cuts():
    """27 Dec: an editor call with no answer (quota) used to drop the moment; it now cuts around the chosen second.
    An editor that watched and said 'not usable' is still honoured."""
    import argparse
    sys.path.insert(0, str(ROOT / "lab" / "clips"))
    import ai_pass as AI
    import shorts as SH
    real = AI.call
    try:
        for answer, want in ((None, True), ({"usable": False, "why": "nothing visible"}, False)):
            AI.call = lambda *x, **k: answer  # noqa: E731
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                fixture(out / "SC-TEST-01")
                a = argparse.Namespace(streamer="Test", stream_title="test stream", fmt="b", vod="none", page="none", style="reference")
                p = SH.one({"id": "SC-TEST-01", "t": 60, "title": "Test pressed the button after forty minutes"}, a, "m", bar(), out)
                if want:
                    ok = bool(p) and (out / "SC-TEST-01/short.mp4").exists() and p["editor"].get("fallback") is True
                    check(ok and 15 <= p["duration_s"] <= 25 and p["source"]["start"] <= 60 <= p["source"]["end"] and not p["reviewed"]
                          and "NO AI EDITOR" in p["before_you_post"] and p["title"].startswith("Test pressed"),
                          "editor gave no answer: a Short is still cut around the chosen second, flagged NO AI EDITOR, unreviewed"
                          + (f" ({p['duration_s']} s, {p['source']})" if p else " (no Short)"))
                else:
                    check(p is None, "an editor that watched and said 'not usable' still drops the moment")
            if want:   # no finder title either (judge out too): each Short still gets its own title (board cards match by title)
                with tempfile.TemporaryDirectory() as tmp:
                    out = Path(tmp)
                    fixture(out / "SC-TEST-02")
                    p2 = SH.one({"id": "SC-TEST-02", "t": 61, "title": ""}, a, "m", bar(), out)
                    check(bool(p2) and p2["title"] == "Test live at 0:01:01", f"fallback title is unique per moment ({p2 and p2['title']!r})")
    finally:
        AI.call = real


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print(f"\n{len(FAILS)} failure(s)" if FAILS else "\nall clips checks pass")
    sys.exit(1 if FAILS else 0)
