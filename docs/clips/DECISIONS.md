# Clipping engine: decisions so far (read this before any clipping work)

Updated 13 Nov 2026, 01:15 Nairobi. Kept in the project docs and in the repo (`docs/clips/DECISIONS.md`, branch
`clips-engine`, PR #100).

## Franklin's intent (confirmed by him on 13 Nov)

A clipping engine inside the existing Creator Studio pipeline, isolated like Tech Education.
- It takes 3–6 hour streams of the big creators (Kai Cenat, IShowSpeed, N3on, Adin Ross, DDG, Blueface, Deshae Frost
  and whoever is trending).
- It finds the moments that go viral, **better than a human clipper:** it catches what fans clipped *and* what nobody
  clipped.
- It makes Shorts that stand beside the reference channels.
- It runs automatically, at $0, and judges itself honestly. Franklin judges by watching real clips.

## Decisions, in order

1. **v1 failed** (12 Nov). The agent clipped fake cartoon streams it built itself, because the prompt boxed it in with
   rules and no real footage. Verdict: "trash". **Never again:** real streams only for anything shown to Franklin.
2. **The bar** (13 Nov), Franklin's choice:
   - **@Kick_Clippers** (`UCIPD8q8n3Vy7Qfz59RTc1Jg`): 3,392 Shorts, median 21K views, top 10% ≥ 248K, best 32M.
   - **Clipatra** (`UCxlQSBBswmNP-wFDkcFrDBw`): 4,046 Shorts, best 7.8M.
   - The winning moments are IRL and celebrity encounters, shock, exposure, relationship drama, emotion and money.
   - The title formula is "The moment / No way [streamer] [REALIZED / SHOCKED / EXPOSED] … 😳💔 #streamer".
   - The aim is their top-10% range.
3. **Build first, guard at publish time** (13 Nov). Few rules up front. Rights and campaign rules become a "before you
   post" note. The only fixed lines:
   - $0;
   - never Franklin's passwords or cookies;
   - nothing posted or merged without his yes;
   - no fake footage shown as a clip.
4. **No whole-stream downloads; no laptop storage** (13 Nov). Tested on GitHub's machine:
   - **Twitch works:**
     - VOD lists and sizes (a long VOD is 116 GB at 1080p60, 33 GB at 720p, 3 GB audio only);
     - only a section (60 s at 1080p60 = 65 MB in 3 s);
     - audio only (about 70 MB per hour);
     - viewer clips with views.
   - **Kick works:** API, VOD list, top clips with views, clip files (one earlier 403, so retry).
   - **YouTube is blocked** for video ("not a bot" check). Lists and views work.
   - Chat replay with `chat-downloader` didn't work yet.

   So the engine finds moments from cheap signals, then downloads only the winning sections in high quality. Franklin's
   laptop runner is used only for YouTube sources, and only for small sections, deleted after.
5. **The intelligence must not miss moments** (13 Nov). Viewer clips, audio and chat alone would miss silent visual
   moments and anything nobody clipped. So the engine **watches the whole stream at low quality** (about 1–2 GB per
   6 h) with a vision AI (Gemini at about 70 tokens per frame at low resolution, or an open model on Kaggle's free GPU),
   **hears everything** (transcript and audio cues), **reads the crowd** (chat and viewer clips), and an AI then judges
   every candidate like a clipper.
6. **Prove before building** (13 Nov). The engine is only built further once a recall test shows a high chance (about
   9/10) that it finds the moments that really went viral, plus good ones nobody clipped. Recall test:
   - real streams;
   - ground truth from the fans' top clips (exact timestamps) and the reference channels' hits;
   - each signal alone, then all together;
   - measure how many real hits are found in the top candidates, and inspect the new finds.

## 6 Dec 2026 (Clipping Lab): the judge's pool = half signals, half gap fill

- The judge's candidate pool keeps the first 50% of the signal picks (fused, then each family, then eyes) and fills the
  rest one at a time at the middle of the largest gap left, same total size (`POOL_FILL` in `lab/clips/recall.py`).
- Why: on 5 Dec an even grid of the same size reached more fan clips than the signal pool on gaming and party. Pool reach
  (zero AI calls; watch = within 75 s): gaming 5/12 -> 10/12 (grid 8/12, chance 9.1), Japan 10/10 -> 10/10, party
  10/12 -> 12/12. Close (within 30 s): gaming 1 -> 5/12, Japan 9 -> 8/10, party 7 -> 8/12. Runs 47640294405 /
  47640297551 / 47640300978. f = 0.5 was fixed before looking; 0.3 did better on party and gaming close (10/12, 7/12).
- Not yet shown: the judge's ranking with the new candidates (gap points have no saved answers). Prove it on the next
  fresh judge run.

- 11 Dec 2026 (Clipping Lab): the judge's pool is now an evenly spaced grid (`POOL_FILL = 0`); the signals only set
  its size. Holdout for the 6 Dec gap fill on a fresh gaming stream (TimTheTatman, Twitch 2945350788, 6.6 h, 11 fan
  clips all matched by sound; no AI eyes, no transcript, zero AI calls; run 48769625912): signals only 4/11, gap fill
  50% 4/11 (close 1/11), even grid 9/11 (close 2/11), chance 5.7. Bar set before the run: grid beats the gap fill by 2+
  -> use the plain grid. All four streams (watch): grid 39/45, gap fill 36/45. Costs: Japan timing within 30 s falls
  (grid 5-7/10 vs 8/10), and this key is weak (51-448 views per clip, 7 of 11 in the first 72 min). Still unshown: how
  the judge ranks grid candidates.

## 19 Dec 2026 (Clipping Lab): rank the grid by chat burst when chat isn't saturated

- Ranking of the even-grid pool: if the stream's chat replay is not saturated (`chat_saturation`, thresholds frozen
  on 16 Dec: median/max >= 0.6 or p95/max >= 0.9 = saturated), rank by the busiest 10 s of chat in t +- 75 s (pick =
  the burst's median message - 5 s); else keep today's ranking (the judge). Ties: the busiest 30 s around the burst,
  then stream time (`TIE_WIDE`), no coin flip.
- Evidence, strict top 10 (pick inside the fan clip +- 10 s), zero AI: party 1/12 and Japan 4/10 unchanged (both
  saturated, judge kept); Tim 0 -> 3/12, SypherPK 0 -> 3/12, fresh holdout drlupo 0 -> 8/12 (random ranking of the
  same grid 1.85, max 7 of 20 seeds). Sum 5 -> 19. Runs 49779663965 (gate), 49780014371 (holdout), 50478378879 (fixed
  tie-break = the old seeded result on every stream). Holdout #2 was void (no VOD with 8+ fan clips).
- Forward bar: keep while gated >= random + 2 strict top 10 on each of the next 2 gaming streams that come in on their
  own; drop if it scores below today's ranking on either.
- Found: Kai's Twitch chat replays are capped at exactly 15 messages per second (party 1,177 s and Japan 1,096 s sit
  at 15) with whole-second timestamps. That cap, not Kai's chat, is what "saturated" detects. Not yet known whether
  the downloader or Twitch's stored replay drops the rest.

## Open items

- Does Gemini's free daily allowance cover a whole stream? If not: Kaggle's open vision model, or fewer frames.
- A working chat-replay tool for Twitch and Kick.
- Campaign status for the first streamers. The IShowSpeed × Expedia campaign covers his 6 Nov 2026 YouTube stream from
  2:56:29 (needs the laptop route).
