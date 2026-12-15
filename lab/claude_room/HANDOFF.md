# Handoff: GTA 6 Clip Room (IntNext Shorts), 19–21 Nov 2026

Written 21 Nov 2026 13:40 Nairobi. It is built from the full chat "GTA clipping campaigns and streamers" (87 messages, 19 Nov 13:21 → 21 Nov 12:55 Nairobi) on the account precisionexecutionlabs@gmail.com, and from the repo branch `claude-room`.

**Read this first in any new chat, then `lab/claude_room/MASTER_PLAN.md` → `RUNBOOK.md` → `room/UPLOAD_QUEUE.md` → `room/POSTED.md` on branch `claude-room`.**

## 1. Where everything lives

| What | Where |
|---|---|
| Single source of truth | repo `FranklinMburu/Autonomous-content-studio`, branch **`claude-room`**, folder `lab/claude_room/` |
| Plan and how to run | `MASTER_PLAN.md`, `RUNBOOK.md`, `SPEC.md` (layout and safety rules) |
| Tools | `edit.py` (stacked facecam/gameplay), `supercut.py`, `fullscreen.py` (9:16 crop follow), `listshort.py` (COLETHEMAN list format with Kokoro narrator and word-by-word captions), `teardown.py` (measures a Short against the winners) |
| Research | `room/`: WINNING_FORMATS, GTA_CHANNELS_20NOV (72 channels), CHANNELS_LIKE_COLE, COMPONENTS (best tool per part), FORMAT_SPEC (measured from 18 winners), HOOK_BLUEPRINT, HOOK_LAB (ChatGPT × critic rounds), SERIES_PLAYBOOK, PLAYBOOK (dated lessons), TREND_DATA_*, CAMPAIGNS (44 campaigns), RULES_KAI_POOL, CRITIQUE, REVIEW, SLATE |
| Finished Shorts | branch **`shorts/sc`** (`<id>.mp4` + `<id>.json` with title, description, hashtags) |
| What is posted | `room/POSTED.md` (links, times, views) |
| What to upload next | `room/UPLOAD_QUEUE.md` |
| Raw footage | GitHub release `yt-sections` (laptop helper uploads); fetch branches `claude-clips/*`, `footage/*` |
| Engine change (kept) | branch `clips-stream/kai-gta6`: the engine can process part of a long or live stream |
| Upload workflow | PR #159 "Clips: upload a Short" (API; blocked until Google approves the YouTube API audit) |
| Memory (other account) | `/areas/youtube-creator-studio.md`: Franklin's stated direction |
| Notion | Opportunity Radar: 12 campaign rows (Clipping campaign, lane SC); Kai row "Ready for Franklin" |

## 2. Franklin's direction (his words, condensed; newest wins)
1. **Goal: views → money.** GTA 6 only for now.
2. **Copy what is proven, then differentiate;** add creativity after traction. Stop inventing and stop endless prompt loops.
3. **Score every clip** (independent critic); make only those with the highest chance. Quality over quantity. He wants scores, but not "5% chance" clips. Honest rule: no single Short has 80–90% for 100K; aim for a batch with an 80%+ chance of one 100K hit, each clip ≥ 9.5 quality and ≥ 15% for 100K.
4. **Hooks:** natural, funny, human (like a friend's text), true to what's on screen. Never template or AI-sounding. ChatGPT (in his browser) drafts, an independent critic scores, ship at ≥ 9.5.
5. **Map the architecture** of a winning Short. Use the best existing or open-source component per part, and have agents critique and iterate.
6. **Suspense and multi-part series** (each part must stand alone).
7. **Run in the background, end to end, without asking him** (approved 20 Nov), within the hard rules below.
8. He considers COLETHEMAN GTA (channel UCDcsKrsuHgy55hH8V4_elOQ, 4.4M "5 CRAZY THINGS In GTA 6 That You CAN'T Do In GTA 5") the level to reach.

**Hard rules:**
- no nudity or sexual hooks, no slurs, no cruel mockery;
- real footage only, $0 tools;
- never type his passwords, card or ID details, and never verify his identity;
- commits authored `Franklin Mburu <184284364+FranklinMburu@users.noreply.github.com>`, **no Claude co-author line**;
- never push to main;
- no gambling campaigns (GATTOUZ x 1WIN excluded).

## 3. What was done
- **19 Nov:**
  - Round 1: 12 Shorts (stacked facecam/gameplay). Rejected by Franklin as "identical, no creativity".
  - Round 2: trend analyst, director, critic, editors → 13 Shorts.
- **Accounts:**
  - YouTube channel **IntNext** (UCgp716DoAZXqiCdAkghHGVQ), new.
  - **Content Rewards** account created (Gaming/Entertainment/Lifestyle, faceless). Joined 8 campaigns: Kai Cenat GTA 6 $10K, Lacy GTA VI $12.5K, Clix $5K, YourRAGE $5K, AsianJeff $2.5K, Dylan Page GTA VI $5K, Expedia x IShowSpeed $8K, KreekCraft GTA 6.
  - Kai pool rules: name Kai in caption or on-screen text, #KaiCenat, Kai is the main focus, never negative, no logos, no audience-country rule.
- **20 Nov:**
  - Study of COLETHEMAN and 72 GTA channels: format beats size. Top formats: "N things you NEED to know before playing GTA 6", "N things you CAN'T do in GTA 5" / "secrets found", "How X works", "GTA 5 vs 6" (6–21 s).
  - Single streamer reactions: 1 hit in 72 channels; ours got 0–180 views.
  - Built: parrot-C1 and dog-L1 (critic 9.5); secrets1b "5 GTA 6 Secrets Streamers Found 🔍" (list format, Kokoro Puck voice, QA 6 → 7.5 → fixed).
- **Uploads to IntNext** (YouTube Studio in the built-in browser; about 10 uploads per 24 h until the channel is verified). See `room/POSTED.md`:
  - 19–20 Nov batch of 10. Best: Kai "4 MINUTES in the Settings Menu", 460 views, 54% stayed.
  - 21 Nov 00:00 run: secrets1b (public 20 Nov 23:35), parrot-C1 03:00, list-R1 10:00, kai-R2b 13:00, adin-C10 16:00, n3on-R7 19:00, kai-C05 21:30, kai-R3 22 Nov 10:00, kai-C3r 22 Nov 13:00. The Kai ones carry #ad and paid promotion.
  - Held back: dog-L1 (it is item 3 of secrets1b).
- **21 Nov 11:23 loop run:** stopped at the usage limit. Before it stopped, it pushed three new Shorts to `shorts/sc` at 12:26: **k07 Niko, k04 ending face (marked ship), k03 kid (held for fix)**. They are not in POSTED.md or UPLOAD_QUEUE.md yet, so check Studio before uploading them.

## 4. Running automation (other account, precisionexecutionlabs@gmail.com)
- **Scheduled task "Clip Room loop (IntNext Shorts)"** `trig_01BATGMdsxnnr3arjnRZuu5k`:
  - 11:23 AM and 11:23 PM Nairobi, Auto permissions.
  - Requires the desktop DESKTOP-7F8BK0I (built-in browser).
  - Last run 21 Nov 11:23 **failed (usage limit)**. Next run 21 Nov 23:23.
  - Its prompt is the full loop: trend scout, footage, director/critic/editors, publish, push room files.
- **One-off reminder** `trig_01BGNfUPJuSZEoeeGPi3v6R9` (21 Nov 00:05): already fired; nothing left to do.
- **Laptop helper:** a Windows scheduled task `ClipsLaptopHelper`, every 10 min while logged in. It downloads YouTube pieces (Speed) for GitHub and works.
- **Collision rule:** only ONE account may run the loop or upload to IntNext at a time. Before any upload, read POSTED.md and check YouTube Studio's content list, so nothing is posted twice and the 10/day cap is respected.

## 5. Waiting on Franklin
1. **Content Rewards:** sign in and link IntNext's YouTube ("Open YouTube" → IntNext → Allow). Until then the 4+ Kai Shorts are not submitted to the $10K pool, and each must be submitted within 30 min of posting (or as the pool allows).
2. **Verify IntNext** in YouTube Studio (6-second selfie or ID) to lift the ~10 uploads/day cap.
3. **Vyro:** finish sign-up (birthday). Then join "GTA VI YouTube Livestream" ($3 per 1K, funded by YouTube).
4. Decide on a **TikTok account** for the Kai clips (counts toward the pool, faster growth).
5. PR #159 (upload workflow) and the Google API audit (weeks).

## 6. Next steps (from MASTER_PLAN, still current)
1. Read secrets1b's retention (1 h and 24 h). Above 70% stayed → make more lists; below 50% → fix the first second.
2. Build "5 Things You NEED To Know Before Playing GTA 6" (no autosave, story length, controls…), then "How The Wanted System Works In GTA 6" (xQc/Lirik/Cohh chases). Each needs a footage hunt via the fetch workflow (`fetch.py --title-re`).
3. Check k07, k04 and k03 (shorts/sc); upload k04 if it passes and the cap allows; fix k03.
4. Feedback loop: pull retention per Short and update PLAYBOOK.md.

## Latest
- 21 Nov 13:20: the loop moved to Franklin's main Claude account (new scheduled task trig_01Xnz3yJBKhgAGJ58ngaiHKu, same 11:23/23:23 schedule); the old one on precisionexecutionlabs is PAUSED. Both chats on that account are in its project "YouTube Creator Studio — GTA Clip Room (IntNext)". k04 was uploaded this morning; numbers and lesson in POSTED.md / PLAYBOOK.md.
- 21 Nov 19:00: **read room/BLUEPRINT_21NOV.md before making anything.** It holds the 10 laws, the myths we believed, 5 format recipes, a gap analysis of our best 3 and a 15-point critic gate. It comes from a frame-by-frame teardown of 36 winning Shorts Franklin picked (room/reference_teardown/). The critic applies the gate in section 5 before anything ships.
- 22 Nov 11:23 run (Latest run): 0 uploads, on purpose. Trend scout + Studio numbers in room/TREND_DATA_22NOV_1130.md; lesson in PLAYBOOK.md (comparisons beat moments: kai-R3 "HOUR 0 vs HOUR 20" 195 views in its first hour, 58.6% stayed). Built bigfoot1 with the new tool storyshort.py (full-screen 9:16 story with word-by-word Anton captions, chips, insets); the independent critic gave it 9/15 gate, 5.0/10 → KILL. New footage: footage/d3-* (21 Nov money/secret hunt, unused until now) and footage/sv-* (22 Nov save/crash hunt): no moment in them clears the bar. Next run needs footage for today's waves: a two-streamer comparison (same moment, Kai vs Speed etc.), lost-save stories with the number of hours (Speed's 98% save is on YouTube: laptop helper), or GTA 5 vs GTA 6 logic (needs GTA 5 footage). Fetch with --title-re "98|percent|overwrit|deleted.*save|no save|restart" and by VOD time rather than broad words.
- 23 Nov run (fired 08:51 Nairobi; the 22 Nov 23:23 slot ran late) (Latest run): 0 uploads, on purpose. Trend scout in room/TREND_DATA_23NOV_0900.md (day 6: money + exact amount + secret location is the day's biggest Short, 824K; GTA 6 vs 5 physics 20-80K; Lacy restarting a 90-hour run for one viewer 61K). kai-R3 stalled at 1,050 / 55.3% stayed, like our other three ~1K Shorts. Kai pool money stays off (50% English-audience rule). New hunt footage/m4-* (21 clips, all ≤232 fan views) produced one candidate, cash1 (Lirik manure field, cash $5,290 → $2,820); the critic gave 5.5/10, ceiling ~7.5, so held. storyshort.py now takes a per-segment "w" (wider crop, fit to width, thin bars) and a label "fg". Next run: the footage is the bottleneck, not the editing. Hunt for a verified money method or secret location with a big HUD receipt (F1): YouTube (laptop helper) for the newest streamer money/secret moments, Twitch fan clips over 1K views; and Kai's newest VOD moments (he still owns the streamer lane: 233K/113K/71K today). The browser went offline mid-run this time.
- 23 Nov 11:23 run (fired 11:26 Nairobi) (Latest run): 0 uploads, on purpose. Second look at trends in room/TREND_DATA_23NOV_1130.md (Kai's Jimmy cameo 277K, Lacy's restart 86K and money/secret tips keep climbing, each already copied above 10K). The Twitch GTA 6 well is dry: top fan clips since 22 Nov (footage/t5-*) are WoW/talk, Kai has no new GTA 6 clips, Lacy's only one is the already-clipped 61% save. New lane for the next run: IShowSpeed's 22 Nov "EXPLORING VICE CITY (EASTER EGGS)" VOD (youtube izXcd-bU72k, 5.75 h, 9.6M views; fan Shorts of it are all under 10K) as an F4 list "[N] GTA 6 Easter Eggs IShowSpeed Found". Step 1 next run: add a fresh {"kind":"info"} job on clips-jobs for izXcd-bU72k and read its heatmap (none 6 h after the stream); then request 60-120 s sections around the top peaks (≤600 s each) and build from Speed's own lines. Speed is not in a campaign we can earn from (no #ad).

- 24 Nov 00:22 Nairobi run (23 Nov 23:23 slot) (Latest run): 0 uploads. Franklin's desktop was offline, so no browser (Studio, trend scout, upload) and no laptop helper (no release asset since 23 Nov 11:39 Nairobi). Speed Easter-egg heatmap job re-queued as info-speed-easter-1124 on clips-jobs. Blueprint item #1 (Kai settings list) killed at concept stage by the independent critic (4/10, ceiling ~5.5). Next run: if the heatmap is in, request 60-120 s sections around its top peaks and build the F4 Speed Easter-egg list; otherwise F1 money-tip hunt on YouTube via the laptop helper.

- 24 Nov 11:26 Nairobi run (Latest run): 0 uploads. Desktop online: Studio numbers flat (secrets1b 1,354, parrot 1,281, settings 1,220, kai-R3 1,046), trend file room/TREND_DATA_24NOV_1130.md, lesson in PLAYBOOK. Speed VOD still has no heatmap; moments found from YouTube's transcript instead; 6 sections fetched (sp-*). Built alien1 with new tool stackstory.py (stacked face/game F3 with seam captions); critic KILL 5/15 (saturated moment, dark payoff). Faster-whisper models are blocked in the sandbox: words come from a claude-clips/* push (words_assets.py, words only). Next run: sp-alien-steps (VOD 1:10:00-1:16:20, queued) → build the alien Easter-egg HOW-TO as F1 (code 1342 → tape says raw milk → insert milk → alien → UFO saves you), with Speed's lines as receipts; check the 73K faceless how-to first so ours adds the streamer proof. Bigfoot/ghost sections still need words (push claude-clips/sp-words-1124 with args sp-big / sp-ghost).

- 25 Nov 08:39 Nairobi run (Latest run): 0 uploads. Desktop online: Studio numbers flat (secrets1b 1,354, parrot 1,281, settings 1,220, kai-R3 1,046), trend file room/TREND_DATA_25NOV_0900.md, lesson in PLAYBOOK. Alien how-to dropped (dark footage, per-player code, 10+ copies). New lane: Kai vs Speed $1M race (Speed VOD 91c96JtcIFg, 5.26M; Shorts under 11K). Kai's edit sections km-* in yt-sections are too small to read (cams ~110 px, HUD ~20 px, no on-screen winner). Next run: spm-final (Speed VOD last 10 min) + info-speed-1m-1125 heatmap are queued on clips-jobs; build F3 'Kai Cenat vs IShowSpeed: the last 60 seconds' only if the winner and both totals are legible. A GTA 6 vs GTA 5 comparison is the day's biggest format but needs GTA 5 footage we don't have.

- 25 Nov 11:26 Nairobi run (Latest run): 0 uploads. Desktop online: Studio numbers flat (secrets1b 1,354, parrot 1,281, settings 1,220, kai-R3 1,046), second trend look in room/TREND_DATA_25NOV_1130.md (GTA 6 vs 5 NPCs now 603K, mirror 303K), lesson in PLAYBOOK. spm-final never came (end past the VOD length); re-asked as spm-end-a/b. Kai vs Speed race dropped: totals only spoken, Kai a small inset, and its ending was copied ~10 times since 08:50, all under 2K. Next run: a streamer GTA 5 vs GTA 6 comparison (same streamer, same act, both games: needs a GTA 5 RP clip of Kai/Speed/xQc via the laptop helper or Twitch, plus the matching GTA 6 moment we already hold), the only way into the day's biggest format with footage nobody faceless has.

- 27 Nov 11:38 Nairobi run (Latest run): 0 uploads. **IntNext is not reachable from the built-in browser**: it is signed in as precisionexecutionlabs@gmail.com, which now shows "No channel" (Studio 403). Franklin must sign the browser into IntNext's owner account (or restore access) before any upload. Trend file room/TREND_DATA_27NOV_1140.md (day 10: GTA 6 vs 5 comparisons 94-153K and "hidden car controls" 283K lead; streamer moments down to 10-50K). Lesson in PLAYBOOK. No new laptop-helper footage since 25 Nov 16:26 UTC. Next run: once Studio works, the open lanes need footage we don't hold (a streamer's GTA 5 moment for a same-streamer 5 vs 6 comparison, or a controls/settings menu with a streamer reacting).
- 30 Nov correction: Studio for IntNext is reachable again in the built-in browser (the 27 Nov 403 was the browser's account state at that moment). Another chat is uploading to IntNext right now (30 Nov: "Grandma chased Dom" public, "2 kai niko" draft, "3 kai lucia cops" uploading), so this loop did not upload (one uploader at a time).
- 30 Nov 08:08 Nairobi run (29 Nov 20:23 UTC slot) (Latest run): 0 uploads, on purpose. Studio works, but another uploader added 6 Shorts to IntNext today (Grandma/Dom public; 5 Kai reaction clips scheduled 30 Nov, 3 of them moments we already posted). One uploader at a time, so this loop held off; Franklin must say which one owns IntNext. Trend file room/TREND_DATA_30NOV_0810.md (hidden car location 123K, loot-bag money glitches 34-43K, Speed the only streamer pulling). No new footage since 25 Nov. Lesson in PLAYBOOK.
- 1 Dec 07:23 Nairobi run (30 Nov 20:23 UTC slot) (Latest run): 0 uploads. Studio checked: nothing uploaded in the last 24 h. **Franklin's own six plain clips of 30 Nov all reached 1.2-3.0K in a day (Grandma/Dom 2,976), better than any Short this loop has made**; the same Kai moments posted by this loop on 21 Nov got 4 views. Lesson in PLAYBOOK. Trend file room/TREND_DATA_01DEC_0730.md (Agent00 "used EVERY cheat" 707K in 10 h; money glitch patch 1.003). Fresh Twitch footage footage/f6-*: streamers have mostly left GTA 6; the only real candidate (Agent00 cheat drive) is saturated (4.1M/2.1M/725K copies), so nothing was built. Next run: Franklin's plain-title stacked style is the one format with repeatable 1K+ on this channel now; the loop needs fresh GTA 6 streamer moments within hours (Kai/Speed/Agent00 VODs on the day they stream), and the ≥9.5 critic bar keeps blocking clips that would do as well as his.
- 1 Dec 11:26 Nairobi run (Latest run): 0 uploads. Studio: nothing new in 24 h; Franklin's six 30 Nov clips have stalled at 1.2-1.6K (Grandma/Dom 3,060), the same ~1.2K feed-test ceiling as every Short on the channel. Trend file room/TREND_DATA_01DEC_1130.md (Agent00 cheats 1.0M, Speed 353K, money glitch after patch 1.003, Ferrari spawn 47K). Lesson in PLAYBOOK. Blocker: the laptop helper has delivered nothing since 25 Nov 16:26 UTC, so Speed (the only streamer still pulling) is out of reach; Twitch streamers have left GTA 6. Next run: if the helper is back, queue Speed's newest GTA 6 VOD (non-spoiler moments) and a cheat-code/secret-location moment with a streamer's first-hand reaction; otherwise the loop has no footage source.
- 4 Dec 16:21 Nairobi run (4 Dec 08:23 UTC slot, ran 5 h late) (Latest run): 0 uploads. **IntNext unreachable again**: the built-in browser's only Google account is Precision Execution Labs ("No channel"), Studio 403. Laptop helper still silent (last asset 25 Nov). Trend file room/TREND_DATA_04DEC_1330.md: GTA 6 vs GTA 5 comparisons (137K/125K) and secret item locations (185K) own the feed; every streamer Short uploaded today is under 1.5K. Lesson in PLAYBOOK: the streamer-footage lane has closed; the loop needs Franklin to (1) sign the browser into IntNext's owner account and (2) decide on a new footage source (own GTA 5/6 capture) or pause this loop.
- 5 Dec 13:07 Nairobi run (5 Dec 08:23 UTC slot) (Latest run): 0 uploads. Same blockers as 4 Dec: Studio 403 (browser not signed into IntNext's owner), laptop helper silent since 25 Nov. Lean trend scout in room/TREND_DATA_05DEC_1015.md (secrets series 78K, 6 vs 5 traffic light 19K, streamers mostly <1K). Lesson in PLAYBOOK. The loop stays idle until Franklin restores IntNext sign-in and picks a footage source (own capture) or pauses it.
- 6 Dec 10:06 Nairobi run (5 Dec 20:23 UTC slot) (Latest run): 0 uploads. Third day of the same blockers: Studio 403 (browser not signed into IntNext's owner), laptop helper silent since 25 Nov. Trend file room/TREND_DATA_06DEC_0715.md (GTA 6 vs 5 comparisons 21-37K own the day; streamers <1K except Speed 13K). The loop stays idle until Franklin restores IntNext sign-in and picks a footage source, or pauses it.
- 7 Dec 08:11 Nairobi run (6 Dec 20:23 UTC slot) (Latest run): 0 uploads. Fourth day of the same blockers: Studio 403 (browser not signed into IntNext's owner), laptop helper silent since 25 Nov. Trend file room/TREND_DATA_07DEC_0515.md (GTA 5 vs 6 same-test comparisons lead, 11K by 05:20 UTC; streamers <1K except Speed recaps 5K). The loop stays idle until Franklin restores IntNext sign-in and picks a footage source, or pauses it.
- 8 Dec 00:16 Nairobi run (7 Dec 20:23 UTC slot) (Latest run): 0 uploads. Fifth day of the same blockers: Studio 403 (browser not signed into IntNext's owner), laptop helper silent since 25 Nov. Trend file room/TREND_DATA_08DEC_0020.md ("Hidden Secrets Found On GTA 6 Part 8" 1.9M; 6-vs-5 comparisons cooled; streamers ~1K). The loop stays idle until Franklin restores IntNext sign-in and picks a footage source (own capture), or pauses it.
- 12 Dec 09:09 UTC run (12 Dec 08:23 UTC slot) (Latest run): 0 uploads. Same blockers, now 9 days of Studio 403 (browser not signed into IntNext's owner) and 17 days without laptop-helper footage. Trend file room/TREND_DATA_12DEC_0920.md: fresh GTA 6 Shorts get single digits, no streamer Short surfaced, a fail compilation (235K) is the only big number. The loop stays idle until Franklin restores IntNext sign-in and picks a footage source, or pauses/retargets it.
- 13 Dec 16:18 UTC run (13 Dec 08:23 UTC slot, fired 8 h late) (Latest run): 0 uploads. Same blockers: Studio 403 for 10 days (built-in browser not signed into IntNext's owner), no laptop-helper footage for 18 days. Public counts frozen since 12 Dec (no view gained in 24 h). Trend search did not render. Trend file room/TREND_DATA_13DEC_1630.md, lesson in PLAYBOOK. The loop stays idle until Franklin restores IntNext sign-in and picks a footage source, or pauses/retargets it.
- 14 Dec 08:59 UTC run (14 Dec 08:23 UTC slot) (Latest run): 0 uploads. Same blockers: Studio 403 for 11 days (built-in browser not signed into IntNext's owner), no laptop-helper footage for 19 days; public Shorts tab rendered blank. Trend file room/TREND_DATA_14DEC_0900.md, line in PLAYBOOK. The loop stays idle until Franklin restores IntNext sign-in and picks a footage source, or pauses/retargets it.
- 14 Dec 21:06 UTC run (14 Dec 20:23 UTC slot) (Latest run): 0 uploads. Unchanged blockers: Studio 403 day 12 (built-in browser not signed into IntNext's owner), no laptop-helper footage since 25 Nov. Status in room/TREND_DATA_14DEC_2105.md; no new playbook lesson. The loop stays idle until Franklin restores IntNext sign-in and picks a footage source, or pauses/retargets it.
- 15 Dec 09:57 UTC run (15 Dec 08:23 UTC slot) (Latest run): 0 uploads. New: the built-in browser is now signed out of Google entirely (Studio redirects to sign-in; until 14 Dec it was a non-owner account with Studio 403). Laptop helper silent since 25 Nov (20 days). Status in room/TREND_DATA_15DEC_1000.md; no new playbook lesson. The loop stays idle until Franklin signs the built-in browser into IntNext's owner account and picks a footage source, or pauses/retargets it.
