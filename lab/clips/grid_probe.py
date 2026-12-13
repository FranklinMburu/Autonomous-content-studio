"""12 Dec 2026 (Clipping Lab): does the judge score even-grid candidates near fan clips above grid candidates far
from any fan clip? A small go/no-go before PR #288 (grid pool) is merged: grid points have no saved judge answers.

    python lab/clips/grid_probe.py select --key twitch.json --cands cands.json --judged judged.json --out probe.json
    python lab/clips/grid_probe.py score --probe probe.json --answers answers/ --judged judged.json

select freezes both lists (and the seed) before any judge call; score reads one answer file per probed point.
"""
import argparse
import json
import random
from pathlib import Path

WATCH, FAR = 75, 150


def win(k):
    return k["offset"], k["offset"] + (k.get("duration") or 30)


def dist(t, k):
    s0, s1 = win(k)
    return 0 if s0 <= t <= s1 else min(abs(t - s0), abs(t - s1))


def answered_times(judged):
    out = set()
    for m in judged:
        for f in ("t_cand", "t"):
            try:
                out.add(float(m[f]))
            except (TypeError, ValueError, KeyError):
                pass
    return out


def select(a):
    key = json.loads(Path(a.key).read_text())["key"]
    grid = sorted(int(float(c["t"])) for c in json.loads(Path(a.cands).read_text()))
    old = answered_times(json.loads(Path(a.judged).read_text())["judged"]) if a.judged and Path(a.judged).exists() else set()
    fan = {}
    for k in sorted(key, key=lambda k: -(k["views"] or 0)):
        near = [t for t in grid if dist(t, k) <= WATCH]
        if near:
            t = min(near, key=lambda t: dist(t, k))
            fan.setdefault(t, k)
    # the grid's own additions first: points the old pool never had an answer near (within 30 s)
    order = sorted(fan, key=lambda t: (any(abs(t - u) <= 30 for u in old), -(fan[t]["views"] or 0)))[:a.n]
    far = [t for t in grid if all(dist(t, k) > FAR for k in key)]
    ctrl = random.Random(a.seed).sample(far, min(a.n, len(far)))
    pts = []
    for i in range(max(len(order), len(ctrl))):
        if i < len(order):
            k = fan[order[i]]
            pts.append({"t": order[i], "set": "fan", "clip": k["title"], "views": k["views"], "clip_s0": win(k)[0], "clip_s1": win(k)[1],
                        "old_answer_within_30s": any(abs(order[i] - u) <= 30 for u in old)})
        if i < len(ctrl):
            pts.append({"t": ctrl[i], "set": "control"})
    Path(a.out).write_text(json.dumps({"seed": a.seed, "grid": len(grid), "fan_in_reach": len(fan), "points": pts}, indent=1))
    print(f"grid {len(grid)} points; {len(fan)} grid points within {WATCH} s of a fan clip; {len(far)} farther than {FAR} s from all")
    for p in pts:
        print(f"  {p['set']:8s} t={p['t']:>6d}" + (f"  {p['views']:>7,} views  clip {p['clip_s0']}-{p['clip_s1']}  old answer near: "
                                                f"{p['old_answer_within_30s']}  {p['clip'][:40]}" if p["set"] == "fan" else ""))


def score(a):
    P = json.loads(Path(a.probe).read_text())["points"]
    got = {}
    for f in Path(a.answers).glob("*.json"):
        try:
            for m in json.loads(f.read_text())["judged"]:
                if isinstance(m.get("score"), (int, float)) and m.get("t_cand") is not None:
                    got[int(float(m["t_cand"]))] = m
        except (ValueError, KeyError):
            pass
    old = json.loads(Path(a.judged).read_text())["judged"]
    watched = sorted((float(m.get("score_alone", m.get("score"))) for m in old
                      if isinstance(m.get("score_alone", m.get("score")), (int, float))), reverse=True)
    cut = watched[19] if len(watched) >= 20 else (watched[-1] if watched else 10)
    fan = [(p, got.get(p["t"])) for p in P if p["set"] == "fan"]
    ctl = [(p, got.get(p["t"])) for p in P if p["set"] == "control"]
    print(f"answered: fan {sum(m is not None for _, m in fan)}/{len(fan)}, control {sum(m is not None for _, m in ctl)}/{len(ctl)}")
    for p, m in fan + ctl:
        if m is None:
            print(f"  {p['set']:8s} t={p['t']:>6d}  NO ANSWER")
            continue
        pk = m.get("t")
        strict = p["set"] == "fan" and pk is not None and p["clip_s0"] - 10 <= float(pk) <= p["clip_s1"] + 10
        print(f"  {p['set']:8s} t={p['t']:>6d}  score {m['score']}  peak {pk}" + (f"  inside the fan clip +-10 s: {strict}" if p["set"] == "fan" else "")
              + f"  | {str(m.get('title'))[:60]}")
    fs = [float(m["score"]) for _, m in fan if m]
    cs = [float(m["score"]) for _, m in ctl if m]
    pairs = [(f, c) for f in fs for c in cs]
    auc = sum(1.0 if f > c else 0.5 if f == c else 0.0 for f, c in pairs) / len(pairs) if pairs else None
    above = sum(f > cut for f in fs)
    # 13 Dec (mentor): confound check. If a raw feature alone separates fan from control points as well as the judge,
    # the judge adds nothing. Features over the span the judge watches (t +- WATCH), all probe points, zero AI calls.
    raw = {}
    if getattr(a, "loud", None) and Path(a.loud).exists():
        pct = json.loads(Path(a.loud).read_text())
        raw["loudness (max percentile in t+-75 s)"] = lambda t: max(pct[max(0, t - WATCH):t + WATCH] or [0])
    if getattr(a, "chat", None) and Path(a.chat).exists():
        ts = sorted(float(c["content_offset_seconds"]) for c in json.loads(Path(a.chat).read_text())["comments"])
        import bisect
        def busiest(t):
            return max((bisect.bisect_left(ts, s + 10) - bisect.bisect_left(ts, s) for s in range(t - WATCH, t + WATCH, 2)), default=0)
        raw["chat (busiest 10 s in t+-75 s)"] = busiest
    best_raw = 0.0
    for name, f in raw.items():
        fv = [f(p["t"]) for p in P if p["set"] == "fan"]
        cv = [f(p["t"]) for p in P if p["set"] == "control"]
        pr = [(x, y) for x in fv for y in cv]
        r = sum(1.0 if x > y else 0.5 if x == y else 0.0 for x, y in pr) / len(pr) if pr else 0.5
        best_raw = max(best_raw, r)
        print(f"raw feature AUC, {name}: {r:.3f}  (fan {fv} | control {cv})")
    print(f"old party top-20 cutoff (20th-highest watched Gemma score): {cut}")
    print(f"AUC fan vs control: {auc if auc is None else round(auc, 3)} over {len(pairs)} pairs; fan points above the cutoff: {above}")
    if raw and auc is not None and auc >= 0.70 and above >= 2 and auc <= best_raw:
        print(f"VERDICT: NO GAIN OVER A RAW FEATURE (judge {auc:.3f} <= best raw {best_raw:.3f})")
        return
    verdict = ("no answers" if auc is None else "KEEP: judge sees the grid's moments" if auc >= 0.70 and above >= 2
               else "HOLD: judge can't convert the grid's reach" if auc <= 0.50 else "INCONCLUSIVE")
    print("VERDICT:", verdict)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("select")
    s.add_argument("--key", required=True); s.add_argument("--cands", required=True); s.add_argument("--judged")
    s.add_argument("--out", required=True); s.add_argument("--n", type=int, default=6); s.add_argument("--seed", type=int, default=20261212)
    c = sub.add_parser("score")
    c.add_argument("--probe", required=True); c.add_argument("--answers", required=True); c.add_argument("--judged", required=True)
    c.add_argument("--loud", help="per-second whole-stream loudness percentiles (ai_pass.py writes <audio>.loud.json)")
    c.add_argument("--chat", help="chat.json: raw chat feature for the confound check")
    a = ap.parse_args()
    {"select": select, "score": score}[a.cmd](a)


if __name__ == "__main__":
    main()
