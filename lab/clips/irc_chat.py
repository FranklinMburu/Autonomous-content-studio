"""Uncapped Twitch chat from a public IRC log (justlog, open source: github.com/gempir/justlog), no key.

20 Dec 2026 (Clipping Lab): Kai Cenat's Twitch chat *replay* (Twitch's stored VOD chat, read by TwitchDownloaderCLI)
holds at most 15 messages a second, so a chat burst can't rank his streams. TwitchDownloader filters nothing (it
follows Twitch's cursors), so the cap is Twitch's. Public justlog instances record live IRC chat with no cap. This
reads one channel's logs for the days a VOD covers and writes them in the replay's shape, aligned to the VOD:

    python lab/clips/irc_chat.py --channel kaicenat --replay key/chat.json --out key/chat_irc.json

The VOD start is taken from the replay itself (median of created_at - content_offset_seconds over its messages), so
log time and VOD time line up without guessing. Read only; nothing is posted. Exit code 0 even when no log exists
(the report says why), so a check can record "void".
"""
import argparse, datetime, json, statistics, sys, time, urllib.error, urllib.request
from pathlib import Path

INSTANCES = ["https://logs.ivr.fi", "https://logs.zonian.dev"]


def get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": "clips-lab-research/1 (read-only)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def iso(s):
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def vod_window(replay):
    """(VOD start epoch, VOD length s) from a TwitchDownloader chat.json."""
    d = json.loads(Path(replay).read_text())
    cs = [c for c in d.get("comments", []) if c.get("created_at") and c.get("content_offset_seconds") is not None]
    if not cs:
        return None, None
    start = statistics.median(iso(c["created_at"]) - float(c["content_offset_seconds"]) for c in cs)
    v = d.get("video") or {}
    n = float(v.get("length") or v.get("end") or max(float(c["content_offset_seconds"]) for c in cs))
    return start, n


def fetch(channel, start, n, instances=INSTANCES, log=print):
    """Messages [(VOD second, user, text)] from the first instance that has the channel for those days."""
    days = sorted({datetime.datetime.fromtimestamp(t, datetime.timezone.utc).date()
                   for t in (start, start + n / 2, start + n)})
    for base in instances:
        try:
            have = json.loads(get(f"{base}/list?channel={channel}")).get("availableLogs", [])
        except (urllib.error.URLError, ValueError, TimeoutError) as e:
            log(f"IRC {base}: list failed ({str(e)[:80]})")
            continue
        avail = {(int(x["year"]), int(x["month"]), int(x.get("day") or 0)) for x in have}
        log(f"IRC {base}: {channel} has {len(avail)} log days; need {[d.isoformat() for d in days]}")
        out = []
        for d in days:
            if (d.year, d.month, d.day) not in avail and (d.year, d.month, 0) not in avail:
                log(f"IRC {base}: no log for {d}")
                continue
            try:
                j = json.loads(get(f"{base}/channel/{channel}/{d.year}/{d.month}/{d.day}?json=1", timeout=300))
            except (urllib.error.URLError, ValueError, TimeoutError) as e:
                log(f"IRC {base}: {d} failed ({str(e)[:80]})")
                continue
            for m in j.get("messages", []):
                if m.get("type", 1) != 1:          # 1 = PRIVMSG (a chat line); skip joins, subs, clears
                    continue
                t = iso(m["timestamp"]) - start
                if 0 <= t <= n:
                    out.append((t, m.get("username", ""), m.get("text", "")))
            time.sleep(1)
        if out:
            out.sort()
            return base, out
    return None, []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", required=True); ap.add_argument("--replay", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    start, n = vod_window(a.replay)
    if start is None:
        print("IRC void: the replay has no created_at to align with"); return
    print(f"IRC VOD start {datetime.datetime.fromtimestamp(start, datetime.timezone.utc).isoformat()}, {n:.0f} s")
    base, msgs = fetch(a.channel, start, n)
    if not msgs:
        print("IRC void: no public log covers this VOD"); return
    Path(a.out).write_text(json.dumps([{"time_in_seconds": round(t, 3), "commenter": u, "message": x}
                                       for t, u, x in msgs]))
    print(f"IRC {base}: {len(msgs):,} messages in the VOD window -> {a.out}")


if __name__ == "__main__":
    sys.exit(main())
