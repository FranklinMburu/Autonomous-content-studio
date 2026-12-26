"""Fresh-stream moments for the setup-cap A/B (26 Dec 2026). Zero AI.

The rule, fixed before anything is downloaded (mentor, 26 Dec):
  1. Channels, in this order: plaqueboymax, lacy, fanum, dukedennis (the recall harness's IRL / just-chatting list,
     without Kai Cenat, whose moments were already tested on 25 Dec and mostly have short setups).
  2. For each channel, its archived VODs published in the last 7 days, 1.5-8 h long.
  3. Fan clips = the channel's 30-day clips (up to 100) whose creation time falls inside a VOD.
  4. The test stream = the VOD with the most fan clips (ties: more total views). At least 6 fan clips, else VOID.
  5. Each fan clip's position is matched by sound (align.py; match >= 0.35, else dropped).
  6. Moments = the top 6 matched clips by views, at least 60 s apart; t = clip start + 60% of its length.
  No swapping streams afterwards: if the A/B leaves fewer than 3 moments with a setup over 12 s, the result is VOID.

    python lab/clips/fresh_key.py --out fresh
Writes fresh/key.json, fresh/moments_fresh.json and fresh/ab_fresh.json (the A/B config).
"""
import argparse, json, subprocess, sys, time
from pathlib import Path

CHANNELS = ["plaqueboymax", "lacy", "fanum", "dukedennis"]
HERE = Path(__file__).resolve().parent


def ytj(u):
    r = subprocess.run(["yt-dlp", "-J", "--skip-download", u], capture_output=True, text=True)
    try:
        return json.loads(r.stdout or "{}")
    except json.JSONDecodeError:
        return {}


def lines(args):
    return subprocess.run(["yt-dlp", "--flat-playlist", *args], capture_output=True, text=True).stdout.split("\n")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="fresh"); a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    now = time.time()
    best = None
    for ch in CHANNELS:
        clips = []
        for u in [x for x in lines(["--playlist-end", "100", "--print", "%(url)s", f"https://www.twitch.tv/{ch}/clips?filter=clips&range=30d"]) if x.strip()]:
            d = ytj(u)
            if d.get("timestamp"):
                clips.append({"views": d.get("view_count") or 0, "ts": d["timestamp"], "duration": d.get("duration") or 30,
                              "title": d.get("title") or "", "url": u})
        for line in lines(["--playlist-end", "12", "--print", "%(url)s %(duration)s", f"https://www.twitch.tv/{ch}/videos?filter=archives&sort=time"]):
            p = line.split()
            if len(p) < 2:
                continue
            try:
                dur = float(p[1])
            except ValueError:
                continue
            if not 5400 <= dur <= 28800:
                continue
            vt = ytj(p[0])
            t0 = vt.get("timestamp") or 0
            if not t0 or now - t0 > 7 * 86400:
                continue
            key = sorted(({"views": c["views"], "offset": round(c["ts"] - t0 - c["duration"]), "duration": c["duration"],
                           "title": c["title"], "url": c["url"]} for c in clips if t0 <= c["ts"] <= t0 + dur + 600), key=lambda k: -k["views"])
            views = sum(k["views"] for k in key)
            print(f"CANDIDATE {ch} {p[0]} {dur/3600:.1f} h, {time.strftime('%d %b', time.gmtime(t0))}, {len(key)} fan clips, {views} views | {(vt.get('title') or '')[:60]}", flush=True)
            if best is None or (len(key), views) > (len(best[3]), sum(k['views'] for k in best[3])):
                best = (ch, p[0], vt, key)
    if not best or len(best[3]) < 6:
        print("VOID: no VOD in the last 7 days with 6+ fan clips"); sys.exit(2)
    ch, vurl, vt, key = best
    key = key[:15]
    print(f"TEST STREAM {ch} {vurl} {vt.get('title')!r} {vt.get('duration', 0)/3600:.1f} h, {len(key)} fan clips (top 15 kept)", flush=True)
    K = {"vod": {"url": vurl, "start": vt.get("timestamp"), "duration": vt.get("duration"), "title": vt.get("title"), "channel": ch}, "key": key}
    (out / "key.json").write_text(json.dumps(K, indent=1))
    subprocess.run(["yt-dlp", "-q", "-f", "Audio_Only/bestaudio", "-o", str(out / "audio.m4a"), vurl], check=True)
    (out / "clipaudio").mkdir(exist_ok=True)
    for i, k in enumerate(key):
        subprocess.run(["yt-dlp", "-q", "-f", "worst", "-x", "--audio-format", "m4a", "-o", str(out / "clipaudio" / f"{i}.%(ext)s"), k["url"]])
    subprocess.run([sys.executable, str(HERE / "align.py"), "--key", str(out / "key.json"), "--audio", str(out / "audio.m4a"),
                    "--clips-dir", str(out / "clipaudio")], check=True)
    K = json.loads((out / "key.json").read_text())
    ms = []
    for k in K["key"]:                                   # already sorted by views
        if (k.get("match") or 0) < 0.35:
            continue
        t = round(k["offset"] + 0.6 * (k["duration"] or 30))
        if any(abs(t - m["t"]) < 60 for m in ms):
            continue
        ms.append({"t": t, "title": k["title"], "why": f"fan clip {k['title']!r}, {k['views']} views (Twitch, match {k['match']})", "score": 9})
        if len(ms) == 6:
            break
    print(f"MOMENTS {len(ms)}")
    for m in ms:
        print("MOMENT", json.dumps(m, ensure_ascii=False))
    if len(ms) < 3:
        print("VOID: fewer than 3 fan clips matched by sound"); sys.exit(2)
    (out / "moments_fresh.json").write_text(json.dumps(ms, indent=1, ensure_ascii=False))
    streamer = {"plaqueboymax": "PlaqueBoyMax", "lacy": "Lacy", "fanum": "Fanum", "dukedennis": "Duke Dennis"}[ch]
    (out / "ab_fresh.json").write_text(json.dumps({"vod": vurl, "streamer": streamer, "lane": "SC", "stream_title": vt.get("title") or "",
                                                   "moments": "lab/clips/moments_fresh.json"}, ensure_ascii=False))
    print("AB_CONFIG", (out / "ab_fresh.json").read_text())


if __name__ == "__main__":
    main()
