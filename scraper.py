"""Met à jour docs/clubs.json (clubs) et docs/nations.json (pays).

Entrées : clubs.txt (un identifiant de club par ligne), cups.json (pays -> nom de la coupe),
seed.csv (facultatif : sert à apprendre le nom des coupes). FMU_EMAIL et FMU_PASSWORD en variables.
"""
import csv, json, os, re, sys, time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

BASE = "https://footballmanagementultra.com"
ROOT = Path(__file__).parent
CLUBS, CUPS, SEED = ROOT / "clubs.txt", ROOT / "cups.json", ROOT / "seed.csv"
OUT, OUT_NT = ROOT / "docs" / "clubs.json", ROOT / "docs" / "nations.json"
MIN_SEASON_NT = 82  # les compétitions de sélections ont commencé à la saison 82
PAUSE = 1.5

# Palier : 0 rouge, 1 bleu (intercontinental), 2 jaune (championnat), 3 vert (coupe)
TIERS = {"UETA Champions Cup": 0, "FATA Liberty League": 0, "FITA RoW League": 0,
         "UETA Cup": 1, "FATA Copa Americana": 1, "FITA RoW Cup": 1}
NT_NAMES = {"wc": "World Cup", "eu": "EURO Championships", "am": "Cup of America", "af": "African Nations Cup", "asia": "Asian Cup"}


def club_id(s):
    m = re.search(r"/club/(\d+)", s)
    return m.group(1) if m else s.strip()


def parse(html, cups):
    soup = BeautifulSoup(html, "html.parser")
    a = soup.select_one("a.mega[club_link]")
    if not a:
        return None
    m = re.search(r"var country = '(\w+)'", html)
    country = m.group(1) if m else ""
    logo = soup.select_one(".big_wings img.club_logo")
    m = re.search(r"md5=(\w+)", logo["src"]) if logo else None
    wins = []  # (palier, nom, saison, image)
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


def parse_nation(html, code):
    soup = BeautifulSoup(html, "html.parser")
    h = soup.select_one(".box_sub_header span.large")
    name = " ".join(h.get_text().split()) if h else code.upper()
    wins, unknown = [], set()
    for d in soup.select("div.clearfix"):
        m = re.search(r"/pics/trophies/(\w+?)_75pct\.png", str(d))
        s = d.select_one("span.subtle")
        if not m or not s or m.group(1).startswith("medal"):
            continue  # médailles : ignorées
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
    """Déduit le nom de la coupe de chaque pays à partir de ton CSV."""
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


def read_club(pg, cid, cups, old, data):
    try:
        pg.goto(f"{BASE}/club/{cid}/", wait_until="domcontentloaded")
        c = parse(pg.content(), cups)
    except Exception as e:
        print(f"[{cid}] erreur : {e}")
        c = None
    if c:
        data[cid] = c
    elif cid in old:
        data[cid] = old[cid]
        print(f"[{cid}] page illisible, ancienne donnée conservée")
    time.sleep(PAUSE)


def main():
    if not CLUBS.exists() and SEED.exists():
        CLUBS.write_text("\n".join(club_id(r[3]) for r in seed_rows()) + "\n", encoding="utf-8")
    ids = [club_id(l) for l in CLUBS.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    ids = list(dict.fromkeys(ids))
    cups = json.loads(CUPS.read_text("utf-8")) if CUPS.exists() else {}
    old = {c["id"]: c for c in json.loads(OUT.read_text("utf-8"))["clubs"]} if OUT.exists() else {}
    data, nations, new_clubs, unknown = {}, [], [], set()
    known = set(ids)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page()
        login(pg)
        for i, cid in enumerate(ids, 1):
            read_club(pg, cid, cups, old, data)
            if i % 50 == 0:
                print(f"{i}/{len(ids)} clubs lus", flush=True)
        # Équipes nationales : tous les pays vus sur les clubs, puis les pays liés entre eux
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
        # Nouveaux clubs repérés comme champions ou vainqueurs de coupe
        for cid in new_clubs:
            before = len(data)
            read_club(pg, cid, cups, old, data)
            if len(data) > before:
                with CLUBS.open("a", encoding="utf-8") as f:
                    f.write(cid + "\n")
                print(f"Nouveau club ajouté : {data[cid]['name']} ({cid})")
        browser.close()
    if SEED.exists():
        learn_cups(data, cups)
        CUPS.write_text(json.dumps(cups, ensure_ascii=False, indent=1), encoding="utf-8")
    for c in data.values():
        for t in c["trophies"] + [c["last"]]:
            if t["tier"] == 3:
                t["name"] = cups.get(c["country"], t["name"])
    ranked = sorted(data.values(), key=sort_key)
    for n, c in enumerate(ranked, 1):
        c["rank"] = n
    ranked_nt = sorted(nations, key=nt_key)
    for n, c in enumerate(ranked_nt, 1):
        c["rank"] = n
    stamp = datetime.now(timezone.utc).isoformat(timespec="minutes")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"updated": stamp, "clubs": ranked}, ensure_ascii=False), encoding="utf-8")
    OUT_NT.write_text(json.dumps({"updated": stamp, "nations": ranked_nt}, ensure_ascii=False), encoding="utf-8")
    missing = sorted({c["country"] for c in ranked if c["country"] not in cups})
    if missing:
        print("Coupe inconnue pour ces pays (à ajouter dans cups.json) :", ", ".join(missing))
    if unknown:
        print("Codes de trophées de sélections inconnus (à me signaler) :", ", ".join(sorted(unknown)))


if __name__ == "__main__":
    main()
