"""Proof stage (docs/clips/PROMPT.md §3.4): does the moment finder catch what really went viral?

    python lab/clips/recall.py --key key.json --audio audio.m4a --video low.mp4 [--words words.json] [--chat chat.json] --top 20

The answer key = the fans' own clips of that stream (views + estimated offset). The finder NEVER sees it. Each signal
family alone, then all together, picks its top-N moments; a real hit counts as found when a pick lands inside
[offset - 120 s, offset + duration + 60 s] (clip offsets are estimated from creation time, so the window is generous).
Prints recall by count and by views, and the combined top picks with what was said there (for the AI judge and Franklin).
"""
import argparse, json, sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from studio.clips import signals as S  # noqa: E402


def peaks(score, k, gap=45):
    s, out = score.copy(), []
    for _ in range(k):
        i = int(np.argmax(s))
        if s[i] <= -1e8:
            break
        out.append(i)
        s[max(0, i - gap):i + gap] = -1e9
    return sorted(out)


POOL_FILL = 0.0   # share of the judge's pool kept from the signals; the rest fills the largest gaps. 0 = an evenly spaced grid.
# 6 Dec 2026 (Clipping Lab): 0.5. 11 Dec 2026: 0, because on a fresh gaming stream (TimTheTatman, run 48769625912) the
# 50% gap fill reached 4/11 fan clips (below chance, 5.7) while the even grid reached 9/11; across all four test streams
# the grid reaches 39/45 against the gap fill's 36/45, with no signals at all.


def even_grid(size, n):
    """11 Dec 2026: `size` points evenly spaced over an n-second stream, one in the middle of each equal slice."""
    return [int((i + 0.5) * n / size) for i in range(size)] if size > 0 else []


def fill_gaps(first, size, n):
    """6 Dec 2026: keep the signal picks `first`, then add points one at a time at the middle of the largest gap left
    (a gap at either end of the stream counts double: it is covered from one side only) until the pool has `size`
    points. On 5 Dec an evenly spaced grid of the same size reached more fan clips than the signal pool on gaming and
    party; the signals only won on timing on IRL. This keeps the signals' best picks and the grid's coverage."""
    pts = sorted(set(int(t) for t in first))
    while len(pts) < size:
        edges = [0] + pts + [n]
        best, at = -1.0, None
        for i in range(len(edges) - 1):
            g = edges[i + 1] - edges[i]
            w = 2 * g if (i == 0 or i == len(edges) - 2) else g
            if w > best:
                best, at = w, (edges[i] + edges[i + 1]) // 2
        if at is None or at in pts:
            break
        pts = sorted(pts + [at])
    return pts


CHAT_LAG = 5     # 14 Dec: fixed before the test (every saved run's estimate_lag gave 5 s); not fitted on the fan clips


def busiest(ts, t, watch=75, width=10, step=2):
    """13 Dec 2026: the busiest `width` s of chat inside [t - watch, t + watch): (message count, its start second).
    `ts` = sorted chat message times. On the party probe this separated fan from random grid points at AUC 0.85."""
    import bisect
    best = (0, t)
    for s in range(int(t) - watch, int(t) + watch, step):
        c = bisect.bisect_left(ts, s + width) - bisect.bisect_left(ts, s)
        if c > best[0]:
            best = (c, s)
    return best


TIE_WIDE = 30    # 19 Dec: ties broken by the busiest 30 s around the burst (deterministic), fixed before measuring


def chat_rank(pool, ts, lag=CHAT_LAG, seed=None, gap=30, width=10, order=None):
    """14 Dec 2026 (Clipping Lab): rank the judge's pool by its chat burst, zero AI. Each pool point gets the busiest
    10 s of chat in its +-75 s window; the pick second is the burst's median message minus the chat lag. 19 Dec: ties
    are broken by the chat count of the 30 s centred on that burst (a sustained reaction beats a blip), then by stream
    time; no coin flip. `seed` = the old seeded shuffle of ties (diagnostic only). Picks closer than `gap` s to a
    better-ranked pick are dropped (neighbouring grid points often share one burst). `order` = a given ranking of the
    pool instead of the chat one (the random control). Returns [(pick second, chat count, pool point)] best first."""
    import bisect
    rng = np.random.default_rng(seed) if seed is not None else None
    rows = []
    for t in pool:
        c, s = busiest(ts, t, width=width)
        if c:
            inside = ts[bisect.bisect_left(ts, s):bisect.bisect_left(ts, s + width)]
            pk = int(round(inside[len(inside) // 2] - lag))      # the burst's median message, minus the chat lag
            lo = s + width / 2 - TIE_WIDE / 2
            wide = bisect.bisect_left(ts, lo + TIE_WIDE) - bisect.bisect_left(ts, lo)
        else:
            pk, wide = int(t), 0
        rows.append((pk, c, int(t), rng.random() if rng is not None else (-wide, int(t))))
    if order is None:
        rows.sort(key=lambda r: (-r[1], r[3]))
    else:
        pos = {t: i for i, t in enumerate(order)}
        rows.sort(key=lambda r: pos[r[2]])
    out = []
    for pk, c, t, _ in rows:
        if all(abs(pk - q[0]) >= gap for q in out):
            out.append((pk, c, t))
    return out


CHAT_MIN_BURST = 10   # 28 Dec (reviewer): a chat whose busiest 10 s never reaches 10 messages is too thin to rank by


def fallback_rank(pool, ts=None, fused=None, watch=75, n=None):
    """28 Dec 2026 (Clipping Lab #6): the order a quota-out day uses when the judge answers nothing. The pool is an even
    grid in time order (11 Dec), so 'keep the file order' picked the stream's opening minutes. Rank instead by the chat
    burst when the chat isn't saturated (chat_rank + the 16 Dec gate, zero AI), else by the fused signals' best second
    within +-watch s, else by the (saturated) chat, else by time. 28 Dec test: chat burst on saturated chat (Kai's party)
    fell below time order, so saturated chat goes to the signals, as the gate already does on normal days. Returns one
    dict per pool point, best first: {"t": pool point, "rank": 0.., "pick": the second to cut around, "by": "chat" |
    "signals" | "time"}."""
    pool = [int(t) for t in pool]
    ts = sorted(ts or [])
    has_fused = fused is not None and len(fused) > 0
    n = n or (len(fused) if has_fused else (max(pool) + watch if pool else 0))
    sat, _, _, mx, _ = chat_saturation(ts, n) if ts else (True, 0, 0, 0, 0)
    if ts and mx >= CHAT_MIN_BURST and (not has_fused or not sat):
        kept = chat_rank(pool, ts)
        seen = {t for _, _, t in kept}
        rows = [(max(0, pk), t, "chat") for pk, _, t in kept] + [(t, t, "chat") for t in sorted(pool) if t not in seen]
    elif has_fused:
        f, scored = np.asarray(fused, float), []
        for t in pool:
            lo, hi = max(0, t - watch), min(len(f), t + watch + 1)
            i = lo + int(np.argmax(f[lo:hi])) if hi > lo else t
            scored.append((-(float(f[i]) if hi > lo else -1e9), t, i))
        rows, dup = [], []
        for _, t, i in sorted(scored):      # neighbouring points can share one best second: keep it once, like chat_rank
            (rows if all(abs(i - q[0]) >= 30 for q in rows) else dup).append((i, t, "signals"))
        rows += [(t, t, "signals") for _, t, _ in sorted(dup, key=lambda d: d[1])]
    else:
        rows = [(t, t, "time") for t in sorted(pool)]
    return [{"t": t, "rank": r, "pick": int(pk), "by": by} for r, (pk, t, by) in enumerate(rows)]


SAT_MEDIAN, SAT_P95 = 0.6, 0.9   # 16 Dec: fixed with the mentor before any holdout was downloaded


def chat_saturation(ts, n, watch=75):
    """16 Dec 2026 (Clipping Lab): is this stream's chat replay saturated? Tiles the stream with t +- 75 s windows (one
    every 150 s, independent of the pool), takes each window's busiest 10 s of chat, and calls the chat saturated when
    median/max >= 0.6 or p95/max >= 0.9 (a flat ceiling: Kai's replay holds 126-138 messages almost everywhere, 14 Dec).
    Returns (saturated, median/max, p95/max, max count, windows)."""
    cs = [busiest(ts, t, watch=watch)[0] for t in range(watch, max(watch + 1, n - watch), 2 * watch)]
    mx = max(cs) if cs else 0
    if not mx:
        return True, 0.0, 0.0, 0, len(cs)
    med, p95 = float(np.median(cs)) / mx, float(np.percentile(cs, 95)) / mx
    return (med >= SAT_MEDIAN or p95 >= SAT_P95), med, p95, mx, len(cs)


def chat_check(key_path, chat_path, size, seeds=20):
    """19 Dec 2026 (Clipping Lab): the gated chat ranking measured from a saved key and chat alone (zero AI, no media).
    Grid = `size` evenly spaced points (the size the saved run's pool had). Strict = a pick inside the fan clip +-10 s.
    Reports the gate, the fixed tie-break, the old seeded tie-shuffle over `seeds` seeds, and a random ranking."""
    K = json.loads(Path(key_path).read_text())
    key = [k for k in K["key"] if k.get("views")]
    n = int(np.ceil(K["vod"]["duration"] or 0))      # same as main(), so the grid matches the harness
    ts = sorted(t for t, _, _ in load_chat(chat_path))
    grid = even_grid(size, n)

    def strict(pk, kk):
        return sum(1 for k in key if any(k["offset"] - 10 <= p <= k["offset"] + (k.get("duration") or 30) + 10
                                         for p in pk[:kk]))
    sat, med, p95, mx, nw = chat_saturation(ts, n)
    fixed = [r[0] for r in chat_rank(grid, ts)]
    shuf = [[r[0] for r in chat_rank(grid, ts, seed=sd)] for sd in range(seeds)]
    rnd = [[r[0] for r in chat_rank(grid, ts, order=list(np.random.default_rng(1000 + sd).permutation(grid)))]
           for sd in range(seeds)]
    sh10 = [strict(x, 10) for x in shuf]
    return {"key": len(key), "n": n, "grid": len(grid), "chat": len(ts), "saturated": bool(sat),
            "median_max": round(med, 3), "p95_max": round(p95, 3), "max": int(mx),
            "fixed": [strict(fixed, 10), strict(fixed, 20)],
            "seeded_tie_strict10": {"seed0": sh10[0] if sh10 else None, "median": float(np.median(sh10)) if sh10 else None,
                                    "min": min(sh10) if sh10 else None, "max": max(sh10) if sh10 else None},
            "random_strict10": round(float(np.mean([strict(x, 10) for x in rnd])), 2) if rnd else None}


PEAK_SEP, PEAK_EDGE = 150, 120   # 30 Dec: fixed with the mentor before the run (150 s = the judge's +-75 s window)


def chat_peaks(ts, n, k=10, sep=PEAK_SEP, edge=PEAK_EDGE, width=10, step=2, lag=CHAT_LAG, users=None):
    """30 Dec 2026 (Clipping Lab #2): the busiest chat bursts of the WHOLE stream, no grid. 29 Dec showed chat_rank on
    the even grid only searches +-75 s around points 220-330 s apart, so its strict top 10 swings with the grid size
    alone (drlupo 2-9). Here a `width` s window slides over the whole stream in `step` s; bursts are taken greedily,
    best first, at least `sep` s apart, none in the first or last `edge` s. Pick second = the burst's median message
    minus the chat lag (as chat_rank). Ties: the busier 30 s around the burst, then stream time. `users` (optional,
    parallel to ts): count unique chatters per window instead of messages. Returns [(pick second, count)] best first."""
    import bisect
    ts = list(ts)
    if not ts:
        return []
    rows = []
    for s in range(int(edge), int(max(edge, n - edge - width)) + 1, step):
        a, b = bisect.bisect_left(ts, s), bisect.bisect_left(ts, s + width)
        c = len(set(users[a:b])) if users is not None else b - a
        if not c:
            continue
        lo = s + width / 2 - TIE_WIDE / 2
        wide = bisect.bisect_left(ts, lo + TIE_WIDE) - bisect.bisect_left(ts, lo)
        rows.append((c, wide, s, a, b))
    rows.sort(key=lambda r: (-r[0], -r[1], r[2]))
    out = []
    for c, _, s, a, b in rows:
        pk = int(round(ts[a + (b - a) // 2] - lag))
        if all(abs(pk - q[0]) >= sep for q in out):
            out.append((max(0, pk), c))
            if len(out) >= k:
                break
    return out


def peaks_check(key_path, chat_path, seps=(60, 100, 150, 200, 300), seeds=200):
    """30 Dec 2026: strict top 10 of chat_peaks over several separations, raw messages and the spam-filtered arm
    (no '!' commands, unique chatters), against random picks (same edge guard and separation). Zero AI, no media."""
    K = json.loads(Path(key_path).read_text())
    key = [k for k in K["key"] if k.get("views")]
    n = int(np.ceil(K["vod"]["duration"] or 0))
    d = json.loads(Path(chat_path).read_text())
    msgs = []
    for m in d if isinstance(d, list) else d.get("comments", []):
        t = m.get("time_in_seconds", m.get("content_offset_seconds"))
        if t is None:
            continue
        body = m.get("message")
        body = body.get("body", "") if isinstance(body, dict) else str(body or "")
        who = (m.get("commenter") or {}).get("name") or (m.get("author") or {}).get("name") or ""
        msgs.append((float(t), body, who))
    msgs.sort(key=lambda x: x[0])
    ts = [t for t, _, _ in msgs]
    flt = [(t, w) for t, b, w in msgs if not b.lstrip().startswith("!")]
    named = sum(1 for _, _, w in msgs if w)

    def strict(pk):
        return sum(1 for k in key if any(k["offset"] - 10 <= p <= k["offset"] + (k.get("duration") or 30) + 10 for p in pk[:10]))
    raw = {s: strict([p for p, _ in chat_peaks(ts, n, sep=s)]) for s in seps}
    spam = ({s: strict([p for p, _ in chat_peaks([t for t, _ in flt], n, sep=s, users=[w for _, w in flt])]) for s in seps}
            if named > 0.9 * len(msgs) else None)
    rnd = {}
    for s in seps:
        vals = []
        for sd in range(seeds):
            g = np.random.default_rng(5000 + sd)
            pk = []
            for t in g.uniform(PEAK_EDGE, n - PEAK_EDGE, 400):
                if all(abs(t - q) >= s for q in pk):
                    pk.append(t)
                if len(pk) == 10:
                    break
            vals.append(strict(pk))
        rnd[s] = round(float(np.mean(vals)), 2)
    sat = chat_saturation(ts, n)
    return {"key": len(key), "n": n, "chat": len(ts), "named": named, "saturated": bool(sat[0]),
            "raw": raw, "spam_filtered": spam, "random": rnd}


def zz(x):
    return S.z(np.asarray(x, float))


def load_chat(p):
    if not p or not Path(p).exists():
        return []
    d = json.loads(Path(p).read_text())
    out = []
    for m in d if isinstance(d, list) else d.get("comments", []):
        t = m.get("time_in_seconds", m.get("content_offset_seconds"))
        txt = m.get("message") or (m.get("message", {}) if isinstance(m.get("message"), dict) else "")
        if isinstance(txt, dict):
            txt = txt.get("body", "")
        if t is not None:
            out.append((float(t), "", str(txt)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", required=True); ap.add_argument("--audio", required=True); ap.add_argument("--video")
    ap.add_argument("--words"); ap.add_argument("--chat"); ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--out", default="recall_result.json")
    ap.add_argument("--eyes", help="AI eyes moments (lab/clips/ai_pass.py eyes)")
    ap.add_argument("--judged", help="AI judge scores (lab/clips/ai_pass.py judge); adds the final finder")
    ap.add_argument("--cands-out", help="write the candidates for the AI judge here (ALL top 40 + strong eyes moments)")
    ap.add_argument("--pool-arms", action="store_true", help="6 Dec: the judge's candidate pool side by side (signals only, "
                    "signals + gap fill at 30/50/70%%, an even grid of the same size, and chance)")
    ap.add_argument("--chat-rank", action="store_true", help="14 Dec: rank the even-grid pool by chat burst (zero AI) "
                    "against today's ranking and a random ranking of the same pool; strict = pick inside the fan clip +-10 s")
    ap.add_argument("--cands", help="23 Nov: the candidates the judge was given; the ones it did not answer keep a place "
                                    "(scored at a percentile of the answered scores) instead of vanishing")
    a = ap.parse_args()
    K = json.loads(Path(a.key).read_text())
    key = [k for k in K["key"] if k.get("views")]
    n = int(np.ceil(K["vod"]["duration"]))
    cv = {k: np.pad(v, (0, max(0, n - len(v))))[:n] for k, v in S.audio_curves(a.audio).items()}
    if a.video and Path(a.video).exists():
        cv.update(S.video_curves(a.video, n))
    words = json.loads(Path(a.words).read_text())["words"] if a.words and Path(a.words).exists() else []
    cv.update(S.text_curves(words, n))
    chat = load_chat(a.chat)
    if chat:
        cv.update(S.chat_curves(chat, n))
        lag, share = S.estimate_lag(cv["chat_rate"], cv["audio_burst"])
        print(f"chat: {len(chat):,} messages, lag {lag} s (matched {share:.0%} of chat bursts to a loud moment)")
        for k in ("chat_rate", "chat_short", "chat_emote", "chat_dup"):
            cv[k] = S.shift_back(cv[k], lag)
    pic = [k for k in cv if k not in ("audio_db", "audio_burst", "bright_hi", "cues", "speech") and not k.startswith("chat")]
    fams = {
        "audio (loudness, screams, laughter)": zz(cv["audio_burst"]) + 0.6 * zz(cv["bright_hi"]),
        "speech cues (transcript)": zz(cv["cues"]) + 0.3 * zz(cv["speech"]),
    }
    if pic:
        fams["picture change (low quality video)"] = sum(zz(cv[k]) for k in pic)
    if chat:
        fams["chat (speed, emotes, copy-paste waves)"] = zz(cv["chat_rate"]) + zz(cv["chat_emote"]) + 0.5 * zz(cv["chat_dup"])
    eyes = json.loads(Path(a.eyes).read_text())["moments"] if a.eyes and Path(a.eyes).exists() else []
    if eyes:
        ec = np.zeros(n)
        for m in eyes:
            i = int(m["t"])
            if 0 <= i < n:
                ec[max(0, i - 4):i + 5] = np.maximum(ec[max(0, i - 4):i + 5], m["score"])
        fams["AI eyes (vision on low-res frames)"] = ec
    fams["ALL TOGETHER"] = sum(np.clip(v if not k.startswith("AI eyes") else (v - 5), -2, 6) for k, v in fams.items())
    # HighlightMiner's idea (scoring.py): a bonus when independent families fire together (13 Nov 2026, measured here
    # side by side with ALL TOGETHER before it replaces anything)
    fire = []
    for k, v in fams.items():
        if k == "ALL TOGETHER":
            continue
        x = (v - 5) if k.startswith("AI eyes") else v
        hit = (x > (1.5 if not k.startswith("AI eyes") else 2)).astype(float)
        fire.append(np.convolve(hit, np.ones(9), "same") > 0)       # fired within +-4 s
    together = np.sum(fire, axis=0) if fire else np.zeros(n)
    fams["ALL + AGREEMENT BONUS"] = fams["ALL TOGETHER"] + 1.5 * (together >= 2) + 1.5 * (together >= 3)
    def signal_order():
        # signals are for RECALL, the judge for PRECISION: the judge sees what ANY signal flags, not only the fused top
        pool = list(peaks(fams["ALL TOGETHER"], 30)) + list(peaks(fams["ALL + AGREEMENT BONUS"], 20))
        for name, sc in fams.items():
            if not name.startswith("ALL"):
                pool += peaks(sc, 12)
        pool += [int(m["t"]) for m in sorted(eyes, key=lambda m: -m["score"]) if m["score"] >= 7][:40]
        out = []
        for t in pool:                      # first come first kept (fused, then each family, then eyes), 30 s apart
            if all(abs(t - c) > 30 for c in out):
                out.append(t)
        return out                          # in order of priority (not sorted)

    def make_pool(f=POOL_FILL):
        order = signal_order()
        if f >= 1:
            return sorted(order)
        if f <= 0:
            return even_grid(len(order), n)   # 11 Dec: the signals still set the pool's size, not where it goes
        return fill_gaps(order[:int(round(f * len(order)))], len(order), n)

    if a.cands_out:
        cands = make_pool()
        # 28 Dec: each candidate also carries its quota-out rank (find.py pick uses it only if the judge answers nothing)
        fr = {c["t"]: c for c in fallback_rank(cands, [t for t, _, _ in chat], fams["ALL TOGETHER"], n=n)}
        Path(a.cands_out).write_text(json.dumps([{"t": t, **{k: v for k, v in fr[int(t)].items() if k != "t"}} for t in cands]))
        print(f"quota-out fallback order: by {fr[int(cands[0])]['by'] if cands else '-'}")
        print(f"candidates for the AI judge: {len(cands)} " + (f"(an even grid, one every {n / max(1, len(cands)):.0f} s)" if POOL_FILL <= 0 else f"({POOL_FILL:.0%} from the signals, the rest fill the largest gaps)"))
    judged = json.loads(Path(a.judged).read_text())["judged"] if a.judged and Path(a.judged).exists() else []
    # 16 Nov: when the judge says where the payoff really is ("peak"), the pick goes there, not to the candidate's t
    for m in judged:
        try:
            if "t_cand" not in m and m.get("peak") is not None and abs(float(m["peak"]) - float(m["t"])) <= 120:
                m["t_cand"], m["t"] = m["t"], float(m["peak"])
        except (TypeError, ValueError, KeyError):
            pass
    if judged:
        jc = np.full(n, -1e9)
        allz = fams["ALL TOGETHER"]
        for m in judged:
            try:
                i, sc = int(float(m["t"])), float(m["score"])
            except (TypeError, ValueError, KeyError):
                continue
            if 0 <= i < n:
                jc[i] = sc * 10 + float(allz[i])
        fams["ALL + AI JUDGE"] = jc
        # 23 Nov (Clipping Lab): a candidate the judge never answered (429, quota) used to vanish from the ranking, so
        # lost quota became lost recall. Keep it at its signal second, scored at a percentile of the answered scores.
        given = [int(float(c["t"])) for c in json.loads(Path(a.cands).read_text())] if a.cands and Path(a.cands).exists() else []
        answered_t = set()
        for m in judged:
            for key_ in ("t_cand", "t"):
                try:
                    answered_t.add(int(float(m[key_])))
                except (TypeError, ValueError, KeyError):
                    pass
        lost = [t for t in given if all(abs(t - u) > 1 for u in answered_t)]
        scores = [float(m["score"]) for m in judged if isinstance(m.get("score"), (int, float))]
        if given:
            print(f"judge answered {len(given) - len(lost)} of {len(given)} candidates ({1 - len(lost) / len(given):.0%}); "
                  f"{len(lost)} unanswered")
        if lost and scores:
            for pct in (50, 25):
                fill = float(np.percentile(scores, pct))
                jf = jc.copy()
                for t in lost:
                    if 0 <= t < n and jf[t] < -1e8:
                        jf[t] = fill * 10 + float(allz[t])
                fams[f"ALL + AI JUDGE + UNANSWERED p{pct}"] = jf
                print(f"unanswered candidates scored {fill:.2f} (p{pct} of the answered scores)")
    total_views = sum(k["views"] for k in key)

    def found(pk, k):
        return any(k["offset"] - 120 <= p <= k["offset"] + (k.get("duration") or 30) + 60 for p in pk)

    res = {}
    print(f"\nAnswer key: {len(key)} fan clips of '{K['vod'].get('title')}' ({n/3600:.1f} h). Each finder picks its top {a.top}.\n")
    print(f"{'finder':40s} {'hits found':>11s} {'share of views':>15s}")
    for name, sc in fams.items():
        pk = peaks(sc, a.top)
        hit = [k for k in key if found(pk, k)]
        res[name] = {"found": len(hit), "of": len(key), "view_share": round(sum(k['views'] for k in hit) / max(1, total_views), 3), "picks": pk}
        print(f"{name:40s} {len(hit):>4d} of {len(key):<4d} {res[name]['view_share']:>14.0%}")
    best = "ALL + AI JUDGE" if judged else "ALL TOGETHER"
    allpk = res[best]["picks"]
    # how close each signal came: the percentile of its best second inside each fan clip's window (100 = the stream's peak)
    print("\nHow strongly each signal fired on each fan clip (percentile of its best second in the clip's window):")
    print("  " + " ".join(f"{n.split(' (')[0][:9]:>9s}" for n in fams) + "  clip")
    for k in sorted(key, key=lambda k: -k["views"]):
        lo, hi = max(0, k["offset"] - 30), min(n, k["offset"] + (k.get("duration") or 30) + 15)
        row = []
        for name, sc in fams.items():
            v = sc[lo:hi].max() if hi > lo else -1e9
            row.append(f"{100 * (sc < v).mean():>9.0f}" if v > -1e8 else f"{'-':>9s}")
        print("  " + " ".join(row) + f"  {k['views']:>6,} {k['title'][:40]}")
    if judged:
        for fin in [f for f in fams if f.startswith("ALL + AI JUDGE")]:
            print(f"\n{fin} by number of picks (a 3 h IRL stream can carry 20-40 Shorts):")
            for kk in (10, 20, 30, 40, 60):
                pk = peaks(fams[fin], kk)
                hit = [k for k in key if found(pk, k)]
                exact = [k for k in key if any(k["offset"] - 10 <= p <= k["offset"] + (k.get("duration") or 30) + 10 for p in pk)]
                print(f"  top {kk:>2}: {len(hit):>2} of {len(key)} fan clips, {sum(k['views'] for k in hit)/max(1,total_views):.0%} of their views"
                      f"  | exact (pick inside the clip +-10 s): {len(exact)}, {sum(k['views'] for k in exact)/max(1,total_views):.0%}")
        # 16 Nov: did the judge actually WATCH the fan's moment? It watches [t-60, t+30] around its candidate t.
        print("\nDid the judge's 90 s window contain the fan clip? (fan clip span vs the window of its best candidate)")
        for k in sorted(key, key=lambda k: -k["views"]):
            s0, s1 = k["offset"], k["offset"] + (k.get("duration") or 30)
            inw = [m for m in judged if m.get("t") is not None and k["offset"] - 120 <= float(m["t"]) <= s1 + 60]
            if not inw:
                print(f"  {k['views']:>7,}  {k['title'][:40]:40s} no candidate near it"); continue
            m = max(inw, key=lambda m: float(m.get("score") or 0))
            t = float(m["t"])
            if "t_cand" in m:      # new judge: watched t_cand +- 75 s and named the peak
                tc = float(m["t_cand"]); w0, w1 = tc - 75, tc + 75
                hit = s0 - 10 <= t <= s1 + 10
                print(f"  {k['views']:>7,}  {k['title'][:40]:40s} clip {s0:.0f}-{s1:.0f}  watched {w0:.0f}-{w1:.0f}  peak {t:.0f} "
                      f"{'INSIDE the fan clip' if hit else 'outside'}; score {m.get('score')}")
                continue
            w0, w1 = t - 60, t + 30
            cov = max(0.0, min(s1, w1) - max(s0, w0)) / max(1, s1 - s0)
            print(f"  {k['views']:>7,}  {k['title'][:40]:40s} clip {s0:.0f}-{s1:.0f}  judged t={t:.0f} window {w0:.0f}-{w1:.0f}  "
                  f"covers {cov:.0%} of the clip; {len(inw)} candidates near it")
        order = sorted(((float(m["score"]), int(float(m["t"]))) for m in judged if isinstance(m.get("score"), (int, float)) and m.get("t") is not None), reverse=True)
        print("\nWhere the judge put each fan clip (its best-scored candidate inside the clip's window):")
        for k in sorted(key, key=lambda k: -k["views"]):
            inwin = [(i + 1, sc, t) for i, (sc, t) in enumerate(order) if k["offset"] - 120 <= t <= k["offset"] + (k.get("duration") or 30) + 60]
            r = f"rank {inwin[0][0]} of {len(order)}, score {inwin[0][1]}" if inwin else "never reached the judge"
            print(f"  {k['views']:>7,}  {k['title'][:45]:45s} {r}")
    if a.pool_arms:
        def score(hits):
            return f"{len(hits):>2}/{len(key)} {sum(k['views'] for k in hits) / max(1, total_views):>4.0%}"

        def near(pool, k, m):
            return any(k["offset"] - m <= t <= k["offset"] + (k.get("duration") or 30) + m for t in pool)
        print("\n================ POOL ARMS (6 Dec; same saved signals, zero AI calls) ================")
        print("watch = a candidate within 75 s of the fan clip (the judge watches t +- 75 s); close = within 30 s")
        whole = make_pool(1.0)
        m = len(whole)
        pools = {"signals only (5 Dec)": whole}
        for f in (0.3, 0.5, 0.7):
            pools[f"signals {f:.0%} + fill gaps" + (" (chosen)" if f == POOL_FILL else "")] = make_pool(f)
        pools[f"even grid, {m}" + (" (chosen)" if POOL_FILL <= 0 else "")] = even_grid(m, n)
        for nm, pool in pools.items():
            gap = max(np.diff([0] + sorted(pool) + [n]))
            print(f"  POOL  {nm:32s} {len(pool):>3} candidates ({len(pool) / (n / 3600):.0f}/h, largest gap {gap} s); "
                  f"watch {score([k for k in key if near(pool, k, 75)])}; close {score([k for k in key if near(pool, k, 30)])}")
        sp = n / m   # chance: a random point every sp seconds lands in a clip's window with p = window / spacing
        for lab, mm in (("watch", 75), ("close", 30)):
            ch = sum(min(1.0, ((k.get("duration") or 30) + 2 * mm) / sp) for k in key)
            print(f"  CHANCE {lab}: {ch:.1f}/{len(key)} expected from random points at this pool size (spacing {sp:.0f} s)")
    if a.chat_rank:
        print("\n================ CHAT-BURST RANKING OF THE GRID POOL (14 Dec; zero AI calls) ================")
        grid = even_grid(len(signal_order()), n)

        def strict(pk, k, sh=0):
            return any(k["offset"] - 10 <= p - sh <= k["offset"] + (k.get("duration") or 30) + 10 for p in pk)

        def count(pk, kk, fn=strict, sh=0):
            hits = [k for k in key if (fn(pk[:kk], k, sh) if fn is strict else fn(pk[:kk], k))]
            return len(hits), sum(k["views"] for k in hits) / max(1, total_views)
        raw = []
        if a.chat and Path(a.chat).exists():
            raw = chat
        all_ts = sorted(t for t, _, _ in raw)
        react_ts = sorted(t for t, _, m in raw if not m.strip().startswith("!") and (
            any(w in S.EMOTES for w in S._norm(m).split()) or (m.isupper() and len(m) > 1)))
        prod = next((f for f in ("ALL + AI JUDGE + UNANSWERED p25", "ALL + AI JUDGE", "ALL TOGETHER") if f in fams), None)
        print(f"grid pool {len(grid)} points (one every {n / max(1, len(grid)):.0f} s); chat {len(all_ts):,} messages, "
              f"reaction-only {len(react_ts):,}; lag {CHAT_LAG} s fixed; today's ranking = {prod}")
        rows = {}
        if prod:
            ppk = peaks(fams[prod], 20)
            # peaks() returns sorted seconds; rank them by score for a top-10 cut
            ppk = sorted(ppk, key=lambda i: -fams[prod][i])
            rows["today's ranking (" + prod + ")"] = ppk
        ranked = chat_rank(grid, all_ts)
        rows["A chat burst (all messages) [decides]"] = [r[0] for r in ranked]
        rows["B chat burst, reactions only [diagnostic]"] = [r[0] for r in chat_rank(grid, react_ts)]
        sat, med, p95, mx, nw = chat_saturation(all_ts, n)
        print(f"GATE chat {'SATURATED' if sat else 'not saturated'}: median/max {med:.2f} (>= {SAT_MEDIAN}), p95/max {p95:.2f} "
              f"(>= {SAT_P95}), max {mx} messages in 10 s, {nw} windows -> "
              f"{'keep today' + chr(39) + 's ranking' if sat else 'rank by chat burst'}")
        if prod or not sat:
            rows["G gated (chat burst unless saturated) [default since 19 Dec]"] = (
                rows["A chat burst (all messages) [decides]"] if not sat else rows["today's ranking (" + prod + ")"])
        print(f"{'ranking':52s} {'strict 10':>12s} {'strict 20':>12s} {'lenient 10':>11s} {'lenient 20':>11s}")
        out = {}
        for nm, pk in rows.items():
            s10, s20, l10, l20 = count(pk, 10), count(pk, 20), count(pk, 10, found), count(pk, 20, found)
            out[nm] = [s10[0], s20[0], l10[0], l20[0]]
            print(f"  {nm:50s} {s10[0]:>2}/{len(key)} {s10[1]:>4.0%}   {s20[0]:>2}/{len(key)} {s20[1]:>4.0%}   "
                  f"{l10[0]:>2}/{len(key)} {l10[1]:>4.0%}  {l20[0]:>2}/{len(key)} {l20[1]:>4.0%}")
        rnd = {"chat pick second": [], "grid second": []}
        for sd in range(20):
            o = list(np.random.default_rng(1000 + sd).permutation(grid))
            r1 = [r[0] for r in chat_rank(grid, all_ts, order=o)]
            rnd["chat pick second"].append((count(r1, 10)[0], count(r1, 20)[0]))
            rnd["grid second"].append((count(o, 10)[0], count(o, 20)[0]))
        for nm, v in rnd.items():
            v = np.array(v, float)
            print(f"  random ranking of the grid, {nm:22s} (20 seeds): strict 10 mean {v[:, 0].mean():.1f} "
                  f"(range {v[:, 0].min():.0f}-{v[:, 0].max():.0f}); strict 20 mean {v[:, 1].mean():.1f}")
        A = rows["A chat burst (all messages) [decides]"]
        print("  diagnostic, A with the pick moved earlier: " + "; ".join(
            f"-{sh} s strict 10 {count(A, 10, strict, sh)[0]}, strict 20 {count(A, 20, strict, sh)[0]}" for sh in (5, 10)))
        cs = [r[1] for r in ranked]
        print(f"  ties: {len(cs) - len(set(cs))} of {len(cs)} kept picks share a chat count with another; zero-chat picks "
              f"{sum(1 for c in cs if c == 0)}")
        q = [0, 0, 0, 0]
        for p in A[:10]:
            q[min(3, int(4 * p / max(1, n)))] += 1
        print(f"  where A's top 10 fall in the stream (quarters): {q}")
        print("  A's top 10: " + ", ".join(f"{p // 3600}:{p % 3600 // 60:02d}:{p % 60:02d} ({c})" for p, c, _ in ranked[:10]))
        print("CHATRANK " + json.dumps({"rows": out, "gate": {"saturated": sat, "median_max": round(med, 3),
                                                                "p95_max": round(p95, 3), "max": mx}, "random_strict10": float(np.mean([x[0] for x in rnd['chat pick second']])),
                                         "random_strict20": float(np.mean([x[1] for x in rnd['chat pick second']]))}))
    print(f"\nPer fan clip (found by {best}?):")
    for k in sorted(key, key=lambda k: -k["views"]):
        print(f"  {'YES' if found(allpk, k) else 'no '}  {k['views']:>7,} views  @{k['offset']//60:>3d}:{k['offset']%60:02d}  {k['title'][:60]}")
    print(f"\nTop picks of {best} with what was said (new finds marked NEW):")
    jmap = {int(float(m["t"])): m for m in judged if m.get("t") is not None}
    picks = []
    for p in allpk:
        said = " ".join(w["w"] for w in words if p - 20 <= w["start"] <= p + 10)[:220]
        new = not any(k["offset"] - 120 <= p <= k["offset"] + (k.get("duration") or 30) + 60 for k in key)
        j = jmap.get(p, {})
        picks.append({"t": p, "new": new, "said": said, "judge": j})
        print(f"  {'NEW' if new else 'hit'} @{p//3600}:{p%3600//60:02d}:{p%60:02d}  " + (f"[{j.get('score')}] {j.get('title')} | " if j else "") + said)
    Path(a.out).write_text(json.dumps({"vod": K["vod"], "results": res, "picks": picks}, indent=1))


if __name__ == "__main__":
    main()
