"""31 Dec 2026 (Clipping Lab #6): build the end-to-end rehearsal workflow from clips-stream.yml as it is on this branch.

Same jobs and steps (find -> short matrix -> publish), with four lab-only changes: it runs on a push to clips-e2e/**;
every AI step gets the quota-out simulation (sitecustomize.py here) instead of the real key; publish builds the release
file list and the Board card payloads but creates neither (dry run); a last job counts the Shorts delivered.
  python lab/clips/e2e/make_workflow.py   ->  .github/workflows/clips-e2e.yml
"""
import re
from pathlib import Path

src = Path(".github/workflows/clips-stream.yml").read_text()
y = src
y = re.sub(r"^name: .*$", "name: Clips end-to-end rehearsal (31 Dec, simulated quota-out day, lab)", y, count=1, flags=re.M)
y = re.sub(r"^on:\n.*?\n(?=permissions:)", 'on:\n  push:\n    branches: ["clips-e2e/**"]\n\n'
           'env:\n  CLIPS_SIM_QUOTA_OUT: "1"\n  PYTHONPATH: ${{ github.workspace }}/lab/clips/e2e\n\n', y, count=1, flags=re.S | re.M)
n_key = y.count("${{ secrets.GEMINI_API_KEY }}")
y = y.replace("${{ secrets.GEMINI_API_KEY }}", "sim-no-real-key")
y = y.replace("${{ secrets.NOTION_TOKEN }}", '""')
rel = re.search(r"^(\s*)gh release create .*$", y, re.M)
y = y.replace(rel.group(0), rel.group(1) + 'printf "%s\\n" $files shorts/posts.json f/moments.json > shorts/release_files.txt; '
              'echo "DRY RUN: would create pre-release $tag with:"; cat shorts/release_files.txt')
n_card = y.count('subprocess.run(["python", "-m", "studio.clips.board", "add"')
y = y.replace('subprocess.run(["python", "-m", "studio.clips.board", "add"', 'print("DRY RUN card:", json.dumps(["python", "-m", "studio.clips.board", "add"')
y = y.replace(', "--note", p["before_you_post"][:1900]], check=False)', ', "--note", p["before_you_post"][:1900]], ensure_ascii=False))')
assert "clips-e2e" in y and n_key >= 3 and n_card == 1 and "DRY RUN card" in y and "check=False" not in y.split("Cards on the Studio Board")[1], "pattern drift"
y = y.replace("- name: Cards on the Studio Board (Review)\n        continue-on-error: true",
              "- name: Cards on the Studio Board (Review)")   # in the rehearsal a broken card payload must show red
y += """
  tally:
    # lab only: how many Shorts reached the end of the chain, and are they usable (ffprobe: 9:16, 15-60 s)
    needs: [find, short, publish]
    if: always()
    runs-on: ubuntu-latest
    steps:
      - uses: actions/download-artifact@v4
        with:
          name: found
          path: f
      - uses: actions/download-artifact@v4
        continue-on-error: true
        with:
          pattern: short-*
          path: shorts
          merge-multiple: true
      - name: Delivered
        env:
          R: ${{ needs.find.result }}/${{ needs.short.result }}/${{ needs.publish.result }}
        run: |
          command -v ffprobe > /dev/null || { sudo apt-get update -qq && sudo apt-get install -y -qq --no-install-recommends ffmpeg > /dev/null; }
          python3 - <<'PY'
          import glob, json, os, subprocess
          m = json.load(open("f/moments.json")) if os.path.exists("f/moments.json") else []
          top = json.load(open("f/shorts_job.json")).get("top") if os.path.exists("f/shorts_job.json") else None
          rows, ok = [], 0
          for v in sorted(glob.glob("shorts/*/short.mp4")):
              p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                                  "-of", "json", v], capture_output=True, text=True)
              try:
                  d = json.loads(p.stdout); w, h = d["streams"][0]["width"], d["streams"][0]["height"]; s = float(d["format"]["duration"])
              except Exception:
                  w = h = s = None
              post = os.path.exists(os.path.join(os.path.dirname(v), "post.json"))
              good = bool(w and abs(w / h - 9 / 16) < 0.01 and 15 <= s <= 60 and post)
              ok += good; rows.append({"file": v, "w": w, "h": h, "sec": s and round(s, 1), "post": post, "ok": good})
          stream = json.load(open("f/stream.json"))["vod"] if os.path.exists("f/stream.json") else {}
          print("E2E", json.dumps({"jobs": os.environ["R"], "vod": stream.get("page"), "title": stream.get("title"),
                                   "moments": len(m), "delivered_ok": ok, "rendered": len(rows), "shorts": rows}))
          PY
"""
Path(".github/workflows/clips-e2e.yml").write_text(y)
print("written; AI keys replaced:", n_key)
