"""Met à jour docs/clubs.json, docs/nations.json et docs/history.json (Last Update).

Entrées : clubs.txt (un identifiant de club par ligne), cups.json (pays -> nom de la coupe),
seed.csv (facultatif). FMU_EMAIL et """Met à jour docs/clubs.json, docs/nations.json et docs/history.json (Last Update).

Entrées : clubs.txt (un identifiant de club par ligne), cups.json (pays -> nom de la coupe),
seed.csv (facultatif). FMU_EMAIL et FMU_PASSWORD en variables d'environnement.
"""
import csv, json, os, re, sys, time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

BASE = "https://footballmanagementultra.com"
ROOT = Path(__file__).parent
CLUBS, CUPS, SEED, STATE = ROOT / "clubs.txt", ROOT / "cups.json", ROOT / "seed.csv", ROOT / "state.json"
OUT, OUT_NT, OUT_HIST = ROOT / "docs" / "clubs.json", ROOT / "docs" / "nations.json", ROOT / "docs" / "history.json"
MIN_SEASON_NT = 82
PAUSE = 1.5
MAX_FAILS = 4          # échecs consécutifs avant retrait d'un club
OUTAGE_RATIO = 0.25    # au-delà, on considère que le jeu est en panne : aucun échec n'est compté
SEASON = None          # saison en cours, lue sur les pages
RICH = ROOT / "rich.txt"                      # clubs riches sans trophée (ajoutés à la main)
OUT_VAL = ROOT / "docs" / "values.json"
TOP_EVENTS = 10        # tout mouvement dans ce top est signalé dans Last Update
TOP_VALUE = 100       # taille du classement Clubs Value (rang mondial du jeu)
ECONOMY_EN = {  # au cas où le compte repasse en français
    "astronomiquement riche": "Astonishingly rich", "incroyablement riche": "Incredibly rich",
    "fantastiquement riche": "Fantastically rich", "très riche": "Very rich", "riche": "Rich",
    "très bonne situation financière": "Wealthy", "vraiment bonnes": "Really good",
    "bonnes": "Good", "correcte": "Decent", "ok": "OK", "pauvre": "Poor", "très pauvre": "Very poor",
    "grave": "Serious", "au fond du gouffre": "Rock bottom"}
COUNTRY_EN = {  # noms anglais par code pays (secours si la page du jeu est lue dans une autre langue)
    "ac": "Ascension Island", "ad": "Andorra", "ae": "United Arab Emirates", "af": "Afghanistan",
    "ag": "Antigua & Barbuda", "ai": "Anguilla", "al": "Albania", "am": "Armenia",
    "ao": "Angola", "aq": "Antarctica", "ar": "Argentina", "as": "American Samoa",
    "at": "Austria", "au": "Australia", "aw": "Aruba", "ax": "Åland Islands",
    "az": "Azerbaijan", "ba": "Bosnia & Herzegovina", "bb": "Barbados", "bd": "Bangladesh",
    "be": "Belgium", "bf": "Burkina Faso", "bg": "Bulgaria", "bh": "Bahrain",
    "bi": "Burundi", "bj": "Benin", "bl": "St. Barthélemy", "bm": "Bermuda",
    "bn": "Brunei", "bo": "Bolivia", "bq": "Caribbean Netherlands", "br": "Brazil",
    "bs": "Bahamas", "bt": "Bhutan", "bv": "Bouvet Island", "bw": "Botswana",
    "by": "Belarus", "bz": "Belize", "ca": "Canada", "cc": "Cocos (Keeling) Islands",
    "cd": "Congo - Kinshasa", "cf": "Central African Republic", "cg": "Congo - Brazzaville", "ch": "Switzerland",
    "ci": "Ivory Coast", "ck": "Cook Islands", "cl": "Chile", "cm": "Cameroon",
    "cn": "China", "co": "Colombia", "cp": "Clipperton Island", "cq": "Sark",
    "cr": "Costa Rica", "cu": "Cuba", "cv": "Cape Verde", "cw": "Curaçao",
    "cx": "Christmas Island", "cy": "Cyprus", "cz": "Czech Republic", "de": "Germany",
    "dg": "Diego Garcia", "dj": "Djibouti", "dk": "Denmark", "dm": "Dominica",
    "do": "Dominican Republic", "dz": "Algeria", "ea": "Ceuta & Melilla", "ec": "Ecuador",
    "ee": "Estonia", "eg": "Egypt", "eh": "Western Sahara", "en": "England",
    "er": "Eritrea", "es": "Spain", "et": "Ethiopia", "eu": "European Union",
    "ez": "Eurozone", "fi": "Finland", "fj": "Fiji", "fk": "Falkland Islands",
    "fm": "Micronesia", "fo": "Faroe Islands", "fr": "France", "ga": "Gabon",
    "gb": "United Kingdom", "gd": "Grenada", "ge": "Georgia", "gf": "French Guiana",
    "gg": "Guernsey", "gh": "Ghana", "gi": "Gibraltar", "gl": "Greenland",
    "gm": "Gambia", "gn": "Guinea", "gp": "Guadeloupe", "gq": "Equatorial Guinea",
    "gr": "Greece", "gs": "South Georgia & South Sandwich Islands", "gt": "Guatemala", "gu": "Guam",
    "gw": "Guinea-Bissau", "gy": "Guyana", "hk": "Hong Kong", "hm": "Heard & McDonald Islands",
    "hn": "Honduras", "hr": "Croatia", "ht": "Haiti", "hu": "Hungary",
    "ic": "Canary Islands", "id": "Indonesia", "ie": "Ireland", "il": "Israel",
    "im": "Isle of Man", "in": "India", "io": "British Indian Ocean Territory", "iq": "Iraq",
    "ir": "Iran", "is": "Iceland", "it": "Italy", "je": "Jersey",
    "jm": "Jamaica", "jo": "Jordan", "jp": "Japan", "ke": "Kenya",
    "kg": "Kyrgyzstan", "kh": "Cambodia", "ki": "Kiribati", "km": "Comoros",
    "kn": "St. Kitts & Nevis", "kp": "North Korea", "kr": "South Korea", "kw": "Kuwait",
    "ky": "Cayman Islands", "kz": "Kazakhstan", "la": "Laos", "lb": "Lebanon",
    "lc": "St. Lucia", "li": "Liechtenstein", "lk": "Sri Lanka", "lr": "Liberia",
    "ls": "Lesotho", "lt": "Lithuania", "lu": "Luxembourg", "lv": "Latvia",
    "ly": "Libya", "ma": "Morocco", "mc": "Monaco", "md": "Moldova",
    "me": "Montenegro", "mf": "St. Martin", "mg": "Madagascar", "mh": "Marshall Islands",
    "mk": "North Macedonia", "ml": "Mali", "mm": "Myanmar (Burma)", "mn": "Mongolia",
    "mo": "Macau", "mp": "Northern Mariana Islands", "mq": "Martinique", "mr": "Mauritania",
    "ms": "Montserrat", "mt": "Malta", "mu": "Mauritius", "mv": "Maldives",
    "mw": "Malawi", "mx": "Mexico", "my": "Malaysia", "mz": "Mozambique",
    "na": "Namibia", "nc": "New Caledonia", "ne": "Niger", "nf": "Norfolk Island",
    "ng": "Nigeria", "ni": "Northern Ireland", "nl": "Netherlands", "no": "Norway",
    "np": "Nepal", "nr": "Nauru", "nu": "Niue", "nz": "New Zealand",
    "om": "Oman", "pa": "Panama", "pe": "Peru", "pf": "French Polynesia",
    "pg": "Papua New Guinea", "ph": "Philippines", "pk": "Pakistan", "pl": "Poland",
    "pm": "St. Pierre & Miquelon", "pn": "Pitcairn Islands", "pr": "Puerto Rico", "ps": "Palestine",
    "pt": "Portugal", "pw": "Palau", "py": "Paraguay", "qa": "Qatar",
    "qo": "Outlying Oceania", "re": "Réunion", "ro": "Romania", "rs": "Serbia",
    "ru": "Russia", "rw": "Rwanda", "sa": "Saudi Arabia", "sb": "Solomon Islands",
    "sc": "Scotland", "sd": "Sudan", "se": "Sweden", "sg": "Singapore",
    "sh": "St. Helena", "si": "Slovenia", "sj": "Svalbard & Jan Mayen", "sk": "Slovakia",
    "sl": "Sierra Leone", "sm": "San Marino", "sn": "Senegal", "so": "Somalia",
    "sr": "Suriname", "ss": "South Sudan", "st": "São Tomé & Príncipe", "sv": "El Salvador",
    "sx": "Sint Maarten", "sy": "Syria", "sz": "Eswatini", "ta": "Tristan da Cunha",
    "tc": "Turks & Caicos Islands", "td": "Chad", "tf": "French Southern Territories", "tg": "Togo",
    "th": "Thailand", "tj": "Tajikistan", "tk": "Tokelau", "tl": "Timor-Leste",
    "tm": "Turkmenistan", "tn": "Tunisia", "to": "Tonga", "tr": "Turkey",
    "tt": "Trinidad & Tobago", "tv": "Tuvalu", "tw": "Taiwan", "tz": "Tanzania",
    "ua": "Ukraine", "ug": "Uganda", "um": "U.S. Outlying Islands", "un": "United Nations",
    "us": "United States", "uy": "Uruguay", "uz": "Uzbekistan", "va": "Vatican City",
    "vc": "St. Vincent & Grenadines", "ve": "Venezuela", "vg": "British Virgin Islands", "vi": "U.S. Virgin Islands",
    "vn": "Vietnam", "vu": "Vanuatu", "wa": "Wales", "wf": "Wallis & Futuna",
    "ws": "Samoa", "xa": "Pseudo-Accents", "xb": "Pseudo-Bidi", "xk": "Kosovo",
    "ye": "Yemen", "yt": "Mayotte", "za": "South Africa", "zm": "Zambia",
    "zw": "Zimbabwe", "zz": "Unknown Region",
}
OUT_WINS = ROOT / "docs" / "wins.json"
WINS = {}              # victoires et matchs de chaque pays, lus pendant cette exécution
VALUES = {}            # valeur et rang mondial lus pendant cette exécution

TIERS = {"UETA Champions Cup": 0, "FATA Liberty League": 0, "FITA RoW League": 0,
         "UETA Cup": 1, "FATA Copa Americana": 1, "FITA RoW Cup": 1}
NT_NAMES = {"wc": "World Cup", "eu": "EURO Championships", "am": "Cup of America",
            "af": "African Nations Cup", "asia": "Asian Cup"}


def club_id(s):
    m = re.search(r"/club/(\d+)", s)
    return m.group(1) if m else s.strip()


def jload(p, default):
    return json.loads(p.read_text("utf-8")) if p.exists() else default


def parse(html, cups):
    soup = BeautifulSoup(html, "html.parser")
    a = soup.select_one("a.mega[club_link]")
    if not a:
        return None
    m = re.search(r"var country = '(\w+)'", html)
    country = m.group(1) if m else ""
    logo = soup.select_one(".big_wings img.club_logo")
    m = re.search(r"md5=(\w+)", logo["src"]) if logo else None
    wins = []
    for im in soup.select("#trophy_carousel img"):
        mi = re.search(r"/(\d+)\.png", im.get("src", ""))
        if not mi:
            continue
        img = int(mi.group(1))
        head, _, tail = im.get("title", "").partition("<br")
        seasons = re.findall(r"\d+", tail)
        if not seasons:
            continue
        name = re.sub(r"^(?:Vainqueur de|Winner of)\s+", "", head).strip()
        if name in TIERS:
            tier = TIERS[name]
        elif img == 2:
            tier = 2
        elif img == 5:
            tier, name = 3, cups.get(country, "National Cup")
        elif img in (1, 4):
            tier = 0 if img == 1 else 1
        else:
            continue
        wins.append((tier, name, int(seasons[-1]), img))
    if not wins:
        return None
    count = Counter((w[0], w[1]) for w in wins)
    last = min(wins, key=lambda w: (-w[2], w[0]))
    return {
        "id": club_id(a["club_link"]), "name": " ".join(a.get_text().split()), "country": country,
        "logo": m.group(1) if m else "", "total": len(wins),
        "trophies": [{"tier": t, "name": n, "count": c} for (t, n), c in sorted(count.items())],
        "last": {"tier": last[0], "name": last[1], "season": last[2], "img": last[3]},
    }


def parse_history(html, code):
    """Historique d'un pays (une seule page pour toutes les saisons) : matchs joués, victoires, adversaires."""
    soup = BeautifulSoup(html, "html.parser")
    me = f"/national-teams/{code}/"
    played = wins = 0
    opponents = set()
    for li in soup.select("ul.match_list li"):
        mr = li.select_one(".match_result")
        h = li.select_one(".hometeam a[href*='/national-teams/']")
        a = li.select_one(".awayteam a[href*='/national-teams/']")
        if not (mr and h and a):
            continue
        m = re.match(r"\s*(\d+)\s*-\s*(\d+)\s*$", mr.get_text().replace("\xa0", " "))
        if not m or me not in (h["href"], a["href"]):
            continue
        gh, ga = int(m.group(1)), int(m.group(2))
        home = h["href"] == me
        played += 1
        wins += (gh > ga) if home else (ga > gh)
        other = a["href"] if home else h["href"]
        mo = re.search(r"/national-teams/([a-z]{2,3})/", other)
        if mo:
            opponents.add(mo.group(1))
    return played, wins, opponents


def parse_manager(html):
    """Sélectionneur actuel : club de la ligne « Entraîneur » (tableau sans lien de ligue), avec le pays du club."""
    soup = BeautifulSoup(html, "html.parser")
    for t in soup.select("table.zebra"):
        if t.select_one("a[league_link]"):
            continue
        a = t.select_one("a[club_link]")
        if a:
            td = a.find_parent("td")
            m = re.search(r"flag-img-([a-z]{2,3})", str(td)) if td else None
            return a["club_link"], " ".join(a.get_text().split()), (m.group(1) if m else None)
    return None, None, None


MONTHS = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July",
                                      "August", "September", "October", "November", "December"], 1)}
MANAGER_FIRST = "2026-11-14"   # premier jour de la saison 178 (début du classement des sélectionneurs)
MANAGER_SEASON = 178
OUT_MGR = ROOT / "docs" / "managers.json"


def parse_matches(html, code):
    """Matchs d'un pays avec date (AAAA-MM-JJ), identifiant, victoire éventuelle ; ordre : du plus ancien au plus récent."""
    soup = BeautifulSoup(html, "html.parser")
    me = f"/national-teams/{code}/"
    out = []
    for ul in soup.select("ul.match_list"):
        h3 = ul.find_previous_sibling("h3")
        mm = re.match(r"(\w+)_month", ul.get("id", ""))
        yr = re.search(r"(\d{4})", h3.get_text()) if h3 else None
        if not (mm and yr and mm.group(1) in MONTHS):
            continue
        month, year, day = MONTHS[mm.group(1)], int(yr.group(1)), None
        for li in ul.select("li"):
            if "date" in (li.get("class") or []):
                d = re.search(r"\d+", li.get_text())
                day = int(d.group()) if d else None
                continue
            ml = li.select_one("a.match_link")
            h = li.select_one(".hometeam a[href*='/national-teams/']")
            a = li.select_one(".awayteam a[href*='/national-teams/']")
            r = re.match(r"\s*(\d+)\s*-\s*(\d+)\s*$", ml.get_text().replace("\xa0", " ")) if ml else None
            mid = re.search(r"/matches/nt/(\d+)/", ml["href"]) if ml else None
            if not (r and mid and h and a and day and me in (h["href"], a["href"])):
                continue
            gh, ga = int(r.group(1)), int(r.group(2))
            win = (gh > ga) if h["href"] == me else (ga > gh)
            out.append({"id": int(mid.group(1)), "date": f"{year:04d}-{month:02d}-{day:02d}", "win": bool(win)})
    return out


def mandate_of(m, mandates):
    """Mandat auquel appartient un match : le dernier dont la date et l'identifiant de départ sont atteints."""
    got = None
    for i, md in enumerate(mandates):
        if m["date"] >= md["from_date"] and m["id"] > md["after_id"]:
            got = i
    return got


def track_manager(mgr, code, cid, name, matches, today, cc=None):
    """Met à jour les mandats d'un pays. Un nouveau sélectionneur ne reçoit que les matchs postérieurs à son arrivée :
    ni ceux déjà vus avant le changement (identifiant), ni ceux datés d'avant le jour où il est repéré."""
    st = mgr.get(code)
    if not st:
        st = mgr[code] = {"mandates": [{"club": cid, "name": name, "season": MANAGER_SEASON,
                                        "from_date": MANAGER_FIRST, "after_id": 0, "cc": cc}], "last_id": 0, "matches": []}
    cur = st["mandates"][-1]
    if cur["club"] != cid:
        season = SEASON or cur["season"] + 2
        st["mandates"].append({"club": cid, "name": name, "season": season, "from_date": today, "after_id": st["last_id"], "cc": cc})
        print(f"[{code}] nouveau sélectionneur : {name} (saison {season})")
    else:
        cur["name"] = name
        cur["cc"] = cc or cur.get("cc")
    st["matches"] = matches
    if matches:
        st["last_id"] = max(st["last_id"], max(m["id"] for m in matches))


def manager_table(mgr, trophies):
    """Totaux par club à partir des mandats enregistrés (recalculés à chaque fois depuis l'historique)."""
    rows = {}
    for code, st in mgr.items():
        mandates = st["mandates"]
        mine = []  # une entrée par mandat : (club, pays, détail)
        for i, md in enumerate(mandates):
            end = mandates[i + 1]["season"] - 1 if i + 1 < len(mandates) else md["season"] + 1
            r = rows.setdefault(md["club"], {"id": md["club"], "name": md["name"], "cc": md.get("cc"),
                                              "mandates": [], "played": 0, "wins": 0, "trophies": 0})
            r["name"] = md["name"]
            r["cc"] = md.get("cc") or r["cc"]
            d = {"code": code, "from": md["season"], "to": end, "played": 0, "wins": 0, "trophies": 0}
            r["mandates"].append(d)
            mine.append((r, d))
        for m in st.get("matches", []):
            i = mandate_of(m, mandates)
            if i is not None:
                r, d = mine[i]
                for x in (r, d):
                    x["played"] += 1
                    x["wins"] += m["win"]
        for season, _key in trophies.get(code, []):
            for i, md in enumerate(mandates):
                end = mandates[i + 1]["season"] if i + 1 < len(mandates) else 10**9
                if md["season"] <= season < end:
                    r, d = mine[i]
                    r["trophies"] += 1
                    d["trophies"] += 1
    for r in rows.values():
        r["mandates"].sort(key=lambda d: (-d["from"], d["code"]))
    return sorted(rows.values(), key=lambda r: (-r["trophies"], -r["wins"], -r["played"], r["name"].casefold()))


def wins_key(n):
    return (-n["wins"], -n["wins"] / max(n["played"], 1), -n["played"], n["name"].casefold())


def parse_nation(html, code):
    soup = BeautifulSoup(html, "html.parser")
    h = soup.select_one(".box_sub_header span.large")
    name = COUNTRY_EN.get(code.lower()) or (" ".join(h.get_text().split()) if h else code.upper())
    wins, unknown = [], set()
    for d in soup.select("div.clearfix"):
        m = re.search(r"/pics/trophies/(\w+?)_75pct\.png", str(d))
        s = d.select_one("span.subtle")
        if not m or not s or m.group(1).startswith("medal"):
            continue
        seasons = re.findall(r"\d+", s.get_text())
        if not seasons or int(seasons[-1]) < MIN_SEASON_NT:
            continue
        key = m.group(1)
        label = NT_NAMES.get(key)
        if not label:
            unknown.add(key)
            label = " ".join(d.get_text().replace(s.get_text(), "").split()) or key
        wins.append((0 if key == "wc" else 1, label, int(seasons[-1])))
    table = next((t for t in soup.select("table.zebra") if t.select_one("a[league_link]")), None)
    clubs = [a["club_link"] for a in table.select("a[club_link]")] if table else []
    links = set(re.findall(r"/national-teams/([a-z]{2,3})/", html))
    return name, wins, clubs, links, unknown


def sort_key(c):
    by_tier = [sum(t["count"] for t in c["trophies"] if t["tier"] == i) for i in range(4)]
    return (-c["total"], -c["last"]["season"], c["last"]["tier"], *[-n for n in by_tier], c["name"].casefold())


def nt_key(n):
    return (-n["total"], -n["last"]["season"], n["last"]["tier"], n["name"].casefold())


def rank_and_moves(ranked, old):
    """Numérote et calcule les flèches. Si l'ordre est inchangé, on garde les flèches précédentes."""
    for n, c in enumerate(ranked, 1):
        c["rank"] = n
    same = [c["id" if "id" in c else "code"] for c in ranked] == [k for k in old]
    for c in ranked:
        k = c["id" if "id" in c else "code"]
        o = old.get(k)
        if o is None:
            c["move"] = "new"
        elif same:
            c["move"] = o.get("move", 0)
        else:
            c["move"] = o["rank"] - c["rank"]


def ref_of(x):
    """Données pour afficher le logo (club) ou le drapeau (pays) dans le Last Update."""
    return {"id": x["id"], "logo": x.get("logo", "")} if "id" in x else {"code": x["code"]}


def EV(label, kind, p, text, ref):
    """Événement : texte anglais (secours) + type et paramètres pour que le site le traduise."""
    return (label, text, {**ref, "k": kind, "p": p})


def diff_events(old, new, label, baseline, removed=()):
    ev = []
    if not baseline:
        return ev
    for k, n in new.items():
        o = old.get(k)
        last = f"{n['last']['name']} (S{n['last']['season']})"
        if o is None:
            what = f"its first major trophy: {last}" if n["total"] == 1 else f"{n['total']} major trophies, latest: {last}"
            ev.append(EV(label, "enter_first" if n["total"] == 1 else "enter_many",
                         {"n": n["name"], "l": last, "c": n["total"]},
                         f"Congratulations to {n['name']} who enters the ranking with {what}", ref_of(n)))
        elif n["total"] > o["total"]:
            d = n["total"] - o["total"]
            what = last if d == 1 else f"{d} major trophies, latest: {last}"
            ev.append(EV(label, "win1" if d == 1 else "winN", {"n": n["name"], "l": last, "c": d, "t": n["total"]},
                         f"Congratulations to {n['name']} who wins {what}, now {n['total']} major trophies", ref_of(n)))
    for k in removed:
        o = old.get(k)
        if o:
            ev.append(EV(label, "removed", {"n": o["name"], "d": MAX_FAILS},
                         f"{o['name']} is removed from the ranking (page unreadable for {MAX_FAILS} days)", ref_of(o)))
    return ev


def login(pg):
    pg.goto(BASE + "/", wait_until="networkidle")
    pw = pg.locator("input[type=password]").first
    form = pw.locator("xpath=ancestor::form[1]")
    form.locator("input[type=email], input[type=text]").first.fill(os.environ["FMU_EMAIL"])
    pw.fill(os.environ["FMU_PASSWORD"])
    pw.press("Enter")
    pg.wait_for_load_state("networkidle")
    time.sleep(3)
    if pg.locator("input[type=password]").count():
        pg.screenshot(path="login_debug.png")
        sys.exit("Connexion échouée : voir login_debug.png")


def seed_rows():
    with open(SEED, encoding="utf-8") as f:
        return [r for r in csv.reader(f) if len(r) > 5 and "/club/" in r[3]]


def learn_cups(data, cups):
    for r in seed_rows():
        c = data.get(club_id(r[3]))
        if not c or c["country"] in cups:
            continue
        dom = [re.sub(r" \(\d+\)\s*$", "", x).strip() for x in r[5].split(" | ")]
        dom = [x for x in dom if x not in TIERS]
        has_league = any(t["tier"] == 2 for t in c["trophies"])
        if len(dom) == 2:
            cups[c["country"]] = dom[1]
        elif len(dom) == 1 and not has_league:
            cups[c["country"]] = dom[0]


def parse_value(html):
    """Valeur du club, rang mondial (3e rang du bloc : ligue, pays, monde) et statut économique.
    Tout est ancré sur le bloc « Valeur du club » (l'élément icon_cash suivi de la ligne des 3 rangs)."""
    soup = BeautifulSoup(html, "html.parser")
    for mega in soup.select("div.mega"):
        cash = mega.select_one("span.icon_cash")
        ranks = mega.find_next_sibling("div")
        globe = ranks.select_one("span.globe") if ranks else None
        if not cash or not globe:
            continue
        val = mega.select_one(".grey_box ib:last-child span")
        ib = globe.find_parent("ib")
        nxt = ib.find_next_sibling("ib") if ib else None
        r = re.match(r"\s*#\s*(\d[\d,.\s\u00a0\u202f]*)", nxt.find(string=True) or "") if nxt else None
        if not val or not r:
            continue
        eco = ""
        row = ranks.find_next_sibling("h3")
        row = row.find_next_sibling("div") if row else None   # ligne du championnat
        row = row.find_next_sibling("div") if row else None   # ligne des finances
        ibs = row.find_all("ib", recursive=False) if row else []
        if len(ibs) >= 2:
            eco = ibs[1].get_text(strip=True)
        eco = ECONOMY_EN.get(eco.casefold(), eco)
        return {"value": val.get_text(strip=True), "rank": int(re.sub(r"\D", "", r.group(1))), "economy": eco}
    return None


def parse_basic(html):
    soup = BeautifulSoup(html, "html.parser")
    a = soup.select_one("a.mega[club_link]")
    if not a:
        return None
    m = re.search(r"var country = '(\w+)'", html)
    logo = soup.select_one(".big_wings img.club_logo")
    ml = re.search(r"md5=(\w+)", logo["src"]) if logo else None
    return {"id": club_id(a["club_link"]), "name": " ".join(a.get_text().split()),
            "country": m.group(1) if m else "", "logo": ml.group(1) if ml else ""}


def keep_value(html):
    v, b = parse_value(html), parse_basic(html)
    if v and b:
        VALUES[b["id"]] = {**b, **v}
        return True
    return False


def read_club(pg, cid, cups, data):
    """Renvoie True si la page est lisible (trophées). La valeur du club est lue au passage."""
    global SEASON
    try:
        pg.goto(f"{BASE}/club/{cid}/", wait_until="domcontentloaded")
        html = pg.content()
        m = re.search(r"season_max = (\d+)", html)
        if m:
            SEASON = int(m.group(1))
        keep_value(html)
        c = parse(html, cups)
    except Exception as e:
        print(f"[{cid}] erreur : {e}")
        c = None
    time.sleep(PAUSE)
    if c:
        data[cid] = c
    return bool(c)


def read_rich(pg, cid):
    """Club ajouté à la main dans rich.txt : on ne lit que sa valeur."""
    try:
        pg.goto(f"{BASE}/club/{cid}/", wait_until="domcontentloaded")
        ok = keep_value(pg.content())
    except Exception as e:
        print(f"[{cid}] erreur : {e}")
        ok = False
    time.sleep(PAUSE)
    return ok


def value_moves(top, old):
    """Flèches du classement par valeur : le rang est le rang mondial du jeu."""
    if not old:
        for c in top:
            c["move"] = 0
        return
    same = {k: v["rank"] for k, v in old.items()} == {c["id"]: c["rank"] for c in top}
    for c in top:
        o = old.get(c["id"])
        c["move"] = "new" if o is None else (o.get("move", 0) if same else o["rank"] - c["rank"])


def main():
    if not CLUBS.exists() and SEED.exists():
        CLUBS.write_text("\n".join(club_id(r[3]) for r in seed_rows()) + "\n", encoding="utf-8")
    ids = list(dict.fromkeys(club_id(l) for l in CLUBS.read_text(encoding="utf-8").splitlines()
                             if l.strip() and not l.startswith("#")))
    rich_ids = []
    if RICH.exists():
        rich_ids = list(dict.fromkeys(club_id(l) for l in RICH.read_text(encoding="utf-8").splitlines()
                                      if l.strip() and not l.startswith("#")))
        rich_ids = [c for c in rich_ids if c not in set(ids)]
    cups = jload(CUPS, {})
    old = {c["id"]: c for c in jload(OUT, {"clubs": []})["clubs"]}
    old_nt = {n["code"]: n for n in jload(OUT_NT, {"nations": []})["nations"]}
    state = jload(STATE, {"fails": {}})
    fails = state["fails"]
    mgr = state.setdefault("mgr", {})   # sélectionneurs : mandats et matchs depuis la saison 178
    nt_trophies = {}                     # (saison, trophée) des pays depuis la saison 178
    today_d = datetime.now(timezone.utc).date().isoformat()
    data, nations, new_clubs, unknown, failed = {}, [], [], set(), []
    known = set(ids)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page()
        login(pg)
        for i, cid in enumerate(ids, 1):
            if not read_club(pg, cid, cups, data):
                failed.append(cid)
            if i % 50 == 0:
                print(f"{i}/{len(ids)} clubs lus", flush=True)
        queue = sorted({c["country"] for c in data.values() if c["country"]})
        seen = set(queue)
        while queue:
            code = queue.pop(0)
            try:
                pg.goto(f"{BASE}/national-teams/{code}/", wait_until="domcontentloaded")
                nhtml = pg.content()
                name, wins, winners, links, unk = parse_nation(nhtml, code)
                mcid, mname, mcc = parse_manager(nhtml)
                nt_trophies[code] = [(w[2], w[1]) for w in wins if w[2] >= MANAGER_SEASON]
            except Exception as e:
                print(f"[{code}] erreur : {e}")
                continue
            unknown |= unk
            try:  # historique complet du pays (une seule page) : matchs et victoires
                pg.goto(f"{BASE}/history/national-teams/{code}/", wait_until="domcontentloaded")
                hhtml = pg.content()
                played, nwins, opp = parse_history(hhtml, code)
                if mcid:
                    track_manager(mgr, code, mcid, mname, [m for m in parse_matches(hhtml, code) if m["date"] >= MANAGER_FIRST], today_d, mcc)
                if played:
                    WINS[code] = {"code": code, "name": COUNTRY_EN.get(code, name), "played": played, "wins": nwins,
                                  "pct": round(100 * nwins / played, 1)}
                for l in opp - seen:
                    seen.add(l)
                    queue.append(l)
            except Exception as e:
                print(f"[{code}] historique illisible : {e}")
            time.sleep(PAUSE)
            for cid in winners:
                if cid not in known:
                    known.add(cid)
                    new_clubs.append(cid)
            for l in links - seen:
                seen.add(l)
                queue.append(l)
            if wins:
                count = Counter((w[0], w[1]) for w in wins)
                last = min(wins, key=lambda w: (-w[2], w[0]))
                nations.append({
                    "code": code, "name": name, "total": len(wins),
                    "trophies": [{"tier": t, "name": n, "count": c} for (t, n), c in sorted(count.items())],
                    "last": {"tier": last[0], "name": last[1], "season": last[2]}})
            time.sleep(PAUSE)
        for cid in new_clubs:
            if read_club(pg, cid, cups, data):
                ids.append(cid)
                print(f"Nouveau club ajouté : {data[cid]['name']} ({cid})")
        for cid in rich_ids:  # clubs riches sans trophée : seule leur valeur est lue
            if cid not in VALUES:
                read_rich(pg, cid)
        browser.close()

    # Échecs de lecture : un club n'est retiré qu'après MAX_FAILS jours d'échec consécutifs
    removed = []
    outage = len(failed) > OUTAGE_RATIO * max(len(ids), 1)
    if outage:
        print(f"{len(failed)} clubs illisibles : panne probable, aucun échec n'est compté.")
    for cid in ids:
        if cid in data:
            fails.pop(cid, None)
        elif not outage:
            fails[cid] = fails.get(cid, 0) + 1
            if fails[cid] >= MAX_FAILS:
                removed.append(cid)
                fails.pop(cid)
        if cid not in data and cid not in removed and cid in old:
            data[cid] = old[cid]  # on garde l'ancienne donnée en attendant
    ids = [c for c in ids if c not in removed]

    # Clubs Value : valeur et rang mondial (clubs avec trophées + rich.txt)
    ov = jload(OUT_VAL, {"clubs": []})
    old_v = {c["id"]: c for c in ov["clubs"]} if ov.get("version") == 2 else {}
    vrank, vfails = state.setdefault("vrank2", {}), state.setdefault("vfails2", {})
    for cid in removed:
        vrank.pop(cid, None)
        vfails.pop(cid, None)
    vals, value_events = {}, []
    for cid in dict.fromkeys(ids + rich_ids):
        if cid in VALUES:
            v = VALUES[cid]
            vals[cid] = v
            vfails.pop(cid, None)
            prev, now = vrank.get(cid), v["rank"]
            ref = {"id": cid, "logo": v["logo"]}
            if now <= TOP_VALUE and (prev is None and old_v and cid not in old_v or prev is not None and prev > TOP_VALUE):
                value_events.append(EV("Clubs Value", "v100in", {"n": v["name"], "r": now, "v": v["value"]},
                                       f"Congratulations to {v['name']} who enters the top {TOP_VALUE} at #{now} (value {v['value']})", ref))
            elif prev is not None and prev <= TOP_VALUE < now:
                value_events.append(EV("Clubs Value", "v100out", {"n": v["name"], "r": now},
                                       f"{v['name']} drops out of the top {TOP_VALUE} (now #{now})", ref))
            elif prev is not None and prev != now and (prev <= TOP_EVENTS or now <= TOP_EVENTS) and now <= TOP_VALUE:
                # tout mouvement touchant le top 10
                if prev > TOP_EVENTS:
                    kind, txt = "v10in", f"Congratulations to {v['name']} who enters the top {TOP_EVENTS} at #{now} (from #{prev})"
                elif now > TOP_EVENTS:
                    kind, txt = "v10out", f"{v['name']} drops out of the top {TOP_EVENTS} (from #{prev} to #{now})"
                elif now < prev:
                    kind, txt = "vup", f"Congratulations to {v['name']} who moves up from #{prev} to #{now}"
                else:
                    kind, txt = "vdown", f"{v['name']} moves down from #{prev} to #{now}"
                value_events.append(EV("Clubs Value", kind, {"n": v["name"], "f": prev, "r": now}, txt, ref))
            vrank[cid] = now
        elif not outage:
            vfails[cid] = vfails.get(cid, 0) + 1
            if vfails[cid] >= MAX_FAILS:
                vfails.pop(cid)
                vrank.pop(cid, None)
                print(f"Valeur illisible depuis {MAX_FAILS} jours, club retiré de Clubs Value : {cid}")
            elif cid in old_v:
                vals[cid] = old_v[cid]
        elif cid in old_v:
            vals[cid] = old_v[cid]
    top = sorted((v for v in vals.values() if v["rank"] <= TOP_VALUE), key=lambda v: (v["rank"], v["name"].casefold()))
    value_moves(top, old_v)
    if len(top) > TOP_VALUE:
        print(f"ATTENTION : {len(top)} clubs avec un rang <= {TOP_VALUE}, la lecture du rang est suspecte.")
    missing_ranks = [r for r in range(1, TOP_VALUE + 1) if r not in {v["rank"] for v in top}]

    CLUBS.write_text("\n".join(ids) + "\n", encoding="utf-8")
    STATE.write_text(json.dumps(state), encoding="utf-8")

    if SEED.exists():
        learn_cups(data, cups)
        CUPS.write_text(json.dumps(cups, ensure_ascii=False, indent=1), encoding="utf-8")
    for c in data.values():
        for t in c["trophies"] + [c["last"]]:
            if t["tier"] == 3:
                t["name"] = cups.get(c["country"], t["name"])
    for cid in removed:
        data.pop(cid, None)

    ranked = sorted(data.values(), key=sort_key)
    rank_and_moves(ranked, old)
    # Countries Wins : un pays dont l'historique est illisible garde sa dernière valeur
    old_w = {n["code"]: n for n in jload(OUT_WINS, {"nations": []})["nations"]}
    for code, o in old_w.items():
        WINS.setdefault(code, {k: o[k] for k in ("code", "name", "played", "wins", "pct")})
    ranked_w = sorted(WINS.values(), key=wins_key)
    rank_and_moves(ranked_w, old_w)
    if not old_w:  # premier calcul : pas de « NEW » pour tout le monde
        for n in ranked_w:
            n["move"] = 0
    ranked_nt = sorted(nations, key=nt_key)
    rank_and_moves(ranked_nt, old_nt)

    # Countries Wins : tout mouvement touchant le top 10 est annoncé
    wins_events = []
    for n in ranked_w:
        prev = old_w.get(n["code"], {}).get("rank") if old_w else None
        now, ref = n["rank"], {"code": n["code"]}
        if old_w and prev is None and now <= TOP_EVENTS:
            prev = TOP_EVENTS + 1  # nouveau venu directement dans le top 10
        if prev is None or prev == now or min(prev, now) > TOP_EVENTS:
            continue
        p = {"n": n["name"], "f": prev, "r": now}
        if prev > TOP_EVENTS:
            kind, txt = "w10in", f"Congratulations to {n['name']} who enters the top {TOP_EVENTS} at #{now} (from #{prev})"
        elif now > TOP_EVENTS:
            kind, txt = "w10out", f"{n['name']} drops out of the top {TOP_EVENTS} (from #{prev} to #{now})"
        elif now < prev:
            kind, txt = "wup", f"Congratulations to {n['name']} who moves up from #{prev} to #{now}"
        else:
            kind, txt = "wdown", f"{n['name']} moves down from #{prev} to #{now}"
        wins_events.append(EV("Countries Wins", kind, p, txt, ref))

    managers = manager_table({c: s_ for c, s_ in mgr.items()}, nt_trophies)
    for i, r in enumerate(managers, 1):
        r["rank"] = i
        r["logo"] = (data.get(r["id"]) or VALUES.get(r["id"]) or {}).get("logo")
    today = datetime.now(timezone.utc).date().isoformat()
    events = (diff_events(old, {c["id"]: c for c in ranked}, "Clubs Trophies", bool(old), removed)
              + diff_events(old_nt, {n["code"]: n for n in ranked_nt}, "Countries Trophies", bool(old_nt))
              + value_events + wins_events)
    hist = jload(OUT_HIST, {"events": []})["events"]
    new_ev = [{"date": today, "season": SEASON, "ranking": r, "text": t, "ref": ref} for r, t, ref in events]
    for e in new_ev:
        print("Last Update :", e["ranking"], "-", e["text"])
    stamp = datetime.now(timezone.utc).isoformat(timespec="minutes")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"updated": stamp, "clubs": ranked}, ensure_ascii=False), encoding="utf-8")
    OUT_NT.write_text(json.dumps({"updated": stamp, "nations": ranked_nt}, ensure_ascii=False), encoding="utf-8")
    OUT_WINS.write_text(json.dumps({"updated": stamp, "nations": ranked_w}, ensure_ascii=False), encoding="utf-8")
    print(f"Countries Wins : {len(ranked_w)} pays classés.")
    OUT_MGR.write_text(json.dumps({"updated": stamp, "managers": managers}, ensure_ascii=False), encoding="utf-8")
    print(f"Countries Managers : {len(managers)} clubs classés.")
    OUT_HIST.write_text(json.dumps({"events": (new_ev + hist)[:3000]}, ensure_ascii=False), encoding="utf-8")
    OUT_VAL.write_text(json.dumps({"version": 2, "updated": stamp, "top": TOP_VALUE, "missing": missing_ranks, "clubs": top},
                                  ensure_ascii=False), encoding="utf-8")
    if missing_ranks:
        print(f"Clubs Value : {len(missing_ranks)} places manquantes, à compléter dans rich.txt :",
              ", ".join(f"#{r}" for r in missing_ranks))
    missing = sorted({c["country"] for c in ranked if c["country"] not in cups})
    if missing:
        print("Coupe inconnue pour ces pays (à ajouter dans cups.json) :", ", ".join(missing))
    if unknown:
        print("Codes de trophées de sélections inconnus (à me signaler) :", ", ".join(sorted(unknown)))


if __name__ == "__main__":
    main()
 en variables d'environnement.
"""
import csv, json, os, re, sys, time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

BASE = "https://footballmanagementultra.com"
ROOT = Path(__file__).parent
CLUBS, CUPS, SEED, STATE = ROOT / "clubs.txt", ROOT / "cups.json", ROOT / "seed.csv", ROOT / "state.json"
OUT, OUT_NT, OUT_HIST = ROOT / "docs" / "clubs.json", ROOT / "docs" / "nations.json", ROOT / "docs" / "history.json"
MIN_SEASON_NT = 82
PAUSE = 1.5
MAX_FAILS = 4          # échecs consécutifs avant retrait d'un club
OUTAGE_RATIO = 0.25    # au-delà, on considère que le jeu est en panne : aucun échec n'est compté
SEASON = None          # saison en cours, lue sur les pages
RICH = ROOT / "rich.txt"                      # clubs riches sans trophée (ajoutés à la main)
OUT_VAL = ROOT / "docs" / "values.json"
TOP_EVENTS = 10        # tout mouvement dans ce top est signalé dans Last Update
TOP_VALUE = 100       # taille du classement Clubs Value (rang mondial du jeu)
ECONOMY_EN = {  # au cas où le compte repasse en français
    "astronomiquement riche": "Astonishingly rich", "incroyablement riche": "Incredibly rich",
    "fantastiquement riche": "Fantastically rich", "très riche": "Very rich", "riche": "Rich",
    "très bonne situation financière": "Wealthy", "vraiment bonnes": "Really good",
    "bonnes": "Good", "correcte": "Decent", "ok": "OK", "pauvre": "Poor", "très pauvre": "Very poor",
    "grave": "Serious", "au fond du gouffre": "Rock bottom"}
COUNTRY_EN = {  # noms anglais par code pays (secours si la page du jeu est lue dans une autre langue)
    "ac": "Ascension Island", "ad": "Andorra", "ae": "United Arab Emirates", "af": "Afghanistan",
    "ag": "Antigua & Barbuda", "ai": "Anguilla", "al": "Albania", "am": "Armenia",
    "ao": "Angola", "aq": "Antarctica", "ar": "Argentina", "as": "American Samoa",
    "at": "Austria", "au": "Australia", "aw": "Aruba", "ax": "Åland Islands",
    "az": "Azerbaijan", "ba": "Bosnia & Herzegovina", "bb": "Barbados", "bd": "Bangladesh",
    "be": "Belgium", "bf": "Burkina Faso", "bg": "Bulgaria", "bh": "Bahrain",
    "bi": "Burundi", "bj": "Benin", "bl": "St. Barthélemy", "bm": "Bermuda",
    "bn": "Brunei", "bo": "Bolivia", "bq": "Caribbean Netherlands", "br": "Brazil",
    "bs": "Bahamas", "bt": "Bhutan", "bv": "Bouvet Island", "bw": "Botswana",
    "by": "Belarus", "bz": "Belize", "ca": "Canada", "cc": "Cocos (Keeling) Islands",
    "cd": "Congo - Kinshasa", "cf": "Central African Republic", "cg": "Congo - Brazzaville", "ch": "Switzerland",
    "ci": "Ivory Coast", "ck": "Cook Islands", "cl": "Chile", "cm": "Cameroon",
    "cn": "China", "co": "Colombia", "cp": "Clipperton Island", "cq": "Sark",
    "cr": "Costa Rica", "cu": "Cuba", "cv": "Cape Verde", "cw": "Curaçao",
    "cx": "Christmas Island", "cy": "Cyprus", "cz": "Czech Republic", "de": "Germany",
    "dg": "Diego Garcia", "dj": "Djibouti", "dk": "Denmark", "dm": "Dominica",
    "do": "Dominican Republic", "dz": "Algeria", "ea": "Ceuta & Melilla", "ec": "Ecuador",
    "ee": "Estonia", "eg": "Egypt", "eh": "Western Sahara", "en": "England",
    "er": "Eritrea", "es": "Spain", "et": "Ethiopia", "eu": "European Union",
    "ez": "Eurozone", "fi": "Finland", "fj": "Fiji", "fk": "Falkland Islands",
    "fm": "Micronesia", "fo": "Faroe Islands", "fr": "France", "ga": "Gabon",
    "gb": "United Kingdom", "gd": "Grenada", "ge": "Georgia", "gf": "French Guiana",
    "gg": "Guernsey", "gh": "Ghana", "gi": "Gibraltar", "gl": "Greenland",
    "gm": "Gambia", "gn": "Guinea", "gp": "Guadeloupe", "gq": "Equatorial Guinea",
    "gr": "Greece", "gs": "South Georgia & South Sandwich Islands", "gt": "Guatemala", "gu": "Guam",
    "gw": "Guinea-Bissau", "gy": "Guyana", "hk": "Hong Kong", "hm": "Heard & McDonald Islands",
    "hn": "Honduras", "hr": "Croatia", "ht": "Haiti", "hu": "Hungary",
    "ic": "Canary Islands", "id": "Indonesia", "ie": "Ireland", "il": "Israel",
    "im": "Isle of Man", "in": "India", "io": "British Indian Ocean Territory", "iq": "Iraq",
    "ir": "Iran", "is": "Iceland", "it": "Italy", "je": "Jersey",
    "jm": "Jamaica", "jo": "Jordan", "jp": "Japan", "ke": "Kenya",
    "kg": "Kyrgyzstan", "kh": "Cambodia", "ki": "Kiribati", "km": "Comoros",
    "kn": "St. Kitts & Nevis", "kp": "North Korea", "kr": "South Korea", "kw": "Kuwait",
    "ky": "Cayman Islands", "kz": "Kazakhstan", "la": "Laos", "lb": "Lebanon",
    "lc": "St. Lucia", "li": "Liechtenstein", "lk": "Sri Lanka", "lr": "Liberia",
    "ls": "Lesotho", "lt": "Lithuania", "lu": "Luxembourg", "lv": "Latvia",
    "ly": "Libya", "ma": "Morocco", "mc": "Monaco", "md": "Moldova",
    "me": "Montenegro", "mf": "St. Martin", "mg": "Madagascar", "mh": "Marshall Islands",
    "mk": "North Macedonia", "ml": "Mali", "mm": "Myanmar (Burma)", "mn": "Mongolia",
    "mo": "Macau", "mp": "Northern Mariana Islands", "mq": "Martinique", "mr": "Mauritania",
    "ms": "Montserrat", "mt": "Malta", "mu": "Mauritius", "mv": "Maldives",
    "mw": "Malawi", "mx": "Mexico", "my": "Malaysia", "mz": "Mozambique",
    "na": "Namibia", "nc": "New Caledonia", "ne": "Niger", "nf": "Norfolk Island",
    "ng": "Nigeria", "ni": "Northern Ireland", "nl": "Netherlands", "no": "Norway",
    "np": "Nepal", "nr": "Nauru", "nu": "Niue", "nz": "New Zealand",
    "om": "Oman", "pa": "Panama", "pe": "Peru", "pf": "French Polynesia",
    "pg": "Papua New Guinea", "ph": "Philippines", "pk": "Pakistan", "pl": "Poland",
    "pm": "St. Pierre & Miquelon", "pn": "Pitcairn Islands", "pr": "Puerto Rico", "ps": "Palestine",
    "pt": "Portugal", "pw": "Palau", "py": "Paraguay", "qa": "Qatar",
    "qo": "Outlying Oceania", "re": "Réunion", "ro": "Romania", "rs": "Serbia",
    "ru": "Russia", "rw": "Rwanda", "sa": "Saudi Arabia", "sb": "Solomon Islands",
    "sc": "Scotland", "sd": "Sudan", "se": "Sweden", "sg": "Singapore",
    "sh": "St. Helena", "si": "Slovenia", "sj": "Svalbard & Jan Mayen", "sk": "Slovakia",
    "sl": "Sierra Leone", "sm": "San Marino", "sn": "Senegal", "so": "Somalia",
    "sr": "Suriname", "ss": "South Sudan", "st": "São Tomé & Príncipe", "sv": "El Salvador",
    "sx": "Sint Maarten", "sy": "Syria", "sz": "Eswatini", "ta": "Tristan da Cunha",
    "tc": "Turks & Caicos Islands", "td": "Chad", "tf": "French Southern Territories", "tg": "Togo",
    "th": "Thailand", "tj": "Tajikistan", "tk": "Tokelau", "tl": "Timor-Leste",
    "tm": "Turkmenistan", "tn": "Tunisia", "to": "Tonga", "tr": "Turkey",
    "tt": "Trinidad & Tobago", "tv": "Tuvalu", "tw": "Taiwan", "tz": "Tanzania",
    "ua": "Ukraine", "ug": "Uganda", "um": "U.S. Outlying Islands", "un": "United Nations",
    "us": "United States", "uy": "Uruguay", "uz": "Uzbekistan", "va": "Vatican City",
    "vc": "St. Vincent & Grenadines", "ve": "Venezuela", "vg": "British Virgin Islands", "vi": "U.S. Virgin Islands",
    "vn": "Vietnam", "vu": "Vanuatu", "wa": "Wales", "wf": "Wallis & Futuna",
    "ws": "Samoa", "xa": "Pseudo-Accents", "xb": "Pseudo-Bidi", "xk": "Kosovo",
    "ye": "Yemen", "yt": "Mayotte", "za": "South Africa", "zm": "Zambia",
    "zw": "Zimbabwe", "zz": "Unknown Region",
}
OUT_WINS = ROOT / "docs" / "wins.json"
WINS = {}              # victoires et matchs de chaque pays, lus pendant cette exécution
VALUES = {}            # valeur et rang mondial lus pendant cette exécution

TIERS = {"UETA Champions Cup": 0, "FATA Liberty League": 0, "FITA RoW League": 0,
         "UETA Cup": 1, "FATA Copa Americana": 1, "FITA RoW Cup": 1}
NT_NAMES = {"wc": "World Cup", "eu": "EURO Championships", "am": "Cup of America",
            "af": "African Nations Cup", "asia": "Asian Cup"}


def club_id(s):
    m = re.search(r"/club/(\d+)", s)
    return m.group(1) if m else s.strip()


def jload(p, default):
    return json.loads(p.read_text("utf-8")) if p.exists() else default


def parse(html, cups):
    soup = BeautifulSoup(html, "html.parser")
    a = soup.select_one("a.mega[club_link]")
    if not a:
        return None
    m = re.search(r"var country = '(\w+)'", html)
    country = m.group(1) if m else ""
    logo = soup.select_one(".big_wings img.club_logo")
    m = re.search(r"md5=(\w+)", logo["src"]) if logo else None
    wins = []
    for im in soup.select("#trophy_carousel img"):
        mi = re.search(r"/(\d+)\.png", im.get("src", ""))
        if not mi:
            continue
        img = int(mi.group(1))
        head, _, tail = im.get("title", "").partition("<br")
        seasons = re.findall(r"\d+", tail)
        if not seasons:
            continue
        name = re.sub(r"^(?:Vainqueur de|Winner of)\s+", "", head).strip()
        if name in TIERS:
            tier = TIERS[name]
        elif img == 2:
            tier = 2
        elif img == 5:
            tier, name = 3, cups.get(country, "National Cup")
        elif img in (1, 4):
            tier = 0 if img == 1 else 1
        else:
            continue
        wins.append((tier, name, int(seasons[-1]), img))
    if not wins:
        return None
    count = Counter((w[0], w[1]) for w in wins)
    last = min(wins, key=lambda w: (-w[2], w[0]))
    return {
        "id": club_id(a["club_link"]), "name": " ".join(a.get_text().split()), "country": country,
        "logo": m.group(1) if m else "", "total": len(wins),
        "trophies": [{"tier": t, "name": n, "count": c} for (t, n), c in sorted(count.items())],
        "last": {"tier": last[0], "name": last[1], "season": last[2], "img": last[3]},
    }


def parse_history(html, code):
    """Historique d'un pays (une seule page pour toutes les saisons) : matchs joués, victoires, adversaires."""
    soup = BeautifulSoup(html, "html.parser")
    me = f"/national-teams/{code}/"
    played = wins = 0
    opponents = set()
    for li in soup.select("ul.match_list li"):
        mr = li.select_one(".match_result")
        h = li.select_one(".hometeam a[href*='/national-teams/']")
        a = li.select_one(".awayteam a[href*='/national-teams/']")
        if not (mr and h and a):
            continue
        m = re.match(r"\s*(\d+)\s*-\s*(\d+)\s*$", mr.get_text().replace("\xa0", " "))
        if not m or me not in (h["href"], a["href"]):
            continue
        gh, ga = int(m.group(1)), int(m.group(2))
        home = h["href"] == me
        played += 1
        wins += (gh > ga) if home else (ga > gh)
        other = a["href"] if home else h["href"]
        mo = re.search(r"/national-teams/([a-z]{2,3})/", other)
        if mo:
            opponents.add(mo.group(1))
    return played, wins, opponents


def wins_key(n):
    return (-n["wins"], -n["wins"] / max(n["played"], 1), -n["played"], n["name"].casefold())


def parse_nation(html, code):
    soup = BeautifulSoup(html, "html.parser")
    h = soup.select_one(".box_sub_header span.large")
    name = COUNTRY_EN.get(code.lower()) or (" ".join(h.get_text().split()) if h else code.upper())
    wins, unknown = [], set()
    for d in soup.select("div.clearfix"):
        m = re.search(r"/pics/trophies/(\w+?)_75pct\.png", str(d))
        s = d.select_one("span.subtle")
        if not m or not s or m.group(1).startswith("medal"):
            continue
        seasons = re.findall(r"\d+", s.get_text())
        if not seasons or int(seasons[-1]) < MIN_SEASON_NT:
            continue
        key = m.group(1)
        label = NT_NAMES.get(key)
        if not label:
            unknown.add(key)
            label = " ".join(d.get_text().replace(s.get_text(), "").split()) or key
        wins.append((0 if key == "wc" else 1, label, int(seasons[-1])))
    table = next((t for t in soup.select("table.zebra") if t.select_one("a[league_link]")), None)
    clubs = [a["club_link"] for a in table.select("a[club_link]")] if table else []
    links = set(re.findall(r"/national-teams/([a-z]{2,3})/", html))
    return name, wins, clubs, links, unknown


def sort_key(c):
    by_tier = [sum(t["count"] for t in c["trophies"] if t["tier"] == i) for i in range(4)]
    return (-c["total"], -c["last"]["season"], c["last"]["tier"], *[-n for n in by_tier], c["name"].casefold())


def nt_key(n):
    return (-n["total"], -n["last"]["season"], n["last"]["tier"], n["name"].casefold())


def rank_and_moves(ranked, old):
    """Numérote et calcule les flèches. Si l'ordre est inchangé, on garde les flèches précédentes."""
    for n, c in enumerate(ranked, 1):
        c["rank"] = n
    same = [c["id" if "id" in c else "code"] for c in ranked] == [k for k in old]
    for c in ranked:
        k = c["id" if "id" in c else "code"]
        o = old.get(k)
        if o is None:
            c["move"] = "new"
        elif same:
            c["move"] = o.get("move", 0)
        else:
            c["move"] = o["rank"] - c["rank"]


def ref_of(x):
    """Données pour afficher le logo (club) ou le drapeau (pays) dans le Last Update."""
    return {"id": x["id"], "logo": x.get("logo", "")} if "id" in x else {"code": x["code"]}


def EV(label, kind, p, text, ref):
    """Événement : texte anglais (secours) + type et paramètres pour que le site le traduise."""
    return (label, text, {**ref, "k": kind, "p": p})


def diff_events(old, new, label, baseline, removed=()):
    ev = []
    if not baseline:
        return ev
    for k, n in new.items():
        o = old.get(k)
        last = f"{n['last']['name']} (S{n['last']['season']})"
        if o is None:
            what = f"its first major trophy: {last}" if n["total"] == 1 else f"{n['total']} major trophies, latest: {last}"
            ev.append(EV(label, "enter_first" if n["total"] == 1 else "enter_many",
                         {"n": n["name"], "l": last, "c": n["total"]},
                         f"Congratulations to {n['name']} who enters the ranking with {what}", ref_of(n)))
        elif n["total"] > o["total"]:
            d = n["total"] - o["total"]
            what = last if d == 1 else f"{d} major trophies, latest: {last}"
            ev.append(EV(label, "win1" if d == 1 else "winN", {"n": n["name"], "l": last, "c": d, "t": n["total"]},
                         f"Congratulations to {n['name']} who wins {what}, now {n['total']} major trophies", ref_of(n)))
    for k in removed:
        o = old.get(k)
        if o:
            ev.append(EV(label, "removed", {"n": o["name"], "d": MAX_FAILS},
                         f"{o['name']} is removed from the ranking (page unreadable for {MAX_FAILS} days)", ref_of(o)))
    return ev


def login(pg):
    pg.goto(BASE + "/", wait_until="networkidle")
    pw = pg.locator("input[type=password]").first
    form = pw.locator("xpath=ancestor::form[1]")
    form.locator("input[type=email], input[type=text]").first.fill(os.environ["FMU_EMAIL"])
    pw.fill(os.environ["FMU_PASSWORD"])
    pw.press("Enter")
    pg.wait_for_load_state("networkidle")
    time.sleep(3)
    if pg.locator("input[type=password]").count():
        pg.screenshot(path="login_debug.png")
        sys.exit("Connexion échouée : voir login_debug.png")


def seed_rows():
    with open(SEED, encoding="utf-8") as f:
        return [r for r in csv.reader(f) if len(r) > 5 and "/club/" in r[3]]


def learn_cups(data, cups):
    for r in seed_rows():
        c = data.get(club_id(r[3]))
        if not c or c["country"] in cups:
            continue
        dom = [re.sub(r" \(\d+\)\s*$", "", x).strip() for x in r[5].split(" | ")]
        dom = [x for x in dom if x not in TIERS]
        has_league = any(t["tier"] == 2 for t in c["trophies"])
        if len(dom) == 2:
            cups[c["country"]] = dom[1]
        elif len(dom) == 1 and not has_league:
            cups[c["country"]] = dom[0]


def parse_value(html):
    """Valeur du club, rang mondial (3e rang du bloc : ligue, pays, monde) et statut économique.
    Tout est ancré sur le bloc « Valeur du club » (l'élément icon_cash suivi de la ligne des 3 rangs)."""
    soup = BeautifulSoup(html, "html.parser")
    for mega in soup.select("div.mega"):
        cash = mega.select_one("span.icon_cash")
        ranks = mega.find_next_sibling("div")
        globe = ranks.select_one("span.globe") if ranks else None
        if not cash or not globe:
            continue
        val = mega.select_one(".grey_box ib:last-child span")
        ib = globe.find_parent("ib")
        nxt = ib.find_next_sibling("ib") if ib else None
        r = re.match(r"\s*#\s*(\d[\d,.\s\u00a0\u202f]*)", nxt.find(string=True) or "") if nxt else None
        if not val or not r:
            continue
        eco = ""
        row = ranks.find_next_sibling("h3")
        row = row.find_next_sibling("div") if row else None   # ligne du championnat
        row = row.find_next_sibling("div") if row else None   # ligne des finances
        ibs = row.find_all("ib", recursive=False) if row else []
        if len(ibs) >= 2:
            eco = ibs[1].get_text(strip=True)
        eco = ECONOMY_EN.get(eco.casefold(), eco)
        return {"value": val.get_text(strip=True), "rank": int(re.sub(r"\D", "", r.group(1))), "economy": eco}
    return None


def parse_basic(html):
    soup = BeautifulSoup(html, "html.parser")
    a = soup.select_one("a.mega[club_link]")
    if not a:
        return None
    m = re.search(r"var country = '(\w+)'", html)
    logo = soup.select_one(".big_wings img.club_logo")
    ml = re.search(r"md5=(\w+)", logo["src"]) if logo else None
    return {"id": club_id(a["club_link"]), "name": " ".join(a.get_text().split()),
            "country": m.group(1) if m else "", "logo": ml.group(1) if ml else ""}


def keep_value(html):
    v, b = parse_value(html), parse_basic(html)
    if v and b:
        VALUES[b["id"]] = {**b, **v}
        return True
    return False


def read_club(pg, cid, cups, data):
    """Renvoie True si la page est lisible (trophées). La valeur du club est lue au passage."""
    global SEASON
    try:
        pg.goto(f"{BASE}/club/{cid}/", wait_until="domcontentloaded")
        html = pg.content()
        m = re.search(r"season_max = (\d+)", html)
        if m:
            SEASON = int(m.group(1))
        keep_value(html)
        c = parse(html, cups)
    except Exception as e:
        print(f"[{cid}] erreur : {e}")
        c = None
    time.sleep(PAUSE)
    if c:
        data[cid] = c
    return bool(c)


def read_rich(pg, cid):
    """Club ajouté à la main dans rich.txt : on ne lit que sa valeur."""
    try:
        pg.goto(f"{BASE}/club/{cid}/", wait_until="domcontentloaded")
        ok = keep_value(pg.content())
    except Exception as e:
        print(f"[{cid}] erreur : {e}")
        ok = False
    time.sleep(PAUSE)
    return ok


def value_moves(top, old):
    """Flèches du classement par valeur : le rang est le rang mondial du jeu."""
    if not old:
        for c in top:
            c["move"] = 0
        return
    same = {k: v["rank"] for k, v in old.items()} == {c["id"]: c["rank"] for c in top}
    for c in top:
        o = old.get(c["id"])
        c["move"] = "new" if o is None else (o.get("move", 0) if same else o["rank"] - c["rank"])


def main():
    if not CLUBS.exists() and SEED.exists():
        CLUBS.write_text("\n".join(club_id(r[3]) for r in seed_rows()) + "\n", encoding="utf-8")
    ids = list(dict.fromkeys(club_id(l) for l in CLUBS.read_text(encoding="utf-8").splitlines()
                             if l.strip() and not l.startswith("#")))
    rich_ids = []
    if RICH.exists():
        rich_ids = list(dict.fromkeys(club_id(l) for l in RICH.read_text(encoding="utf-8").splitlines()
                                      if l.strip() and not l.startswith("#")))
        rich_ids = [c for c in rich_ids if c not in set(ids)]
    cups = jload(CUPS, {})
    old = {c["id"]: c for c in jload(OUT, {"clubs": []})["clubs"]}
    old_nt = {n["code"]: n for n in jload(OUT_NT, {"nations": []})["nations"]}
    state = jload(STATE, {"fails": {}})
    fails = state["fails"]
    data, nations, new_clubs, unknown, failed = {}, [], [], set(), []
    known = set(ids)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page()
        login(pg)
        for i, cid in enumerate(ids, 1):
            if not read_club(pg, cid, cups, data):
                failed.append(cid)
            if i % 50 == 0:
                print(f"{i}/{len(ids)} clubs lus", flush=True)
        queue = sorted({c["country"] for c in data.values() if c["country"]})
        seen = set(queue)
        while queue:
            code = queue.pop(0)
            try:
                pg.goto(f"{BASE}/national-teams/{code}/", wait_until="domcontentloaded")
                name, wins, winners, links, unk = parse_nation(pg.content(), code)
            except Exception as e:
                print(f"[{code}] erreur : {e}")
                continue
            unknown |= unk
            try:  # historique complet du pays (une seule page) : matchs et victoires
                pg.goto(f"{BASE}/history/national-teams/{code}/", wait_until="domcontentloaded")
                played, nwins, opp = parse_history(pg.content(), code)
                if played:
                    WINS[code] = {"code": code, "name": COUNTRY_EN.get(code, name), "played": played, "wins": nwins,
                                  "pct": round(100 * nwins / played, 1)}
                for l in opp - seen:
                    seen.add(l)
                    queue.append(l)
            except Exception as e:
                print(f"[{code}] historique illisible : {e}")
            time.sleep(PAUSE)
            for cid in winners:
                if cid not in known:
                    known.add(cid)
                    new_clubs.append(cid)
            for l in links - seen:
                seen.add(l)
                queue.append(l)
            if wins:
                count = Counter((w[0], w[1]) for w in wins)
                last = min(wins, key=lambda w: (-w[2], w[0]))
                nations.append({
                    "code": code, "name": name, "total": len(wins),
                    "trophies": [{"tier": t, "name": n, "count": c} for (t, n), c in sorted(count.items())],
                    "last": {"tier": last[0], "name": last[1], "season": last[2]}})
            time.sleep(PAUSE)
        for cid in new_clubs:
            if read_club(pg, cid, cups, data):
                ids.append(cid)
                print(f"Nouveau club ajouté : {data[cid]['name']} ({cid})")
        for cid in rich_ids:  # clubs riches sans trophée : seule leur valeur est lue
            if cid not in VALUES:
                read_rich(pg, cid)
        browser.close()

    # Échecs de lecture : un club n'est retiré qu'après MAX_FAILS jours d'échec consécutifs
    removed = []
    outage = len(failed) > OUTAGE_RATIO * max(len(ids), 1)
    if outage:
        print(f"{len(failed)} clubs illisibles : panne probable, aucun échec n'est compté.")
    for cid in ids:
        if cid in data:
            fails.pop(cid, None)
        elif not outage:
            fails[cid] = fails.get(cid, 0) + 1
            if fails[cid] >= MAX_FAILS:
                removed.append(cid)
                fails.pop(cid)
        if cid not in data and cid not in removed and cid in old:
            data[cid] = old[cid]  # on garde l'ancienne donnée en attendant
    ids = [c for c in ids if c not in removed]

    # Clubs Value : valeur et rang mondial (clubs avec trophées + rich.txt)
    ov = jload(OUT_VAL, {"clubs": []})
    old_v = {c["id"]: c for c in ov["clubs"]} if ov.get("version") == 2 else {}
    vrank, vfails = state.setdefault("vrank2", {}), state.setdefault("vfails2", {})
    for cid in removed:
        vrank.pop(cid, None)
        vfails.pop(cid, None)
    vals, value_events = {}, []
    for cid in dict.fromkeys(ids + rich_ids):
        if cid in VALUES:
            v = VALUES[cid]
            vals[cid] = v
            vfails.pop(cid, None)
            prev, now = vrank.get(cid), v["rank"]
            ref = {"id": cid, "logo": v["logo"]}
            if now <= TOP_VALUE and (prev is None and old_v and cid not in old_v or prev is not None and prev > TOP_VALUE):
                value_events.append(EV("Clubs Value", "v100in", {"n": v["name"], "r": now, "v": v["value"]},
                                       f"Congratulations to {v['name']} who enters the top {TOP_VALUE} at #{now} (value {v['value']})", ref))
            elif prev is not None and prev <= TOP_VALUE < now:
                value_events.append(EV("Clubs Value", "v100out", {"n": v["name"], "r": now},
                                       f"{v['name']} drops out of the top {TOP_VALUE} (now #{now})", ref))
            elif prev is not None and prev != now and (prev <= TOP_EVENTS or now <= TOP_EVENTS) and now <= TOP_VALUE:
                # tout mouvement touchant le top 10
                if prev > TOP_EVENTS:
                    kind, txt = "v10in", f"Congratulations to {v['name']} who enters the top {TOP_EVENTS} at #{now} (from #{prev})"
                elif now > TOP_EVENTS:
                    kind, txt = "v10out", f"{v['name']} drops out of the top {TOP_EVENTS} (from #{prev} to #{now})"
                elif now < prev:
                    kind, txt = "vup", f"Congratulations to {v['name']} who moves up from #{prev} to #{now}"
                else:
                    kind, txt = "vdown", f"{v['name']} moves down from #{prev} to #{now}"
                value_events.append(EV("Clubs Value", kind, {"n": v["name"], "f": prev, "r": now}, txt, ref))
            vrank[cid] = now
        elif not outage:
            vfails[cid] = vfails.get(cid, 0) + 1
            if vfails[cid] >= MAX_FAILS:
                vfails.pop(cid)
                vrank.pop(cid, None)
                print(f"Valeur illisible depuis {MAX_FAILS} jours, club retiré de Clubs Value : {cid}")
            elif cid in old_v:
                vals[cid] = old_v[cid]
        elif cid in old_v:
            vals[cid] = old_v[cid]
    top = sorted((v for v in vals.values() if v["rank"] <= TOP_VALUE), key=lambda v: (v["rank"], v["name"].casefold()))
    value_moves(top, old_v)
    if len(top) > TOP_VALUE:
        print(f"ATTENTION : {len(top)} clubs avec un rang <= {TOP_VALUE}, la lecture du rang est suspecte.")
    missing_ranks = [r for r in range(1, TOP_VALUE + 1) if r not in {v["rank"] for v in top}]

    CLUBS.write_text("\n".join(ids) + "\n", encoding="utf-8")
    STATE.write_text(json.dumps(state), encoding="utf-8")

    if SEED.exists():
        learn_cups(data, cups)
        CUPS.write_text(json.dumps(cups, ensure_ascii=False, indent=1), encoding="utf-8")
    for c in data.values():
        for t in c["trophies"] + [c["last"]]:
            if t["tier"] == 3:
                t["name"] = cups.get(c["country"], t["name"])
    for cid in removed:
        data.pop(cid, None)

    ranked = sorted(data.values(), key=sort_key)
    rank_and_moves(ranked, old)
    # Countries Wins : un pays dont l'historique est illisible garde sa dernière valeur
    old_w = {n["code"]: n for n in jload(OUT_WINS, {"nations": []})["nations"]}
    for code, o in old_w.items():
        WINS.setdefault(code, {k: o[k] for k in ("code", "name", "played", "wins", "pct")})
    ranked_w = sorted(WINS.values(), key=wins_key)
    rank_and_moves(ranked_w, old_w)
    if not old_w:  # premier calcul : pas de « NEW » pour tout le monde
        for n in ranked_w:
            n["move"] = 0
    ranked_nt = sorted(nations, key=nt_key)
    rank_and_moves(ranked_nt, old_nt)

    # Countries Wins : tout mouvement touchant le top 10 est annoncé
    wins_events = []
    for n in ranked_w:
        prev = old_w.get(n["code"], {}).get("rank") if old_w else None
        now, ref = n["rank"], {"code": n["code"]}
        if old_w and prev is None and now <= TOP_EVENTS:
            prev = TOP_EVENTS + 1  # nouveau venu directement dans le top 10
        if prev is None or prev == now or min(prev, now) > TOP_EVENTS:
            continue
        p = {"n": n["name"], "f": prev, "r": now}
        if prev > TOP_EVENTS:
            kind, txt = "w10in", f"Congratulations to {n['name']} who enters the top {TOP_EVENTS} at #{now} (from #{prev})"
        elif now > TOP_EVENTS:
            kind, txt = "w10out", f"{n['name']} drops out of the top {TOP_EVENTS} (from #{prev} to #{now})"
        elif now < prev:
            kind, txt = "wup", f"Congratulations to {n['name']} who moves up from #{prev} to #{now}"
        else:
            kind, txt = "wdown", f"{n['name']} moves down from #{prev} to #{now}"
        wins_events.append(EV("Countries Wins", kind, p, txt, ref))

    today = datetime.now(timezone.utc).date().isoformat()
    events = (diff_events(old, {c["id"]: c for c in ranked}, "Clubs Trophies", bool(old), removed)
              + diff_events(old_nt, {n["code"]: n for n in ranked_nt}, "Countries Trophies", bool(old_nt))
              + value_events + wins_events)
    hist = jload(OUT_HIST, {"events": []})["events"]
    new_ev = [{"date": today, "season": SEASON, "ranking": r, "text": t, "ref": ref} for r, t, ref in events]
    for e in new_ev:
        print("Last Update :", e["ranking"], "-", e["text"])
    stamp = datetime.now(timezone.utc).isoformat(timespec="minutes")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"updated": stamp, "clubs": ranked}, ensure_ascii=False), encoding="utf-8")
    OUT_NT.write_text(json.dumps({"updated": stamp, "nations": ranked_nt}, ensure_ascii=False), encoding="utf-8")
    OUT_WINS.write_text(json.dumps({"updated": stamp, "nations": ranked_w}, ensure_ascii=False), encoding="utf-8")
    print(f"Countries Wins : {len(ranked_w)} pays classés.")
    OUT_HIST.write_text(json.dumps({"events": (new_ev + hist)[:3000]}, ensure_ascii=False), encoding="utf-8")
    OUT_VAL.write_text(json.dumps({"version": 2, "updated": stamp, "top": TOP_VALUE, "missing": missing_ranks, "clubs": top},
                                  ensure_ascii=False), encoding="utf-8")
    if missing_ranks:
        print(f"Clubs Value : {len(missing_ranks)} places manquantes, à compléter dans rich.txt :",
              ", ".join(f"#{r}" for r in missing_ranks))
    missing = sorted({c["country"] for c in ranked if c["country"] not in cups})
    if missing:
        print("Coupe inconnue pour ces pays (à ajouter dans cups.json) :", ", ".join(missing))
    if unknown:
        print("Codes de trophées de sélections inconnus (à me signaler) :", ", ".join(sorted(unknown)))


if __name__ == "__main__":
    main()
