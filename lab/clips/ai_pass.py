"""Proof stage, the two AI layers (docs/clips/PROMPT.md §3.3):

  eyes   Gemini looks at the whole stream (one 160p frame every STEP s, in batches) and marks what is happening and
         how clip-worthy each moment is, the way a viewer watching would.
  judge  For each candidate moment (from the signals and the eyes), Gemini gets what was said and what was seen
         around it, plus what wins on the reference channels, and scores it like a top clipper (0-10) with a title.

    python lab/clips/ai_pass.py eyes  --video low.mp4 --out eyes.json [--step 4]
    python lab/clips/ai_pass.py judge --cands cands.json --words words.json --eyes eyes.json --out judged.json

Key: GEMINI_API_KEY from the environment (GitHub secret). Never printed. Free tier: requests are paced and retried.
"""
import argparse, base64, json, os, re, subprocess, sys, tempfile, time, urllib.error, urllib.request
from pathlib import Path

API = "https://generativelanguage.googleapis.com/v1beta"
TASTE = """What wins on the best clip channels (real view counts, @Kick_Clippers and Clipatra, 13 Nov 2026):
IRL and celebrity encounters (a famous or surprising person appears or interacts); someone gets SHOCKED, EXPOSED,
HUMBLED, CAUGHT or left speechless; relationship and flirting drama; emotional beats (crying, a parent, a gift);
money and flex (expensive things, big bets, giving money away); physical surprises (a fall, a slap, a stunt, a fight);
the streamer's CREW and CAMERAMAN (they get hit, quit, fired, rehired, steal food, get roasted: a proven 7-10M class);
a funny or awkward reaction anyone understands with the sound off. Titles: "The moment / No way [streamer]
[REALIZED / was SHOCKED / EXPOSED / couldn't believe] [situation]". Boring: menus, loading, quiet walking, chatting
about nothing, reading donations, gameplay without a reaction.
Real winners to compare against (views on @Kick_Clippers):
- 32M "IShowSpeed EXPOSED the strongest man in Africa for CHEATING"
- 32M "IShowSpeed just RUINED a guy's pint & then gave him $500"
- 28M "The moment N3on realized Iggy Azalea hasn't used her phone since starting the stream 6 hours ago"
- 16M "IShowSpeed was left speechless after his fan landed a smoother backflip than him"
- 13M "IShowSpeed had to hold someone's pocket in prison for protection"
- 9.7M "IShowSpeed's cameraman Slipz couldn't resist and stole a pizza slice"
- 8.3M "IShowSpeed was SHOCKED seeing how hard his cameraman worked and got REHIRED"
- 7.2M "IShowSpeed made his production team quit their game so he could sit down"
- 7.8M "IShowSpeed runs into a Messi fan in Senegal"
The channel's MEDIAN Short gets 21K: generic reactions, calm chatting, small talk with fans.
The owner's own picks (moments he approved, 13 Nov 2026): Kai Cenat humbled by a sumo wrestler; a fan asking Kai to sign
a picture of him pregnant; muscle girls slapping Kai at a bar; Kai hitting his cameraman, who quits on the spot; Kai meeting
NIGO and getting rare BAPE; Kai running into a Nigerian in Japan. He skipped: watching an awards show on a screen,
gambling and slots, talking about stream settings, calm walk-ups and small talk."""


RUBRIC = """Judge each MOMENT (what was said and seen around it) like this. Adapted from ClippyMe (MIT), tuned to clip channels.
GATE first: a moment is a clip only if it hits at least one HARD: an unexpected turn (a reveal, someone appears, a
pattern break); strong emotion (instant laugh, shock, rage, secondhand embarrassment, tears); conflict or drama; a
money/flex or celebrity moment. Pleasant, on-topic or merely loud is NOT a clip: score it 0-3.
Then score 0-10 = how likely a Short cut from it reaches 250K+ views: first ask "is this as strong as one of the
real winners above, or more like the 21K median?" and score from that comparison, weighing: hook (the payoff can open the Short
in the first second), emotional payoff (the reaction lands on screen), quotability, self-contained (needs no setup
from earlier), density (no dead air). The reaction beat is part of the clip. Be harsh: most moments are 2-5.
Never name who speaks unless the name is said; the streamer may be named as the subject.
Score 0-3 (13 Nov lessons, N3on run): the streamer only WATCHING another broadcast or a screen (an awards show, a video, a match) unless his own face reacts big and fills the moment; gambling, slots or a casino on screen; anything you cannot actually SEE or HEAR in the clip (a title must describe what is visible, never what was said elsewhere).
Title: the clip-channel formula, exaggerate the framing but never invent the event, leave the payoff unread.
Return JSON list of {"t", "score" 0-10, "kind", "title", "why" one sentence citing the hook or quote}."""


def key():
    k = os.environ.get("GEMINI_API_KEY")
    if not k:
        sys.exit("GEMINI_API_KEY is not set")
    return k


FALLBACK = []      # other models to switch to when one hits its free daily quota (filled by pick_model)
DEAD = set()
STATS = {"calls": 0, "429": 0}


GROQ_API = "https://api.groq.com/openai/v1"
GROQ = {"max_images": int(os.environ.get("CLIPS_GROQ_MAX_IMAGES", "0") or 0), "extra": {"reasoning_format": "hidden"}}


def groq_get(path, body=None, timeout=120):
    k = os.environ.get("GROQ_API_KEY")
    if not k:
        sys.exit("GROQ_API_KEY is not set")
    req = urllib.request.Request(f"{GROQ_API}{path}", data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {k}",
                                          "User-Agent": "clips-judge/1.0"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def groq_call(model, parts, want_json=True, tries=6):
    """29 Nov (Clipping Lab #2): the judge on Groq's free tier (its own allowance, not Hidden Reasons' Gemini quota).
    Same parts as call(): text and inline JPEG images become one OpenAI-style user message."""
    content = []
    for p in parts:
        if "text" in p:
            content.append({"type": "text", "text": p["text"]})
        elif "inline_data" in p and p["inline_data"].get("mime_type", "").startswith("image/"):
            content.append({"type": "image_url", "image_url": {"url": f"data:{p['inline_data']['mime_type']};base64,{p['inline_data']['data']}"}})
    msg = [{"role": "user", "content": content}]
    for i in range(tries):
        body = {"model": model, "messages": msg, "temperature": 0.2, "max_completion_tokens": 1500, **GROQ["extra"]}
        try:
            STATS["calls"] += 1
            d = groq_get("/chat/completions", body, timeout=180)
            txt = (d.get("choices") or [{}])[0].get("message", {}).get("content") or ""
            txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()
            txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt)
            if not want_json:
                return txt
            try:
                return json.loads(txt)
            except json.JSONDecodeError:
                m = re.search(r"(\[.*\]|\{.*\})", txt, re.S)
                if m:
                    return json.loads(m.group(1))
                raise
        except urllib.error.HTTPError as e:
            full = e.read().decode()
            if e.code == 429:
                STATS["429"] += 1
                wait = float(e.headers.get("retry-after") or 10 * (i + 1))
                if STATS["429"] <= 3 or "per day" in full.lower() or "tokens per day" in full.lower():
                    print(f"[groq] 429 on {model} (wait {wait:.0f} s): {' '.join(full.split())[:300]}", flush=True)
                if "per day" in full.lower() and wait > 300:
                    print("[groq] daily limit reached: stopping this model", flush=True)
                    return None
                time.sleep(min(120, wait + 1))
                continue
            if e.code == 400 and "reasoning" in full.lower() and GROQ["extra"]:     # model without reasoning options
                GROQ["extra"] = {}
                continue
            print(f"[groq] error {e.code} on {model}: {' '.join(full.split())[:300]}", flush=True)
            if e.code in (500, 502, 503):
                time.sleep(10 * (i + 1))
                continue
            return None
        except (KeyError, IndexError, json.JSONDecodeError, TimeoutError, urllib.error.URLError) as ex:
            STATS["bad"] = STATS.get("bad", 0) + 1
            if STATS["bad"] <= 3:
                print(f"[groq] bad answer from {model}: {type(ex).__name__}: {str(ex)[:200]}", flush=True)
            time.sleep(3)
    return None


def groq_pick(video=None):
    """List Groq's models, choose the vision judge (CLIPS_JUDGE_MODEL=groq:<id>, else a known multimodal family), prove
    it sees an image, and find how many images one request takes (Groq documents a small cap). Prints what it found."""
    ids = sorted(m["id"] for m in groq_get("/models").get("data", []) if m.get("active", True))
    print("[groq] models:", ", ".join(ids), flush=True)
    want = os.environ.get("CLIPS_JUDGE_MODEL", "").removeprefix("groq:")
    prefs = [want] if want else []
    prefs += [i for i in ids if "qwen3.8" in i] + [i for i in ids if "llama-4" in i] + [i for i in ids if "vl" in i.lower() or "vision" in i]
    tmp = Path(tempfile.mkdtemp())
    if video:
        subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-vf", "fps=1/300,scale=284:160", "-frames:v", "12", "-q:v", "6",
                        str(tmp / "p%02d.jpg")], check=False)
    frames = sorted(tmp.glob("p*.jpg"))
    img = lambda f: {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(f.read_bytes()).decode()}}
    for mid in [p for p in dict.fromkeys(prefs) if p in ids]:
        if not frames:
            return "groq:" + mid
        r = groq_call(mid, [{"text": 'Describe this frame in 5 words. Return JSON {"what": "..."}'}, img(frames[0])], tries=2)
        print(f"[groq] {mid} 1 image ->", r, flush=True)
        if not r:
            continue
        cap = GROQ["max_images"] or 0
        if not cap:
            for n in (12, 8, 5, 3):
                if n > len(frames):
                    continue
                r = groq_call(mid, [{"text": f'Describe each of these {n} frames in 3 words. Return JSON {{"what": [...]}}'}] +
                              [img(f) for f in frames[:n]], tries=1)
                print(f"[groq] {mid} {n} images ->", str(r)[:160], flush=True)
                if r:
                    cap = n
                    break
            GROQ["max_images"] = cap or 1
        print(f"[groq] judge model {mid}, up to {GROQ['max_images']} images per request", flush=True)
        return "groq:" + mid
    raise SystemExit("[groq] no vision model on Groq answered")


def call(model, parts, want_json=True, tries=6):
    if model.startswith("groq:"):
        return groq_call(model[5:], parts, want_json, tries)
    if model in DEAD:
        model = next((m for m in FALLBACK if m not in DEAD), None)
        if model is None:
            return None
    body = {"contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": 0.2, **({"responseMimeType": "application/json"} if want_json else {}),
                                 "mediaResolution": "MEDIA_RESOLUTION_LOW"}}
    req = urllib.request.Request(f"{API}/models/{model}:generateContent", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key()})
    for i in range(tries):
        try:
            STATS["calls"] += 1
            d = json.load(urllib.request.urlopen(req, timeout=180))
            cand = (d.get("candidates") or [{}])[0]
            txt = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought"))
            if not txt:
                STATS["empty"] = STATS.get("empty", 0) + 1
                if STATS["empty"] <= 3:
                    print(f"[gemini] empty answer from {model}: finish={cand.get('finishReason')} "
                          f"feedback={d.get('promptFeedback')} usage={d.get('usageMetadata')}", flush=True)
                continue
            txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt.strip())
            if want_json:
                try:
                    return json.loads(txt)
                except json.JSONDecodeError:
                    m = re.search(r"(\[.*\]|\{.*\})", txt, re.S)   # text-mode models wrap the JSON in words
                    if not m:
                        raise
                    return json.loads(m.group(1))
            return txt
        except urllib.error.HTTPError as e:
            full = e.read().decode()
            msg = full[:200]
            if e.code == 429:
                STATS["429"] += 1
                if STATS["429"] <= 3 or "PerDay" in full or "per day" in full.lower():
                    print(f"[gemini] 429 on {model}: {' '.join(full.split())[:300]}", flush=True)
                if "PerDay" in full or "per day" in full.lower():      # daily quota gone: switch model, don't wait
                    DEAD.add(model)
                    nxt = next((m for m in FALLBACK if m not in DEAD), None)
                    if not nxt:
                        print("[gemini] every model is out of daily quota", flush=True)
                        return None
                    print(f"[gemini] switching to {nxt}", flush=True)
                    return call(nxt, parts, want_json, tries)
            if e.code in (429, 500, 503):
                time.sleep(min(90, 10 * (i + 1)))
                continue
            if e.code == 400 and "mediaResolution" in msg:          # older model: no media-resolution field
                body["generationConfig"].pop("mediaResolution", None)
                req.data = json.dumps(body).encode()
                continue
            if e.code == 400 and ("json mode" in full.lower() or "responsemimetype" in full.lower()) and \
                    "responseMimeType" in body["generationConfig"]:   # Gemma: no JSON mode; the answer is parsed from text
                body["generationConfig"].pop("responseMimeType", None)
                req.data = json.dumps(body).encode()
                continue
            print(f"[gemini] error {e.code} on {model}: {' '.join(full.split())[:300]}", flush=True)
            if e.code in (400, 404) and FALLBACK:          # model not usable this way: try the next one
                DEAD.add(model)
                nxt = next((m for m in FALLBACK if m not in DEAD), None)
                if nxt:
                    return call(nxt, parts, want_json, tries)
            raise SystemExit(f"Gemini error {e.code}: {msg}")
        except (KeyError, IndexError, json.JSONDecodeError, TimeoutError, urllib.error.URLError) as ex:
            STATS["bad"] = STATS.get("bad", 0) + 1
            if STATS["bad"] <= 3:
                print(f"[gemini] bad answer from {model}: {type(ex).__name__}: {str(ex)[:200]}", flush=True)
            time.sleep(5)
    return None


def pick_model():
    d = json.load(urllib.request.urlopen(urllib.request.Request(f"{API}/models?pageSize=200", headers={"x-goog-api-key": key()}), timeout=60))
    names = [m["name"].split("/")[-1] for m in d.get("models", []) if "generateContent" in m.get("supportedGenerationMethods", [])]
    good = [n for n in names if "flash" in n and not any(b in n for b in ("lite", "image", "tts", "live", "audio", "exp", "preview", "thinking"))]
    good = good or [n for n in names if "flash" in n] or names
    good.sort(key=lambda n: [int(x) if x.isdigit() else 0 for x in n.replace("-", ".").split(".")], reverse=True)
    if os.environ.get("CLIPS_MODEL") in names:
        good.insert(0, os.environ["CLIPS_MODEL"])
    lite = sorted([n for n in names if "flash-lite" in n and not any(b in n for b in ("image", "tts", "live", "audio"))], reverse=True)
    FALLBACK[:] = [n for n in good[1:3] + lite[:2] if n != good[0]]
    print("models available:", ", ".join(names[:20]), "| using", good[0], "| fallbacks", FALLBACK)
    return good[0]


def eyes(a):
    # 16 Nov (Clipping Lab #6): the eyes can run on a Gemma 4 model (same free key, its own much larger daily
    # allowance) so the judge keeps all of Gemini Flash's small daily quota.
    model = a.model or os.environ.get("CLIPS_EYES_MODEL") or pick_model()
    tmp = Path(tempfile.mkdtemp())
    subprocess.run(["ffmpeg", "-v", "error", "-i", a.video, "-vf", f"fps=1/{a.step},scale=284:160", "-q:v", "6", str(tmp / "f%05d.jpg")], check=True)
    frames = sorted(tmp.glob("f*.jpg"))
    print(f"[eyes] {len(frames)} frames, one every {a.step} s; batches of {a.batch}")
    def one(b):
        chunk = frames[b:b + a.batch]
        t0 = b * a.step
        parts = [{"text": f"You are watching a live stream like a top clip-channel editor. These are {len(chunk)} frames, one every "
                          f"{a.step} s, starting at {t0} s. {TASTE}\nReturn JSON: a list of the notable moments only, each "
                          '{"t": seconds from stream start, "score": 0-10 clip-worthiness from the picture alone, "what": short description}. '
                          "Most frames are not notable; return [] if nothing stands out."}]
        for i, f in enumerate(chunk):
            parts += [{"text": f"t={t0 + i * a.step}"}, {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(f.read_bytes()).decode()}}]
        r = call(model, parts)
        time.sleep(a.pause)
        return b, r
    # 16 Nov: Gemma's eyes took 42 min one batch at a time; its allowance (30 requests/min) allows several at once
    par = max(1, int(os.environ.get("CLIPS_EYES_PARALLEL", "1")))
    out, done, failed = [], 0, 0
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(par) as ex:
        for b, r in ex.map(one, range(0, len(frames), a.batch)):
            done += 1
            failed += r is None
            if failed >= 2 and not out and done >= 2:
                raise SystemExit("[eyes] the first batches all failed: stopping instead of burning the run (see [gemini] lines)")
            for m in (r or []) if isinstance(r or [], list) else (r or {}).get("moments", []):
                if isinstance(m, dict) and "t" in m:
                    out.append({"t": float(m["t"]), "score": float(m.get("score", 0)), "what": str(m.get("what", ""))[:200]})
            print(f"[eyes] {min(len(frames), b + a.batch)}/{len(frames)} frames, {len(out)} notable so far", flush=True)
    Path(a.out).write_text(json.dumps({"model": model, "step": a.step, "moments": out}, indent=0))


def judge(a):
    # 29 Nov (Clipping Lab #2): CLIPS_JUDGE_MODEL=groq[:<id>] puts the judge on Groq's free tier (own allowance, seconds
    # per call). Groq takes images, not mp4 or sound: it gets evenly spaced frames of t +- WIN and the transcript of the
    # whole span, like the Gemma frames judge of PR #168. Prompt, window and the global ranking are unchanged.
    jm = os.environ.get("CLIPS_JUDGE_MODEL", "")
    model = a.model or (groq_pick(a.video) if jm.startswith("groq") else pick_model())
    frames_mode = model.startswith("groq:")
    print(f"[judge] model {model}" + (f" (up to {GROQ['max_images']} frames + transcript, no sound)" if frames_mode else ""), flush=True)
    t_start = time.time()
    cands = json.loads(Path(a.cands).read_text())
    words = json.loads(Path(a.words).read_text())["words"] if a.words and Path(a.words).exists() else []
    seen = json.loads(Path(a.eyes).read_text())["moments"] if a.eyes and Path(a.eyes).exists() else []
    out = []
    watch = a.video and a.audio and Path(a.video).exists() and Path(a.audio).exists()
    step = 1 if watch else 8
    def one_batch(i):
        batch = cands[i:i + step]
        blocks = []
        for c in batch:
            t = c["t"]
            W_ = int(os.environ.get("CLIPS_JUDGE_WIN", "75"))
            lo, hi = (t - W_, t + W_) if (watch and frames_mode) else (t - 60, t + 30)
            said = " ".join(w["w"] for w in words if lo <= w["start"] <= hi)[:1600 if (watch and frames_mode) else 900]
            saw = "; ".join(f"{m['t']:.0f}s {m['what']}" for m in seen if lo <= m["t"] <= hi)[:600 if (watch and frames_mode) else 500]
            blocks.append(f"MOMENT t={t}\nSAID (t{lo - t:+.0f}..t{hi - t:+.0f}): {said or '-'}\nSEEN: {saw or '-'}")
        who = f"The streamer is {a.streamer}: name him in titles (fans' name), never 'the streamer'.\n" if getattr(a, "streamer", None) else ""
        parts = [{"text": f"You are the best clip-channel editor alive. {TASTE}\n{RUBRIC}\n{who}\n" + "\n\n".join(blocks)}]
        if watch:   # SliceQ / clipit lesson: let the judge watch and hear the moment, not only read it
            # 16 Nov (Clipping Lab #2): the old window [t-60, t+30] covered 0% of the top fan clip (the candidate sat
            # 108 s before it). Now the judge watches t +- WIN s and says where the payoff really is ("peak").
            t = batch[0]["t"]
            WIN = int(os.environ.get("CLIPS_JUDGE_WIN", "75"))
            a0 = max(0, t - WIN)
            if frames_mode:
                nimg = max(1, min(GROQ["max_images"] or 5, 50))
                fstep = 2 * WIN / nimg
                tmp = Path(tempfile.mkdtemp())
                subprocess.run(["ffmpeg", "-v", "error", "-ss", str(a0 + fstep / 2), "-t", str(2 * WIN), "-i", a.video, "-vf",
                                f"fps=1/{fstep:.3f},scale=284:160", "-frames:v", str(nimg), "-q:v", "6", str(tmp / "f%03d.jpg")], check=False)
                frames = sorted(tmp.glob("f*.jpg"))
                parts[0]["text"] += (f"\n\nBelow are {len(frames)} low-quality frames spread over {a0} s to {a0 + 2 * WIN} s of the stream "
                                     f"(t={t} is {t - a0} s in), each labelled with its stream time; there is no sound: the words above "
                                     "are what was said over the whole span and SEEN lists what a viewer noted. The best moment may be "
                                     "anywhere in this span, not only at t. Judge the STRONGEST moment; never name a person who is not "
                                     "clearly named in the words. Return only a JSON list with one entry {\"t\", \"score\", \"kind\", "
                                     f"\"title\", \"why\", \"peak\"}}, where peak is the stream time in seconds (between {a0} and "
                                     f"{a0 + 2 * WIN}) of its payoff.")
                for k, f in enumerate(frames):
                    parts += [{"text": f"frame at t={a0 + fstep / 2 + k * fstep:.0f}"},
                              {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(f.read_bytes()).decode()}}]
            clip = Path(tempfile.mkdtemp()) / "m.mp4"
            if not frames_mode:
              subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(a0), "-t", str(2 * WIN), "-i", a.video, "-ss", str(a0), "-t", str(2 * WIN),
                            "-i", a.audio, "-map", "0:v:0", "-map", "1:a:0", "-vf", "fps=2,scale=284:160", "-c:v", "libx264",
                            "-crf", "34", "-preset", "veryfast", "-ac", "1", "-ar", "16000", "-c:a", "aac", "-b:a", "32k", str(clip)],
                           check=False)
            if clip.exists() and clip.stat().st_size > 1000:
                parts[0]["text"] += (f"\n\nThe video below is low quality, from {a0} s to {a0 + 2 * WIN} s of the stream (t={t} is "
                                     f"{t - a0} s into it). The best moment may be anywhere in it, not only at t. Judge the STRONGEST "
                                     "moment you SEE and HEAR in the whole video; the words above are a rough transcript. Return a JSON "
                                     "list with one entry, including \"peak\": the stream time in seconds (a number between "
                                     f"{a0} and {a0 + 2 * WIN}) where that moment's payoff happens.")
                parts.append({"inline_data": {"mime_type": "video/mp4", "data": base64.b64encode(clip.read_bytes()).decode()}})
        r = call(model, parts) or []
        if len(batch) == 1:   # 29 Nov: some models leave out "t"; it is the one candidate sent
            for m in (r if isinstance(r, list) else [r]):
                if isinstance(m, dict) and "score" in m and "t" not in m:
                    m["t"] = batch[0]["t"]
        got = [{k: m.get(k) for k in ("t", "score", "kind", "title", "why", "peak")}
               for m in (r if isinstance(r, list) else r.get("moments", [r] if isinstance(r, dict) else []))
               if isinstance(m, dict) and "t" in m]
        for m in got:   # 16 Nov: the pick (and the Short) goes to the payoff the judge saw, not to the candidate's t
            try:
                if watch and m.get("peak") is not None and abs(float(m["peak"]) - float(m["t"])) <= 120:
                    m["t_cand"], m["t"] = m["t"], round(float(m["peak"]), 1)
            except (TypeError, ValueError):
                pass
        if len(batch) == 1:   # 23 Nov: record which candidate was answered from the batch, not from the model's echo
            for m in got:
                m["t_cand"] = batch[0]["t"]
        time.sleep(a.pause)
        return got

    # 3 candidates at a time (13 Nov: 83 one after another took ~15 min); call() already backs off on 429
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(int(os.environ.get("CLIPS_JUDGE_PARALLEL", "3"))) as ex:
        for k, got in enumerate(ex.map(one_batch, range(0, len(cands), step)), 1):
            out.extend(got)
            if k % 10 == 0 or k * step >= len(cands):
                print(f"[judge] {min(len(cands), k * step)}/{len(cands)}" + (" (watched)" if watch else ""), flush=True)
    print(f"[judge] {model}: {len(out)} answers for {len(cands)} candidates in {(time.time() - t_start) / 60:.1f} min; "
          f"calls {STATS['calls']}, 429s {STATS['429']}", flush=True)
    # Global ranking pass (Hooky): the model orders the best candidates against each other, which is steadier than
    # separate 0-10 scores. The rank becomes the final score; the per-moment score stays as "score_alone".
    top = sorted([m for m in out if isinstance(m.get("score"), (int, float))], key=lambda m: -m["score"])[:30]
    if len(top) > 3:
        ev = [{"i": i, "t": m["t"], "kind": m.get("kind"), "title": m.get("title"), "why": m.get("why")} for i, m in enumerate(top)]
        r = call(model, [{"text": f"{TASTE}\nThese are the strongest candidate moments of one stream. Order ALL of them from most "
                                  "to least likely to reach 250K+ views as a Short. Return JSON: a list of the \"i\" values, best "
                                  "first, no invented values.\n" + json.dumps(ev)}]) or []
        order = [x for x in (r if isinstance(r, list) else r.get("order", [])) if isinstance(x, int) and 0 <= x < len(top)]
        seen_i = set()
        order = [x for x in order if not (x in seen_i or seen_i.add(x))]
        order += [i for i in range(len(top)) if i not in seen_i]
        for rank, i in enumerate(order):
            top[i]["score_alone"] = top[i]["score"]
            top[i]["score"] = round(10 - 7 * rank / max(1, len(order) - 1), 2)   # best 10 ... last of the top 30: 3
        print("[judge] global ranking:", " ".join(str(top[i]["t"]) for i in order[:10]))
    Path(a.out).write_text(json.dumps({"model": model, "judged": out}, indent=1))


def probe(a):
    """One tiny text call and one 3-frame call, printing exactly what comes back: run before any long pass."""
    model = a.model or pick_model()
    print("text:", call(model, [{"text": 'Return JSON {"ok": true}'}]))
    if a.video:
        tmp = Path(tempfile.mkdtemp())
        subprocess.run(["ffmpeg", "-v", "error", "-i", a.video, "-vf", "fps=1/600,scale=284:160", "-frames:v", "3", str(tmp / "f%d.jpg")], check=True)
        parts = [{"text": 'Describe each frame in 5 words. JSON list of {"t", "what"}.'}]
        for i, f in enumerate(sorted(tmp.glob("*.jpg"))):
            parts += [{"text": f"t={i*600}"}, {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(f.read_bytes()).decode()}}]
        print("frames:", call(model, parts))
    print("stats:", STATS, "dead:", DEAD)


def show(a):
    for m in sorted(json.loads(Path(a.eyes).read_text())["moments"], key=lambda m: -m["score"])[:30]:
        t = int(m["t"])
        print(f"  {t//3600}:{t%3600//60:02d}:{t%60:02d} [{m['score']:.0f}] {m['what']}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("eyes"); e.add_argument("--video", required=True); e.add_argument("--out", required=True)
    e.add_argument("--step", type=int, default=6); e.add_argument("--batch", type=int, default=100)
    j = sub.add_parser("judge"); j.add_argument("--cands", required=True); j.add_argument("--words"); j.add_argument("--eyes")
    j.add_argument("--out", required=True)
    j.add_argument("--streamer"); j.add_argument("--video", help="low-res stream video: the judge watches each moment"); j.add_argument("--audio", help="stream audio")
    sh = sub.add_parser("show"); sh.add_argument("--eyes", required=True)
    pr = sub.add_parser("probe"); pr.add_argument("--video"); pr.add_argument("--model"); pr.add_argument("--pause", type=float, default=0)
    for x in (e, j):
        x.add_argument("--model"); x.add_argument("--pause", type=float, default=6)
    a = ap.parse_args()
    {"eyes": eyes, "judge": judge, "show": show, "probe": probe}[a.cmd](a)


if __name__ == "__main__":
    main()
