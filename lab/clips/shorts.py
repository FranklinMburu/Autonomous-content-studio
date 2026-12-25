"""From chosen moments to finished, reviewed Shorts (the first real product, 13 Nov 2026).

    python lab/clips/shorts.py --vod https://www.twitch.tv/videos/2910392998 --streamer "Kai Cenat" --lane SC \
        --stream-title "JAPAN NIGHT LIFE STREAM" --moments moments.json --out shorts/

moments.json: [{"t": 4768, "title": "...", "why": "...", "score": 10}]  (t = a second inside the moment, from the judge)

For each moment:
  1. download ONLY that section in 1080p (t-75 s .. t+45 s; Twitch/Kick work from GitHub);
  2. an AI editor WATCHES the section (low-res copy with sound) and sets the exact start, payoff second and end, and
     writes the on-screen hook and the title (the reference channels' formula, the streamer named);
  3. transcribe the section (faster-whisper small, word times);
  4. the existing engine edits it (dead air out, cold open when the payoff is late, hook, word-by-word captions,
     framing cuts) and renders 1080x1920 at -14 LUFS, then runs the gates;
  5. a reviewer that did not make it WATCHES the finished Short: clipit's 7 pass/fail checks (MIT; hook, tension, real,
     share, minors, honest, layout) + our 10 scores 0-10 (docs/clips/PROMPT.md section 4);
  6. writes post.json: title, description, hashtags, predicted view band (the reviewer's guess, not a measurement),
     and the "before you post" note.
"""
import argparse, base64, json, re, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "lab" / "clips"))
import ai_pass as AI  # noqa: E402
from studio.clips import gates, layout, signals, sources  # noqa: E402
from studio.clips.__main__ import bar  # noqa: E402
from studio.clips.edit import make_clip  # noqa: E402
from studio.clips.render import render  # noqa: E402

MIN_S = 15            # the measured winners run 11-38 s; under 15 s the setup or the reaction is missing
PRE, POST = 60, 90   # 13 Nov run 1: 45 s after the moment cut off payoffs and aftermaths; 90 s keeps them
# 25 Dec: 13 of 35 reviewed Shorts got the fix "cut the slow setup"; Lacy's payoffs landed 15-16.5 s into 20-23 s Shorts.
# The setup before the peak is capped AFTER snap() (snap can pull the start 3 s earlier). Franklin approved Kai Shorts
# with 11.5-14 s setups, so a story that needs context (the editor says so) may keep up to SETUP_CONTEXT_S.
SETUP_MAX_S, SETUP_CONTEXT_S = 10.0, 14.0
SETUP_RULE = ("at most 10 s before the peak: a stranger decides in the first seconds. Up to 14 s only if a stranger "
              "can't get the moment without that context; then set \"needs_context\": true. No dead air, no slow intro.")
SETUP_RULE_OLD = "at most 25 s before the peak, often less. No dead air, no slow intro."   # before 25 Dec (A/B arm A)

EDITOR = """You are the editor of a top streamer-clip Shorts channel (@Kick_Clippers / Clipatra style). Below is a
{dur:.0f} s piece of {streamer}'s live stream "{stream}" (low quality, with sound). The moment we want is around
{rel:.0f} s into it: "{hint}".

Watch and listen, then decide the Short:
- "peak": the second where the biggest thing happens (the hit, the shock, the punchline, the reveal).
- "start": where the setup a stranger needs begins: {setup_rule}
- "end": just after the reaction lands (laugh, scream, silence after the reveal). Never trail off.
  The Short runs 15-40 s: enough setup for a stranger and the full reaction.
- "hook": the on-screen text for the first seconds, 3-8 words, says the concrete situation with the sound off, names
  {streamer}, teases without spoiling the payoff, no emoji. Good: "Kai Cenat challenges a real sumo wrestler".
- "title": the channel formula: "The moment / No way {streamer} [REALIZED / was SHOCKED / got HUMBLED / EXPOSED] ...",
  under 90 characters, ends with 2-3 emoji like 😳😭💔. Exaggerate the framing, never invent the event.
- "kind": one of encounter, shock, humbled, drama, emotion, money, fight, funny, other.
- "angle": what a stranger will FEEL, one of funny, shock, drama, celebrity, wholesome, money, skill, cringe. Cut, hook
  and title for that feeling: funny = end right on the laugh; shock = the hit or reveal in the first 2 s if possible;
  drama = open on the conflict, keep the callout; celebrity = show who it is early; wholesome = keep the reaction
  long enough to feel it; money/skill = show the thing itself; cringe = keep the awkward beat, cut right after it.
- "stranger_gets_it": true if someone who has never heard of {streamer} understands what's happening within 2 s
  from the picture and the hook alone (sound off). If not, make the hook give the missing context.
- "hashtags": 3-5 without #, the streamer's tag first.
- "usable": false if the piece doesn't actually contain a strong moment.
Times are seconds from the start of THIS piece. Answer JSON:
{{"start": 0.0, "peak": 0.0, "end": 0.0, "hook": "", "title": "", "kind": "", "angle": "", "stranger_gets_it": true, "hashtags": [], "needs_context": false, "usable": true, "why": ""}}"""

# The viewer panel (docs/clips/PROMPT.md 1b, Franklin 16 Nov: "be on the user's point of view"): money comes from
# views, views from strangers who stop, get it, stay, get a payoff, feel something and act.
VIEWER = {
    "stop": "Would a stranger scrolling on a phone stop in the first second (a face reacting, a line, a visible conflict, a 'wait, what?')?",
    "get_it": "Would someone who has never heard of the streamer understand what is happening within 2 seconds?",
    "stay": "Is there a reason to keep watching to the end (a question, tension, a build), with no dead air?",
    "payoff": "Does the ending land (the reaction after the beat, the punchline, the reveal), then end fast or loop?",
    "feel": "Does it make the viewer clearly FEEL its angle (laugh, shock, outrage, awe, warmth, cringe)?",
    "act": "Would a viewer share it, tag a friend, comment an opinion or watch it twice?",
}
ANGLES = ["funny", "shock", "drama", "celebrity", "wholesome", "money", "skill", "cringe"]

CHECKS = {  # clipit (MIT) ai.py CHECKS, adapted
    "hook": "In the first 3 seconds the sound, the action or the on-screen hook makes a stranger want to know what happens. Calm setup fails.",
    "tension": "Real stakes or pull: shock, a hit, a fight, panic, a real argument or callout, someone caught out, money, a celebrity, a doubt left open. Mildly amusing fails.",
    "real": "It is really happening to real people, not a game character or a skit.",
    "share": "A 19 year old would comment on it or send it to a friend.",
    "minors": "Nobody who is or might be under 18 is shown in a sexual or body-focused way. Any doubt fails.",
    "honest": "The on-screen hook and the title match what actually happens in the video.",
    "layout": "The people and the action are visible and big enough on a phone; nothing important is cut off; the title box is readable.",
}
SCORES = ["moment", "hook", "title", "framing", "captions", "audio", "pacing", "ending", "originality", "overall"]

REVIEW = """You watch YouTube Shorts all day and you review clips for a top streamer-clip channel. Someone else made this
Short. Watch the whole video (with sound) and judge it against the best clips on @Kick_Clippers and Clipatra, harshly:
a raw, chaotic clip with something real beats a tidy calm one.

THE FORMAT (measured on @Kick_Clippers' 32M, 28M and 9.7M Shorts, 13 Nov 2026): one continuous piece, no jump cuts, a
big zoomed band of the stream over a blurred copy, and the TITLE in a white box above it for the whole clip. The winners
have NO word-by-word captions and no subtitles. So never ask for captions, subtitles, sound effects or faster cuts, and
never score down for their absence: judge the moment itself, the first second, the title box, the framing (are the
people big and clear), the sound and the ending. ("captions" below = the title box: readable, honest, intriguing.)

The channel owner approved these Shorts made in this format (anchors for your scale, reviewer scores in brackets):
"The moment Kai Cenat got HUMBLED by a sumo wrestler" [9]; "The moment Kai Cenat got HUMBLED in Japan" [8];
"The moment Kai Cenat was SHOCKED by a fan in Japan" [8]; "No way Kai Cenat got his cameraman to quit on the spot" [7];
"The moment Kai Cenat was SHOCKED meeting NIGO and getting rare BAPE" [7]; "The moment Kai Cenat was SHOCKED running
into a Nigerian in Japan" [7]. A clip as strong as these deserves 7+; one clearly weaker, less.

Title: {title}
On-screen hook: {hook}
Words spoken: {spoken}

1. Answer each check from what you SEE and HEAR, never from what the title promises:
{checks}
2. Score 0-10 each: {scores}. "overall" = your honest chance that this reaches 250K+ views on a channel like
@Kick_Clippers (10 = certain, 5 = maybe 20K). Most clips are 5-7; give 9+ only to what you'd bet on.
3. Now forget you are a reviewer: be a stranger scrolling Shorts on a phone who has never heard of this streamer.
Answer each viewer question honestly with true/false and one line, name the clip's angle (one of {angles}), and give
"viewer" 0-10: how likely you, this stranger, would watch to the end AND share, comment or rewatch.
{viewer}
4. "fix": the single change that would most raise "overall".
Answer JSON: {{"checks": [{{"name": "hook", "passed": true, "evidence": "one line"}}], "scores": {{"moment": 0}},
"viewer_panel": [{{"name": "stop", "yes": true, "why": "one line"}}], "angle": "", "viewer": 0, "fix": ""}}"""


def sh(*a, **k):
    return subprocess.run(a, check=True, capture_output=True, text=True, **k)


def lowres(src, dst, scale="284:160", fps=2):
    sh("ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", f"fps={fps},scale={scale}", "-c:v", "libx264", "-crf", "33",
       "-preset", "veryfast", "-ac", "1", "-ar", "16000", "-c:a", "aac", "-b:a", "32k", str(dst))
    return dst


def video_part(p):
    return {"inline_data": {"mime_type": "video/mp4", "data": base64.b64encode(Path(p).read_bytes()).decode()}}


def snap(words, start, end, peak, dur):
    """Start on the first word of a sentence and end after a finished one (Hooky's snap_clip_boundaries idea, MIT):
    start moves to the nearest sentence start within 3 s before .. 1 s after it (a word after a pause of 0.4 s or after
    . ! ?), end to the nearest sentence end within 1 s before .. 3 s after it (a pause of 0.35 s follows). Never cuts the
    peak, never shrinks the Short under MIN_S, and leaves the times alone when no word is near (action, no speech)."""
    ws = [w for w in words if w.get("end", 0) > w.get("start", 0)]
    if not ws:
        return start, end
    def starts_sentence(i):
        return i == 0 or ws[i]["start"] - ws[i - 1]["end"] >= 0.4 or str(ws[i - 1]["w"]).rstrip().endswith((".", "!", "?"))
    def ends_sentence(i):
        return i == len(ws) - 1 or ws[i + 1]["start"] - ws[i]["end"] >= 0.35 or str(ws[i]["w"]).rstrip().endswith((".", "!", "?"))
    cs = [ws[i]["start"] - 0.15 for i in range(len(ws)) if starts_sentence(i) and start - 3 <= ws[i]["start"] <= min(start + 1, peak - 1)]
    ce = [ws[i]["end"] + 0.25 for i in range(len(ws)) if ends_sentence(i) and max(end - 1, peak + 1) <= ws[i]["end"] <= end + 3]
    ns = min(cs, key=lambda x: abs(x - start)) if cs else start
    ne = min(ce, key=lambda x: abs(x - end)) if ce else end
    ns, ne = max(0.0, ns), min(dur - 0.5, ne)
    if ne - ns < MIN_S or not (ns < peak < ne):
        return start, end
    return ns, ne


def cap_setup(start, end, peak, dur, ed, max_s=SETUP_MAX_S):
    """Keep the setup before the peak short: start >= peak - max_s (SETUP_CONTEXT_S when the editor says the story needs
    context). The Short keeps MIN_S by ending later, and only starts earlier when the piece has no room left after.
    max_s <= 0 turns it off."""
    if not max_s or max_s <= 0:
        return start, end
    allowed = max(max_s, SETUP_CONTEXT_S) if ed.get("needs_context") is True else max_s
    start = max(start, peak - allowed)
    if end - start < MIN_S:
        end = min(dur - 0.5, start + MIN_S)
    if end - start < MIN_S:
        start = max(0.0, end - MIN_S)
    return round(start, 3), round(end, 3)


def viewer_panel(rv):
    """The stranger's answers -> {score, passed "n/6", failed [...], angle, answers}. Missing answers count as no."""
    ans = {a.get("name"): a for a in (rv.get("viewer_panel") or []) if isinstance(a, dict)}
    yes = [k for k in VIEWER if ans.get(k, {}).get("yes") is True]
    try:
        score = float(rv.get("viewer", 0) or 0)
    except (TypeError, ValueError):
        score = 0.0
    angle = str(rv.get("angle") or "").lower()
    return {"score": score, "passed": f"{len(yes)}/{len(VIEWER)}", "failed": [k for k in VIEWER if k not in yes],
            "angle": angle if angle in ANGLES else "", "answers": {k: ans.get(k, {}).get("why", "") for k in VIEWER}}


def band(overall):
    return "250K+" if overall >= 9 else "50K-250K" if overall >= 8 else "10K-50K" if overall >= 6.5 else "under 10K"


def one(m, a, model, b, out):
    t = float(m["t"])
    a0 = max(0.0, t - PRE)
    d = out / f"{m['id']}"
    d.mkdir(parents=True, exist_ok=True)
    src = d / "stream.mp4"
    log = lambda *x: print(f"[{m['id']}]", *x, flush=True)  # noqa: E731
    if not src.exists():
        t0 = time.time()
        # no --force-keyframes-at-cuts (it re-encoded the whole section: ~155 s each on 13 Nov); 30 fps is all a Short uses
        sh("yt-dlp", "-q", "--no-warnings", "-f", a.fmt,
           "--merge-output-format", "mp4", "--download-sections", f"*{a0:.0f}-{t + POST:.0f}", "-o", str(src), a.vod)
        log(f"section {a0:.0f}-{t + POST:.0f} s downloaded in {time.time() - t0:.0f} s ({src.stat().st_size / 1e6:.0f} MB)")
    dur = float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)).stdout)
    # 2. the AI editor watches the section
    low = lowres(src, d / "low.mp4")
    ed_p = d / "editor.json"          # an editor answer already given is reused (A/B tests cut both arms from one answer)
    if ed_p.exists():
        ed = json.loads(ed_p.read_text())
    else:
        rule = SETUP_RULE_OLD if getattr(a, "editor_rule", "") == "old" else SETUP_RULE
        ed = AI.call(model, [{"text": EDITOR.format(dur=dur, streamer=a.streamer, stream=a.stream_title, rel=t - a0,
                                                    hint=m.get("title", ""), setup_rule=rule)}, video_part(low)]) or {}
        if ed:
            ed_p.write_text(json.dumps(ed, ensure_ascii=False))
    if isinstance(ed, list):
        ed = ed[0] if ed else {}
    if not ed or not ed.get("usable", True):
        log("editor: not usable:", ed.get("why") if ed else "no answer")
        return None
    start, peak, end = (float(ed.get(k, v)) for k, v in (("start", t - a0 - 20), ("peak", t - a0), ("end", t - a0 + 10)))
    peak = min(max(peak, 2.0), dur - 2.0)                       # the editor's peak can fall outside the piece (13 Nov)
    if end <= start or end <= peak:                             # an end before the start/peak = a bad answer: rebuild it
        end = peak + 6
    start, end = max(0, min(start, peak - 2)), min(dur - 0.5, max(end, peak + 2))
    if end - start < MIN_S:                                     # 13 Nov N3on run: 7-11 s Shorts (winners are 11-38 s)
        start = max(0.0, min(start, peak - 10))
        end = min(dur - 0.5, max(end, start + MIN_S))
    if end - start > b["duration_s"]["max"] + 15:
        start = max(start, peak - 25)
    log(f"editor: start {start:.1f} peak {peak:.1f} end {end:.1f} | {ed.get('hook')!r} | {ed.get('title')!r}")
    # 3. words
    words_p = d / "words.json"
    if not words_p.exists():
        from studio.clips.transcribe import transcribe
        transcribe(src, words_p, model="small.en", log=log)
    (d / "rights.json").write_text(json.dumps({"source": "unverified", "streamer": a.streamer, "title": a.stream_title,
                                               "vod": a.page, "note": "Rights not checked yet: see the before-you-post note."}))
    # 4. edit, render, gates
    S = sources.load(d)
    cv, _ = signals.curves(S, dur, log=lambda *x: None)
    s0, e0 = start, end
    start, end = snap(S["words"], start, end, peak, dur)
    if (round(s0, 1), round(e0, 1)) != (round(start, 1), round(end, 1)):
        log(f"snapped to whole sentences: {s0:.1f}-{e0:.1f} -> {start:.1f}-{end:.1f}")
    s1, e1 = start, end
    start, end = cap_setup(start, end, peak, dur, ed, getattr(a, "setup_max", SETUP_MAX_S))
    if (s1, e1) != (start, end):
        log(f"setup capped ({'context' if ed.get('needs_context') is True else 'plain'}): {s1:.1f}-{e1:.1f} -> {start:.1f}-{end:.1f} (peak {peak:.1f})")
    lay = layout.choose(S["video"], start, end)
    cand = {"start": start, "end": end, "peak": peak, "hook": ed.get("hook") or m.get("title", ""), "title": ed.get("title") or m.get("title", ""),
            "why": ed.get("why", ""), "kind": ed.get("kind", "other"), "score": m.get("score", 0), "score_ai": m.get("score", 0),
            "ranked_by": "AI judge (watched)", "signals": {}}
    clip = make_clip(cand, S, S["words"], cv, b, lay, a.stream_title)
    if a.style == "reference":
        # Measured on Kick_Clippers' top Shorts (13 Nov): one continuous piece (no jump cuts, no zoom punches, no
        # word captions), a big zoomed band, and the TITLE in a white box above it for the whole clip.
        people = lay.get("people") or []
        ax = (sum(p[0] + p[2] / 2 for p in people) / len(people)) if people else lay["src"][0] / 2
        dur_c = round(end - start, 3)
        clip["edl"] = [{"src": [start, end], "at": 0.0}]
        clip["duration"], clip["cold_open"] = dur_c, None
        try:   # follow the people over time (falls back to one fixed centre if tracking finds nothing)
            track = layout.track_action(S["video"], start, end)
        except Exception as e:  # noqa: BLE001
            log(f"tracking failed ({type(e).__name__}): fixed crop"); track = []
        clip["layout"] = {"kind": "band", "src": lay["src"], "action_x": ax, "people": people, "track": track or None,
                          "why": "reference style" + (", crop follows the action" if track else "")}
        clip["captions"], clip["zooms"], clip["framing"] = [], [], []
        title_box = re.sub(r"\s*#\S+", "", clip["title"]).strip()
        clip["hook"] = {"text": title_box, "until": dur_c + 1}
        clip["style"] = {**clip["style"], "hook_px": 50, "hook_y_by_layout": {"band": 0.115}, "band_y": 0.47, "band_zoom": 1.6,
                         "hook_zone_top": b["ui_safe"].get("hook_top_reference", b["ui_safe"]["top"])}
    (d / "clip.json").write_text(json.dumps(clip, indent=1, ensure_ascii=False))
    video = render(clip, d / "short.mp4", log=lambda *x: None)
    rep = gates.check(clip, video, S["words"], b)
    failed = [k for k, v in rep["gates"].items() if not v]
    if a.style == "reference":   # the measured winners have no word captions and no cuts: those engine gates don't apply
        failed = [k for k in failed if k not in ("captions_visible", "captions_in_sync", "pace_at_least_bar")]
    log(f"rendered {clip['duration']:.1f} s, layout {lay['kind']}; gates: {'all passed' if not failed else 'REVIEW ' + ', '.join(failed)}")
    # 5. the reviewer watches the finished Short
    # a poster for the Studio app (the frame just after the payoff, 540x960 JPEG)
    sh("ffmpeg", "-v", "error", "-y", "-ss", f"{max(0.0, peak - start + 0.6):.2f}", "-i", str(video), "-frames:v", "1",
       "-vf", "scale=540:-2", "-q:v", "4", str(d / "poster.jpg"))
    small = lowres(video, d / "short_low.mp4", scale="360:640", fps=2)
    spoken = clip.get("transcript", "")[:1500]
    rv = AI.call(model, [{"text": REVIEW.format(title=clip["title"], hook=clip["hook"]["text"], spoken=spoken,
                                                checks="\n".join(f"- {k}: {v}" for k, v in CHECKS.items()),
                                                scores=", ".join(SCORES), angles=", ".join(ANGLES),
                                                viewer="\n".join(f"- {k}: {v}" for k, v in VIEWER.items()))},
                         video_part(small)]) or {}
    if isinstance(rv, list):
        rv = rv[0] if rv else {}
    checks = {c.get("name"): bool(c.get("passed") is True) for c in rv.get("checks", []) if isinstance(c, dict)}
    passed = [k for k in CHECKS if checks.get(k)]
    reviewed = bool(rv.get("scores")) and bool(rv.get("checks"))   # 13 Nov: a spent free quota gave empty answers, read as 0/10
    sc = {k: float((rv.get("scores") or {}).get(k, 0) or 0) for k in SCORES} if reviewed else {k: None for k in SCORES}
    vp = viewer_panel(rv) if reviewed else {"score": None, "passed": "", "failed": [], "angle": "", "answers": {}}
    log(f"review: {len(passed)}/{len(CHECKS)} checks; overall {sc['overall']}; viewer {vp['score']} ({vp['passed']}, angle "
        f"{vp['angle']}); fix: {rv.get('fix', '')[:120]}" if reviewed
        else "review: NOT REVIEWED (the AI reviewer gave no answer: free quota spent?); it goes to you unscored")
    # 6. the post package
    tags = [re.sub(r"[^A-Za-z0-9_]", "", h) for h in (ed.get("hashtags") or [])][:5] or [a.streamer.replace(" ", "").lower()]
    post = {
        "id": m["id"], "title": clip["title"], "hook": clip["hook"]["text"],
        "description": f"{clip['title']}\n\nFrom {a.streamer}'s stream \"{a.stream_title}\".\n" + " ".join(f"#{h}" for h in tags + ["shorts"]),
        "hashtags": tags, "duration_s": round(clip["duration"], 1), "layout": clip["layout"]["kind"],
        "gates_failed": failed, "checks": rv.get("checks", []), "checks_passed": f"{len(passed)}/{len(CHECKS)}",
        "scores": sc, "reviewed": reviewed, "fix": rv.get("fix", ""), "predicted_views": band(sc["overall"]) if reviewed else "",
        "viewer": vp, "angle": vp["angle"] or ed.get("angle", ""),
        "before_you_post": (f"Rights NOT verified: this is {a.streamer}'s stream ({a.page}). Check whether {a.streamer} runs a "
                            "clipping program or campaign, and its rules, before posting. The predicted views are the "
                            "reviewer's guess, not a measurement. " + ("Checks failed: " + ", ".join(k for k in CHECKS if k not in passed) + ". " if len(passed) < len(CHECKS) else "")
                            + ("Gates failed: " + ", ".join(failed) + "." if failed else "")
                            + ("" if reviewed else " NOT REVIEWED by the AI (its free quota ran out): judge it yourself.")),
        "source": {"vod": a.page, "start": round(a0 + start, 1), "peak": round(a0 + peak, 1), "end": round(a0 + end, 1)},
        "editor": ed,
    }
    (d / "post.json").write_text(json.dumps(post, indent=1, ensure_ascii=False))
    for junk in ((low, small) if getattr(a, "keep_source", False) else (src, low, small)):
        junk.unlink(missing_ok=True)
    return post


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vod", required=True); ap.add_argument("--streamer", required=True); ap.add_argument("--lane", default="SC")
    ap.add_argument("--stream-title", default=""); ap.add_argument("--moments", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--model"); ap.add_argument("--style", default="reference", choices=("reference", "engine"), help="reference = the measured Kick_Clippers look")
    ap.add_argument("--vod-page", help="the public page of the stream (for the board and credits); default --vod")
    ap.add_argument("--fmt", default="bv*[height<=1080][fps<=30]+ba/bv*[height<=1080]+ba/b[height<=1080]/b",
                    help="yt-dlp format; Kick's 30 fps renditions stop at 480p, so Kick uses b[height<=1080]/b (60 fps, rendered at 30)")
    ap.add_argument("--id-tag", default="", help="inserted in Video IDs (e.g. n3on -> SC-20261113-n3on-01) so runs never collide")
    ap.add_argument("--only", type=int, help="make only moment number N (1-based): one job per Short")
    ap.add_argument("--setup-max", type=float, default=SETUP_MAX_S, help="most seconds of setup before the peak (0 = no cap)")
    a = ap.parse_args()
    a.page = a.vod_page or a.vod
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    b = bar()
    model = a.model or AI.pick_model()
    ms = json.loads(Path(a.moments).read_text())
    day = time.strftime("%Y%m%d")
    posts = []
    for i, m in enumerate(ms, 1):
        m["id"] = m.get("id") or f"{a.lane}-{day}-" + (f"{a.id_tag}-" if a.id_tag else "") + f"{i:02d}"
        if a.only and i != a.only:
            continue
        try:
            p = one(m, a, model, b, out)
            if p:
                posts.append(p)
        except Exception as e:  # noqa: BLE001  one bad moment must not stop the others
            print(f"[{m['id']}] FAILED: {type(e).__name__}: {str(e)[-300:]}", flush=True)
    (out / "posts.json").write_text(json.dumps(posts, indent=1, ensure_ascii=False))
    print("\n== SHORTS")
    for p in sorted(posts, key=lambda p: -(p["scores"]["overall"] or 0)):
        print(f"{p['id']}  overall {p['scores']['overall'] or 0:.1f}  checks {p['checks_passed']}  {p['duration_s']} s  {p['layout']}  "
              f"band {p['predicted_views']}\n   {p['title']}\n   hook: {p['hook']}\n   scores: "
              + " ".join(f"{k} {v:g}" for k, v in p["scores"].items()) + f"\n   fix: {p['fix'][:160]}")


if __name__ == "__main__":
    main()
