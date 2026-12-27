"""Lab test (27 Dec 2026, Clipping Lab #6): does a Short still get made when the AI editor gets no answer (free quota
spent)? Runs one moment through shorts.one() twice on the same downloaded section: first with the code before the fix
(--before, a copy of the old shorts.py), then with today's code. The editor always gets no answer; the reviewer is
real (one call) so the fallback cut's quality can be compared with the editor cuts. Nothing is published.

    python lab/clips/quota_out.py --config lab/clips/ab_kai.json --only 1 --before lab/clips/shorts_before.py --out qo
"""
import argparse, importlib.util, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "lab" / "clips"))
import ai_pass as AI  # noqa: E402
from studio.clips.__main__ import bar  # noqa: E402

REAL = AI.call
STATS = {"editor_blocked": 0, "reviewer_calls": 0}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def gated(editor_head, reviewer):
    def call(model, parts, *k, **kw):
        text = (parts[0].get("text") or "") if parts else ""
        if text.startswith(editor_head):
            STATS["editor_blocked"] += 1
            return None                       # the quota-out day: the editor gets no answer
        if not reviewer:
            return None
        STATS["reviewer_calls"] += 1
        return REAL(model, parts, *k, **kw)
    return call


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True); ap.add_argument("--only", type=int, required=True)
    ap.add_argument("--before", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--no-review", action="store_true")
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    m = json.loads(Path(cfg["moments"]).read_text())[a.only - 1]
    m["id"] = f"SC-QO-{a.only:02d}"
    ns = argparse.Namespace(streamer=cfg["streamer"], stream_title=cfg.get("stream_title", ""), vod=cfg["vod"], page=cfg["vod"],
                            fmt=cfg.get("fmt", "bv*[height<=1080][fps<=30]+ba/bv*[height<=1080]+ba/b[height<=1080]/b"),
                            style="reference", lane=cfg.get("lane", "SC"))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    b = bar()
    model = "none" if a.no_review else AI.pick_model()
    res = {"n": a.only, "t": m["t"], "title": m.get("title", "")}
    for arm, path in (("before", a.before), ("after", str(ROOT / "lab/clips/shorts.py"))):
        SH = load(path, f"shorts_{arm}")
        SH.AI.call = gated(SH.EDITOR[:60], reviewer=not a.no_review and arm == "after")
        t0 = time.time()
        try:
            p = SH.one(dict(m), ns, model, b, out)
            err = ""
        except Exception as e:  # noqa: BLE001
            p, err = None, f"{type(e).__name__}: {str(e)[-200:]}"
        made = bool(p) and (out / m["id"] / "short.mp4").exists()
        res[arm] = {"delivered": made, "secs": round(time.time() - t0), "error": err,
                    **({"duration_s": p["duration_s"], "reviewed": p["reviewed"], "overall": p["scores"]["overall"],
                        "viewer": p["viewer"]["score"], "fix": p.get("fix", "")[:200], "source": p["source"]} if p else {})}
        SH.AI.call = REAL
    res["stats"] = dict(STATS)
    Path(out / f"result-{a.only}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print("QO", json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
