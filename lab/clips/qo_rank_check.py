"""28 Dec 2026 (Clipping Lab #6): what a quota-out day (judge answers nothing) picks, measured with zero AI.

    python lab/clips/qo_rank_check.py --key twitch.json --size 83 [--chat chat.json] [--cands cands.json] --name japan

Arm A = today's #366 behaviour: the even grid in time order through find.py pick (an empty judge).
Arm B = the grid ranked by recall.fallback_rank (chat burst when there is chat), through the same pick.
--cands = a cands file written by the real recall.py --cands-out (with media), measured through pick as it is.
Strict = a picked second inside the fan clip +-10 s (Clipping Lab rule since 16 Nov); top 10 and top 20 reported.
"""
import argparse, json, math, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "lab" / "clips"))
from lab.clips import recall as r  # noqa: E402
import find as F  # noqa: E402


def run_pick(cands, top):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "j.json").write_text(json.dumps({"model": "none", "judged": []}))
        (tmp / "c.json").write_text(json.dumps(cands))
        F.pick(argparse.Namespace(judged=str(tmp / "j.json"), cands=str(tmp / "c.json"), out=str(tmp / "m.json"),
                                  top=top, gap=60, min_score=0, fill_pct=25))
        return [m["t"] for m in json.loads((tmp / "m.json").read_text())]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", required=True); ap.add_argument("--size", type=int, required=True)
    ap.add_argument("--chat"); ap.add_argument("--cands", action="append", default=[]); ap.add_argument("--name", default="")
    a = ap.parse_args()
    K = json.loads(Path(a.key).read_text())
    key = [k for k in K["key"] if k.get("views")]
    n = int(math.ceil(K["vod"]["duration"] or 0))      # same as recall.main(), so the grid matches production

    def strict(ps, kk):
        return sum(1 for k in key if any(k["offset"] - 10 <= p <= k["offset"] + (k.get("duration") or 30) + 10 for p in ps[:kk]))

    def lenient(ps, kk):   # inside the fan clip +-120 s (the old window; diagnostic only)
        return sum(1 for k in key if any(k["offset"] - 120 <= p <= k["offset"] + (k.get("duration") or 30) + 60 for p in ps[:kk]))

    grid = r.even_grid(a.size, n)
    ts = sorted(t for t, _, _ in r.load_chat(a.chat)) if a.chat else []
    arms = {"A time order (today, #366)": [{"t": t} for t in grid]}
    if ts:
        arms["B fallback_rank, chat burst"] = sorted(r.fallback_rank(grid, ts), key=lambda c: c["t"])
    for i, p in enumerate(a.cands):
        if Path(p).exists():
            cs = json.loads(Path(p).read_text())
            arms[f"C real recall.py cands ({Path(p).name}, by {sorted(cs, key=lambda c: c.get('rank', 0))[0].get('by', '?') if cs else '-'})"] = cs
    out = {}
    for name, cs in arms.items():
        ps = run_pick(cs, 20)
        out[name] = {"strict10": strict(ps, 10), "strict20": strict(ps, 20), "lenient20": lenient(ps, 20),
                     "first3": ps[:3]}
    sat = r.chat_saturation(ts, n)[0] if ts else None
    print("QOCHECK " + json.dumps({"stream": a.name, "key": len(key), "n": n, "grid": len(grid), "chat": len(ts),
                                   "chat_saturated": sat, "arms": out}))


if __name__ == "__main__":
    main()
