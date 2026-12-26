"""A/B test of the setup cap (25 Dec 2026): one moment, ONE editor answer, two cuts, both reviewed.

    python lab/clips/setup_ab.py --config lab/clips/clips_shorts.json --only 2 --out ab

Arm A = today's cut (no cap). Arm B = the cap (shorts.SETUP_MAX_S, SETUP_CONTEXT_S if the editor says the story needs
context). The editor answers once with the pre-25 Dec setup rule ("at most 25 s"), so arm A is exactly what shipped;
the section, the editor answer and the words are shared, only start/end differ. Writes ab/result-<id>.json.
Nothing is published.
"""
import argparse, json, shutil, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shorts as S  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True); ap.add_argument("--only", type=int, required=True)
    ap.add_argument("--out", default="ab"); ap.add_argument("--id-tag", default="ab")
    x = ap.parse_args()
    c = json.loads(Path(x.config).read_text())
    ms = json.loads(Path(c["moments"]).read_text())
    m = dict(ms[x.only - 1]); m["id"] = f"{c['lane']}-{x.id_tag}-{x.only:02d}"
    a = argparse.Namespace(vod=c["vod"], page=c["vod"], streamer=c["streamer"], lane=c["lane"], stream_title=c["stream_title"],
                           style="reference", fmt=c.get("fmt", "bv*[height<=1080][fps<=30]+ba/bv*[height<=1080]+ba/b[height<=1080]/b"),
                           editor_rule="old", keep_source=True, setup_max=0)
    b = S.bar()
    model = S.AI.pick_model()
    out = Path(x.out)
    res = {"id": m["id"], "moment": m, "arms": {}}
    pA = S.one(dict(m), a, model, b, out / "A")
    deadA = sorted(S.AI.DEAD)          # 26 Dec: a model switch between the two reviews would confound the comparison
    if not pA:
        print(f"[{m['id']}] editor said not usable or no answer: no A/B"); res["error"] = "no editor answer"
    else:
        dA, dB = out / "A" / m["id"], out / "B" / m["id"]
        dB.mkdir(parents=True, exist_ok=True)
        for f in ("stream.mp4", "editor.json", "words.json"):
            if (dA / f).exists():
                shutil.copy(dA / f, dB / f)
        a.setup_max = S.SETUP_MAX_S; a.keep_source = False
        pB = S.one(dict(m), a, model, b, out / "B")
        res["same_model"] = sorted(S.AI.DEAD) == deadA
        res["models_dead"] = {"after_A": deadA, "after_B": sorted(S.AI.DEAD)}
        src = dA / "stream.mp4"                     # 26 Dec: keep a small copy of the inputs so a vanished VOD can't void a re-test
        if src.exists():
            keep = out / "inputs" / m["id"]; keep.mkdir(parents=True, exist_ok=True)
            S.sh("ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", "scale=-2:480", "-c:v", "libx264", "-crf", "28",
                 "-preset", "veryfast", "-c:a", "aac", "-b:a", "96k", str(keep / "section_480p.mp4"))
            for f in ("editor.json", "words.json"):
                if (dA / f).exists():
                    shutil.copy(dA / f, keep / f)
        src.unlink(missing_ok=True)
        for arm, p in (("A", pA), ("B", pB)):
            if p:
                res["arms"][arm] = {k: p.get(k) for k in ("duration_s", "scores", "viewer", "checks_passed", "fix", "reviewed", "source")}
                res["arms"][arm]["setup_s"] = round(p["source"]["peak"] - p["source"]["start"], 1)
        res["needs_context"] = json.loads((dA / "editor.json").read_text()).get("needs_context")
    out.mkdir(parents=True, exist_ok=True)
    (out / f"result-{m['id']}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    for arm, r in res["arms"].items():
        sc = r["scores"]
        print(f"AB {m['id']} arm {arm}: setup {r['setup_s']} s, {r['duration_s']} s | hook {sc.get('hook')} pacing {sc.get('pacing')} "
              f"ending {sc.get('ending')} overall {sc.get('overall')} viewer {(r['viewer'] or {}).get('score')} | fix: {r['fix'][:140]}", flush=True)


if __name__ == "__main__":
    main()
