"""v2.19.0: keep a record of every contest webcast, day replay, highlight and heat video
for each event in data/events.json, read from the WSL and ISA public YouTube channels.
Videos are played on our pages with YouTube's standard embed player.
Writes data/streams.json. Never fails the workflow: on any error it keeps the previous file."""
import json, re, sys, datetime, pathlib, unicodedata
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent / "data"
OUT, EVENTS = ROOT / "streams.json", ROOT / "events.json"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Cookie": "CONSENT=YES+1; SOCS=CAI",
}
CHANNELS = [("WSL", "https://www.youtube.com/@WSL/streams", 0), ("WSL", "https://www.youtube.com/@WSL/videos", 30),
            ("ISA", "https://www.youtube.com/@isasurfing/streams", 0), ("ISA", "https://www.youtube.com/@isasurfing/videos", 30)]
STOP = set("the of a an and by presented pres wsl isa pro tour 2025 2026 2027 2028 surf surfing lexus bioglan bonsoy corona cero vans tudor rip curl meo vivo outerknown cup open classic championship championships world".split())


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s)


def core(name):
    name = re.split(r"presented by", name, flags=re.I)[0]
    return [w for w in norm(name).split() if w not in STOP and len(w) > 1]


def parse(html):
    out, seen = [], set()
    for m in re.finditer(r'"videoId":"([\w-]{11})"', html):
        vid = m.group(1)
        if vid in seen:
            continue
        seg = html[m.end():m.end() + 3000]
        t = re.search(r'"(?:title|headline)":\{(?:"runs":\[\{"text"|"simpleText"|"content"):"(.*?)"', seg)
        if not t:
            continue
        seen.add(vid)
        title = t.group(1)
        try:
            title = json.loads('"' + title + '"')
        except Exception:
            pass
        # the card runs until the next different video id (new lockup layout puts badges further down)
        full = html[m.end():m.end() + 9000]
        nx = re.search(r'"videoId":"(?!%s)[\w-]{11}"' % re.escape(vid), full)
        card = full[:nx.start()] if nx else full
        sch = re.search(r'Scheduled for ([^"\\]+)', card)
        live = "LIVE_NOW" in card or "BADGE_STYLE_LIVE" in card or "BADGE_STYLE_TYPE_LIVE_NOW" in card or bool(re.search(r'[\d,.]+K? watching', card))
        out.append({"id": vid, "title": title, "live": live and not sch, "upcoming": bool(sch) or "upcomingEventData" in card,
                    "scheduled": sch.group(1).strip() if sch else None})
        if len(out) >= 40:
            break
    return out


def classify(title):
    t = title.lower()
    lang = "pt" if re.search(r"ao vivo", t) else "es" if re.search(r"en vivo|competencia|finales|d[ií]a \d", t) else "en"
    if re.search(r"watch live|ao vivo|en vivo|webcast|live:|\blive\b", t) and "highlights" not in t:
        kind = "webcast"
    elif "highlights" in t:
        kind = "highlights"
    elif re.search(r"\bvs\.?\b", t):
        kind = "heat"
    elif "post show" in t or "post-show" in t:
        kind = "show"
    else:
        kind = "other"
    day = None
    m = re.search(r"(?:day|d[ií]a)\s*(\d{1,2})", t)
    if m:
        day = int(m.group(1))
    elif re.search(r"finals? day|finales|finais", t):
        day = 99
    rnd = None
    m = re.search(r"(final|semifinals?|quarterfinals?|round (?:of )?\d+|round \d|elimination round|opening round)\b", t)
    if kind == "heat" and m:
        rnd = m.group(1).title()
    return kind, lang, day, rnd


def match(title, events):
    nt = " " + norm(title) + " "
    years = set(re.findall(r"\b(20\d\d)\b", title))
    best, score = None, 0
    for e in events:
        ey = {str(e.get("start") or "")[:4], str(e.get("end") or "")[:4]}
        if years and not years & ey:
            continue
        c = core(e["name"])
        if not c:
            continue
        hit = sum(1 for w in c if f" {w} " in nt)
        need = len(c) if len(c) <= 2 else max(2, round(len(c) * .7))
        if hit >= need and hit / len(c) > score:
            best, score = e, hit / len(c)
    return best


def main():
    now = datetime.datetime.now(datetime.timezone.utc)
    try:
        prev = json.loads(OUT.read_text())
    except Exception:
        prev = {"events": {}, "fetched": {}}
    try:
        evs = json.loads(EVENTS.read_text())
        evs = evs["events"] if isinstance(evs, dict) else evs
    except Exception as e:
        print("streams: no events", e)
        return
    cur = [e for e in evs if e.get("status") not in ("completed", "finished", "cancelled")
           or (e.get("end") and e["end"] >= (now - datetime.timedelta(days=45)).date().isoformat())]
    data, fetched = prev.get("events", {}), prev.get("fetched", {})
    for org, url, every in CHANNELS:
        last = fetched.get(url)
        if every and last and (now - datetime.datetime.fromisoformat(last)).total_seconds() < every * 60:
            continue
        try:
            items = parse(requests.get(url, headers=HEADERS, timeout=30).text)
        except Exception as e:
            print("streams: fetch failed", url, e)
            continue
        if not items:
            continue
        fetched[url] = now.isoformat(timespec="seconds")
        live_ids = {v["id"] for v in items if v["live"]}
        for v in items:
            e = match(v["title"], [x for x in cur if (x.get("org") or "WSL").upper().startswith(org) or org in (x.get("host") or "")] or cur)
            if not e:
                continue
            kind, lang, day, rnd = classify(v["title"])
            rec = data.setdefault(e["id"], {"name": e["name"], "videos": []})
            old = next((x for x in rec["videos"] if x["id"] == v["id"]), None)
            if old:
                old.update(title=v["title"], live=v["live"], upcoming=v["upcoming"], scheduled=v.get("scheduled"))
                if v["live"] and not old.get("was_live"):
                    old["was_live"] = True
                continue
            rec["videos"].append({"id": v["id"], "title": v["title"], "kind": kind, "lang": lang, "day": day, "round": rnd,
                                  "live": v["live"], "upcoming": v["upcoming"], "scheduled": v.get("scheduled"), "was_live": v["live"], "org": org,
                                  "seen": now.isoformat(timespec="seconds")})
        # a stream that drops off the live list is no longer live
        if url.endswith("/streams"):
            for rec in data.values():
                for x in rec["videos"]:
                    if x.get("org") == org and x["live"] and x["id"] not in live_ids and any(i["id"] == x["id"] for i in items):
                        x["live"] = False
    for rec in data.values():
        rec["videos"].sort(key=lambda x: (x.get("day") or 0, x["seen"]))
    OUT.write_text(json.dumps({"updated": now.isoformat(timespec="seconds"), "fetched": fetched, "events": data}, ensure_ascii=False, indent=1))
    print("streams:", {k: len(v["videos"]) for k, v in data.items()})


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("streams: error, keeping previous file:", e)
        sys.exit(0)
