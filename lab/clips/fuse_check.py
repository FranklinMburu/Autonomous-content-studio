"""23 Dec 2026 (Clipping Lab): does fusing the judge with Kai's full chat rank better? Zero AI, no media.

For each saved stream folder (recall-key artifact: twitch.json key, chat.json replay, judged.json, cands.json) and its
full IRC chat (lab/clips/irc_chat.py), prints:
  REPRO    today's judge ranking rebuilt from the saved answers (must match the logged 1/12, 3/12 and 4/10, 7/10)
  CEILING  how many fan clips any judge pick lands in (+-10 s): fusion only reorders picks, so the bar needs >= 7
  GATE     the production gate on the replay chat (fusion applies only where it is saturated)
  ARMS     strict top 10 / top 20: judge, full-chat burst on the grid, fused (full chat) [decides], fused (replay) [diag]
  RANDOM   random orders of the judge's picks, the same seeds on every stream: mean and p95 of the summed strict top 10
Bar fixed before the run (Clipping Improvement Log, 23 Dec): party + Japan strict top 10 >= 7, Japan >= 4, party >= 2.
    python lab/clips/fuse_check.py party=prev_party:party_irc.json:73 japan=prev_japan:japan_irc.json:83
"""
import glob, json, sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from lab.clips import recall as r   # noqa: E402


def strict(key, pk, kk):
    hits = [k for k in key if any(k["offset"] - 10 <= p <= k["offset"] + (k.get("duration") or 30) + 10 for p in pk[:kk])]
    return len(hits), hits


def one(name, folder, irc, size, seeds=200):
    f = lambda pat: next(iter(glob.glob(f"{folder}/**/{pat}", recursive=True)), None)
    K = json.loads(Path(f("twitch.json")).read_text())
    key = [k for k in K["key"] if k.get("views")]
    n = int(np.ceil(K["vod"]["duration"] or 0))
    judged = json.loads(Path(f("judged.json")).read_text())["judged"]
    cands = json.loads(Path(f("cands.json")).read_text())
    rep = sorted(t for t, _, _ in r.load_chat(f("chat.json")))
    full = sorted(t for t, _, _ in r.load_chat(irc)) if irc and Path(irc).exists() else []
    order = r.judge_order(judged, cands, n)
    out = {"key": len(key), "picks": len(order), "replay_msgs": len(rep), "irc_msgs": len(full)}
    out["ceiling"] = strict(key, order, len(order))[0]
    sat = r.chat_saturation(rep, n)
    out["gate_replay_saturated"] = bool(sat[0])
    arms = {"judge (today)": order}
    if full:
        arms["full-chat burst on the grid"] = [x[0] for x in r.chat_rank(r.even_grid(size, n), full)]
        arms["FUSED judge + full chat [decides]"] = r.fuse_rank(order, full)
    arms["fused judge + replay chat [diagnostic]"] = r.fuse_rank(order, rep)
    out["arms"] = {}
    for nm, pk in arms.items():
        s10, h10 = strict(key, pk, 10)
        s20, _ = strict(key, pk, 20)
        out["arms"][nm] = [s10, s20]
        print(f"ARM {name:6s} {nm:42s} strict 10 {s10:>2}/{len(key)}  strict 20 {s20:>2}/{len(key)}  "
              f"top-10 hits: {', '.join(str(k['views']) + ' ' + k['title'][:28] for k in h10)}")
    rnd = [strict(key, list(np.random.default_rng(2000 + sd).permutation(order)), 10)[0] for sd in range(seeds)]
    out["random_strict10"] = rnd
    return out


def main():
    res = {}
    for arg in sys.argv[1:]:
        name, spec = arg.split("=", 1)
        folder, irc, size = spec.split(":")
        res[name] = one(name, folder, irc, int(size))
        o = res[name]
        print(f"REPRO {name} judge strict 10/20 = {o['arms']['judge (today)']}  | CEILING {o['ceiling']}/{o['key']} "
              f"of {o['picks']} picks | GATE replay {'SATURATED' if o['gate_replay_saturated'] else 'not saturated'} | "
              f"chat replay {o['replay_msgs']:,}, full IRC {o['irc_msgs']:,}")
    tot = np.sum([res[s]["random_strict10"] for s in res], axis=0)
    print(f"RANDOM sum strict 10 over {', '.join(res)}: mean {tot.mean():.2f}, p95 {np.percentile(tot, 95):.1f}")
    D = "FUSED judge + full chat [decides]"
    if all(D in res[s]["arms"] for s in res):
        p, j = res.get("party"), res.get("japan")
        fs = sum(res[s]["arms"][D][0] for s in res)
        ok = p and j and fs >= 7 and j["arms"][D][0] >= 4 and p["arms"][D][0] >= 2 and sum(res[s]["ceiling"] for s in res) >= 7
        print(f"BAR fused sum {fs} (>= 7), Japan {j['arms'][D][0] if j else '-'} (>= 4), party {p['arms'][D][0] if p else '-'} "
              f"(>= 2) -> {'KEEP' if ok else 'DROP'}")
    else:
        print("BAR void: no full IRC chat for every stream")
    print("FUSECHECK " + json.dumps({s: {k: v for k, v in o.items() if k != "random_strict10"} for s, o in res.items()}))


if __name__ == "__main__":
    main()
