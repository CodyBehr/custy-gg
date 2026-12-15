"""When do top laners finish the top lane role quest (the Teleport upgrade)? Samples ranked solo games across the
ladder on the current patch and reads each top laner's quest item events from the Riot timeline.

Writes public/research/quest-times.json: per-player completion times and a summary by tier, plus the raw quest
item events of the first games (to check how Riot records the upgrade). Needs RIOT_API_KEY."""
import json
import os
import random
import statistics
import sys
import time
import urllib.error
import urllib.request

KEY = os.environ["RIOT_API_KEY"].strip()
PATCH = sys.argv[1]
PER_TIER = int(sys.argv[2]) if len(sys.argv) > 2 else 25
TOP_QUEST = {1090, 1200, 1220, 1221, 1222}   # lib/normalize.ts QUEST_ROLE (TOP)


def get(host, path):
    for _ in range(6):
        req = urllib.request.Request("https://%s.api.riotgames.com%s" % (host, path), headers={"X-Riot-Token": KEY})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                time.sleep(1.25)
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(int(e.headers.get("Retry-After") or 10)); continue
            if e.code in (401, 403):
                raise SystemExit("Riot rejected the key (HTTP %s)" % e.code)
            if e.code == 404:
                return None
            time.sleep(5)
        except Exception:
            time.sleep(5)
    return None


def players(tier):
    if tier in ("CHALLENGER", "GRANDMASTER", "MASTER"):
        L = get("na1", "/lol/league/v4/%sleagues/by-queue/RANKED_SOLO_5x5" % tier.lower()) or {}
        return [e["puuid"] for e in L.get("entries", []) if e.get("puuid")]
    out = []
    for div in ("I", "II", "III", "IV"):
        out += [e["puuid"] for e in (get("na1", "/lol/league/v4/entries/RANKED_SOLO_5x5/%s/%s?page=1" % (tier, div)) or []) if e.get("puuid")]
    return out


random.seed(1)
rows, raw, seen = [], [], set()
since = int(time.time()) - 14 * 86400
for tier in ("MASTER", "DIAMOND", "EMERALD", "PLATINUM", "GOLD", "SILVER", "BRONZE"):
    pool = players(tier)
    random.shuffle(pool)
    games = 0
    for pu in pool[:PER_TIER * 3]:
        if games >= PER_TIER:
            break
        ids = get("americas", "/lol/match/v5/matches/by-puuid/%s/ids?queue=420&count=5&startTime=%d" % (pu, since)) or []
        for mid in ids[:2]:
            if mid in seen or games >= PER_TIER:
                continue
            seen.add(mid)
            m = get("americas", "/lol/match/v5/matches/" + mid)
            if not m or not m["info"]["gameVersion"].startswith(PATCH + ".") or m["info"]["gameDuration"] < 900:
                continue
            tl = get("americas", "/lol/match/v5/matches/%s/timeline" % mid)
            if not tl:
                continue
            games += 1
            tops = {p["participantId"]: p for p in m["info"]["participants"] if p.get("teamPosition") == "TOP"}
            evs = {pid: [] for pid in tops}
            for f in tl["info"]["frames"]:
                for e in f.get("events", []):
                    pid = e.get("participantId")
                    ids_ = {e.get("itemId"), e.get("beforeId"), e.get("afterId")}
                    if pid in tops and (ids_ & TOP_QUEST or "QUEST" in e.get("type", "")):
                        evs[pid].append(e)
            for pid, p in tops.items():
                E = evs[pid]
                if len(raw) < 12:
                    raw.append({"match": mid, "champ": p["championName"], "roleBoundItem": p.get("roleBoundItem"), "events": E})
                # The upgrade: the first event that turns the starting quest item (1090) into an upgraded one.
                done = None
                for e in E:
                    if e.get("afterId") in TOP_QUEST - {1090} or (e.get("type") == "ITEM_PURCHASED" and e.get("itemId") in TOP_QUEST - {1090}):
                        done = e["timestamp"] / 1000
                        break
                rows.append({"tier": tier, "match": mid, "champ": p["championName"], "win": p["win"], "done": done,
                             "end": m["info"]["gameDuration"], "item": p.get("roleBoundItem")})
    print(tier, games, "games", flush=True)


def summ(xs):
    d = sorted(r["done"] for r in xs if r["done"])
    if not d:
        return {"n": len(xs), "finished": 0}
    q = lambda f: round(d[min(len(d) - 1, int(f * len(d)))] / 60, 2)
    return {"n": len(xs), "finished": len(d), "median_min": round(statistics.median(d) / 60, 2), "p10": q(.1), "p25": q(.25),
            "p75": q(.75), "p90": q(.9), "fastest": round(d[0] / 60, 2), "slowest": round(d[-1] / 60, 2)}


out = {"patch": PATCH, "made": time.strftime("%Y-%m-%d"), "all": summ(rows),
       "by_tier": {t: summ([r for r in rows if r["tier"] == t]) for t in dict.fromkeys(r["tier"] for r in rows)},
       "rows": rows, "raw_events": raw}
os.makedirs("public/research", exist_ok=True)
json.dump(out, open("public/research/quest-times.json", "w"), indent=1)
print(json.dumps({k: out[k] for k in ("all", "by_tier")}, indent=1))
print(json.dumps(raw[:3], indent=1)[:4000])
