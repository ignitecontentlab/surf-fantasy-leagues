#!/usr/bin/env python3
"""Past-year results for every finished WSL event -> data/results_hist.json.

Reads the WSL season schedule (worldsurfleague.com/events/<year>?all=1) for event name, dates, tour and
status, then each finished event's official results page: the last round of each division gives the
winner (place 1) and runner-up (place 2). Already-stored events are not refetched.
"""
import datetime as dt, html as H, json, os, re, sys, time
import requests

HDR = {"User-Agent": "Mozilla/5.0 (compatible; SurfFantasyLeagues results)"}
BASE = "https://www.worldsurfleague.com"
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
OUT = os.path.join(D, "results_hist.json")
MON = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
TOURS = {"ct": "Championship Tour", "cs": "Challenger Series", "qs": "Qualifying Series", "mqs": "Qualifying Series",
         "wqs": "Qualifying Series", "lt": "Longboard Tour", "jun": "Junior Tour", "spec": "Specialty", "bwt": "Big Wave"}


IOC = {"United States": "USA", "Australia": "AUS", "Brazil": "BRA", "Hawaii": "HAW", "Japan": "JPN", "South Africa": "RSA",
       "France": "FRA", "Spain": "ESP", "Portugal": "POR", "Peru": "PER", "Netherlands": "NED", "Mexico": "MEX",
       "United Kingdom": "GBR", "England": "ENG", "French Polynesia": "TAH", "Tahiti": "TAH", "Italy": "ITA", "Canada": "CAN",
       "China": "CHN", "New Zealand": "NZL", "American Samoa": "ASA", "Indonesia": "INA", "Panama": "PAN", "Basque Country": "EUS",
       "Morocco": "MAR", "Ireland": "IRL", "Germany": "GER", "Finland": "FIN", "Puerto Rico": "PUR", "Argentina": "ARG",
       "Israel": "ISR", "Thailand": "THA", "Barbados": "BAR", "Costa Rica": "CRC", "Chile": "CHI", "Ecuador": "ECU",
       "El Salvador": "ESA", "Philippines": "PHI", "Taiwan": "TPE", "Chinese Taipei": "TPE", "Uruguay": "URU", "Venezuela": "VEN",
       "Senegal": "SEN", "Norway": "NOR", "Sweden": "SWE", "Switzerland": "SUI", "Korea": "KOR", "South Korea": "KOR",
       "India": "IND", "Sri Lanka": "SRI", "Fiji": "FIJ", "Guatemala": "GUA", "Nicaragua": "NCA", "Colombia": "COL",
       "Dominican Republic": "DOM", "Belgium": "BEL", "Denmark": "DEN", "Austria": "AUT", "Russia": "RUS", "Scotland": "SCO",
       "Wales": "WAL", "Jamaica": "JAM", "Trinidad and Tobago": "TTO", "Greece": "GRE", "Malta": "MLT", "Mauritius": "MRI"}


def cc(name):
    return IOC.get(name, name[:3].upper() if name else "")


def get(url):
    for i in range(3):
        try:
            r = requests.get(url, headers=HDR, timeout=40)
            if r.status_code == 200:
                return r.text
        except Exception:
            pass
        time.sleep(2 + i * 3)
    return ""


def txt(s):
    return H.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or ""))).strip()


def dates(rng, year):
    # "Jul 9 - 11", "Dec 28 - Jan 5", "Nov 25 - Dec 2"
    m = re.match(r"([A-Z][a-z]{2}) (\d+)(?: - (?:([A-Z][a-z]{2}) )?(\d+))?", rng.strip())
    if not m:
        return None, None
    m1, d1, m2, d2 = MON[m.group(1)], int(m.group(2)), m.group(3), m.group(4)
    m2 = MON[m2] if m2 else m1
    d2 = int(d2) if d2 else d1
    s = dt.date(year, m1, d1)
    e = dt.date(year + (1 if m2 < m1 else 0), m2, d2)
    return s.isoformat(), e.isoformat()


def schedule(year):
    page = get(f"{BASE}/events/{year}?all=1")
    out = []
    for row in re.findall(r'<tr class="event-\d+[^"]*">(.*?)</tr>', page, re.S):
        a = re.search(r'href="https://www\.worldsurfleague\.com/events/(\d{4})/([a-z]+)/(\d+)/([a-z0-9-]+)/main">(.*?)</a>', row, re.S)
        rng = re.search(r'event-date-range[^>]*>([^<]+)<', row)
        if not a or not rng:
            continue
        name = txt(re.sub(r'<span class="event-schedule-details__sponsor".*', "", a.group(5), flags=re.S))
        loc = txt((re.search(r'event-schedule-details__location">(.*?)</span>', row, re.S) or [None, ""])[1])
        tier = txt((re.search(r'event-tour-details__secondary">(.*?)</div>', row, re.S) or [None, ""])[1])
        st = txt((re.search(r'class="event-status[^"]*">(.*?)</span></td>', row, re.S) or [None, ""])[1])
        s, e = dates(rng.group(1), int(a.group(1)))
        out.append({"wsl_id": a.group(3), "tour": a.group(2), "tour_name": TOURS.get(a.group(2), a.group(2).upper()), "tier": tier,
                    "name": name, "location": loc, "start": s, "end": e, "status": st,
                    "url": f"{BASE}/events/{a.group(1)}/{a.group(2)}/{a.group(3)}/{a.group(4)}"})
    return out


def athletes(heat):
    out = []
    for m in re.finditer(r'class="hot-heat-athlete hot-heat-athlete--athlete-index-([^"]*)"([^>]*)>', heat):
        seg = heat[m.end(): m.end() + 5000].split('class="hot-heat-athlete hot-heat-athlete--athlete-index-')[0]
        full = re.search(r'hot-heat-athlete__name--full">([^<]+)<', seg)
        short = re.search(r'hot-heat-athlete__name--short">([^<]+)<', seg)
        c = re.search(r'athlete-country-flag[^>]*title="([^"]+)"', seg)
        sc = re.search(r'hot-heat-athlete__score">([^<]*)<', seg)
        pl = re.search(r"athlete-place-(\d+)", m.group(1))
        nm = H.unescape((full or short).group(1)).strip() if (full or short) else ""
        if nm and not nm.lower().startswith(("event seed", "seed #", "tbd")):
            try:
                total = float(sc.group(1)) if sc else None
            except ValueError:
                total = None
            out.append({"name": nm, "country": H.unescape(c.group(1)) if c else "", "place": int(pl.group(1)) if pl else None, "total": total})
    return out


def fullnames(*pages):
    out = set()
    for pg in pages:
        for n in re.findall(r'\{"name":"([^"\\]+)","imageUrl"', pg or ""):
            out.add(H.unescape(n).encode().decode("unicode_escape").encode("latin-1").decode("utf-8", "ignore") if "\\u" in n else n)
        for grp in re.findall(r'athlete[-_]names(?:\\)?":(?:\\)?"([^"\\]+)', pg or ""):
            out.update(H.unescape(x).strip() for x in grp.split(",") if x.strip())
    return out


def expand(nm, names):
    m = re.match(r"^([A-Z\u00C0-\u017F])\. (.+)$", nm)
    if not m:
        return nm
    c = [f for f in names if f.endswith(" " + m.group(2)) and f[0] == m.group(1)]
    return c[0] if len(c) == 1 else nm


def final_of(page, base, sid):
    rounds = []
    for m in re.finditer(r'<a href="[^"]*results\?roundId=(\d+)[^"]*"[^>]*>(.*?)</a>', page, re.S):
        if m.group(1) not in [r[0] for r in rounds]:
            rounds.append((m.group(1), txt(m.group(2))))
    if not rounds:
        return None
    rid, rname = rounds[-1]
    rp = get(base + "?roundId=" + rid + ("&statEventId=" + sid if sid else ""))
    heats = rp.split('class="hot-heat hot-heat--heat-id-')[1:]
    if not heats:
        return None
    fin = next((h for h in heats if re.search(r'class="heat-name">\s*Final\s*<', h)), heats[-1])
    if "heat-status-over" not in fin[:400]:
        return None
    A = [a for a in athletes(fin.split('class="hot-heat hot-heat--heat-id-')[0]) if a["place"]]
    A.sort(key=lambda a: a["place"])
    N = fullnames(page, rp)
    for a in A:
        a["name"] = expand(a["name"], N)
    if not A:
        return None
    return {"champ": A[0], "runner": A[1] if len(A) > 1 else None, "final_round": re.sub(r"\s*\d+\s+Heats?.*$", "", rname)}


def results(url):
    base = url + "/results"
    first = get(base)
    if not first:
        return None
    divs = []
    for m in re.finditer(r'results\?statEventId=(\d+)"[^>]*title="([^"]+)"', first):
        if m.group(1) not in [d[0] for d in divs]:
            divs.append((m.group(1), H.unescape(m.group(2))))
    cur = txt((re.search(r'post-event-watch-round-nav__item[^"]*selected[^"]*"[^>]*>([\s\S]*?)(?:Completed|Live|Upcoming|Standby|<div)', first) or [None, ""])[1]) or "Men's Heats"
    R = {}
    for sid, title in [(None, cur)] + [d for d in divs if d[1] != cur]:
        page = first if sid is None else get(base + "?statEventId=" + sid)
        f = final_of(page, base, sid)
        if not f:
            continue
        t = title.lower()
        g = "women" if "women" in t else "men"
        if g + "_champ" in R:
            continue
        R[g + "_champ"] = {"name": f["champ"]["name"], "country": cc(f["champ"]["country"]), "score": f["champ"]["total"]}
        if f["runner"]:
            R[g + "_runner"] = {"name": f["runner"]["name"], "country": cc(f["runner"]["country"]), "score": f["runner"]["total"]}
        time.sleep(0.6)
    return R or None


def main():
    today = dt.date.today()
    since = (today - dt.timedelta(days=366)).isoformat()
    old = json.load(open(OUT)) if os.path.exists(OUT) else {"events": {}}
    E = old.get("events", {})
    sched = []
    for y in sorted({today.year - 1, today.year}):
        sched += schedule(y)
        time.sleep(1)
    todo = [e for e in sched if e["end"] and since <= e["end"] <= today.isoformat() and e["status"].lower() == "completed"]
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 999
    n = 0
    for e in todo:
        k = e["tour"] + "-" + e["wsl_id"]
        if k in E and E[k].get("results"):
            E[k].update({x: e[x] for x in ("name", "location", "start", "end", "tier", "tour_name")})
            continue
        if n >= limit:
            break
        n += 1
        r = results(e["url"])
        E[k] = dict(e, results=r, checked=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        print(("ok " if r else "-- ") + k, e["name"], json.dumps(r)[:140] if r else "")
        time.sleep(1)
    for v in E.values():
        for x in (v.get("results") or {}).values():
            if isinstance(x, dict) and len(x.get("country", "")) > 3:
                x["country"] = cc(x["country"])
    json.dump({"updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "since": since,
               "source": "World Surf League official event results pages", "events": E}, open(OUT, "w"), ensure_ascii=False, indent=1)
    print("results_hist:", len(E), "events,", sum(1 for v in E.values() if v.get("results")), "with results")


if __name__ == "__main__":
    main()
