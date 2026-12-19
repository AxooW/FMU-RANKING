"""Met à jour docs/clubs.json : classement des trophées majeurs des clubs FMU.

Entrées : clubs.txt (un identifiant ou lien de club par ligne), cups.json (pays -> nom de la coupe),
seed.csv (facultatif : ton export CSV actuel, sert à créer clubs.txt et cups.json au premier lancement).
Variables d'environnement : FMU_EMAIL, FMU_PASSWORD.
"""
import csv, json, os, re, sys, time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

BASE = "https://footballmanagementultra.com"
ROOT = Path(__file__).parent
CLUBS, CUPS, SEED, OUT = ROOT / "clubs.txt", ROOT / "cups.json", ROOT / "seed.csv", ROOT / "docs" / "clubs.json"

# Palier : 0 rouge, 1 bleu (intercontinental), 2 jaune (championnat), 3 vert (coupe)
TIERS = {"UETA Champions Cup": 0, "FATA Liberty League": 0, "FITA RoW League": 0,
         "UETA Cup": 1, "FATA Copa Americana": 1, "FITA RoW Cup": 1}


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
        m = re.search(r"/(\d+)\.png", im.get("src", ""))
        if not m:
            continue  # médailles : ignorées
        img = int(m.group(1))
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
            tier, name = 3, cups.get(country, "Coupe nationale")
        elif img in (1, 4):
            tier = 0 if img == 1 else 1
        else:
            continue  # 3.png = divisions inférieures : ignorées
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


def sort_key(c):
    by_tier = [sum(t["count"] for t in c["trophies"] if t["tier"] == i) for i in range(4)]
    return (-c["total"], -c["last"]["season"], c["last"]["tier"], *[-n for n in by_tier], c["name"].casefold())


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
    """Déduit le nom de la coupe de chaque pays à partir de ton CSV actuel."""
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


def main():
    if not CLUBS.exists() and SEED.exists():
        CLUBS.write_text("\n".join(club_id(r[3]) for r in seed_rows()) + "\n", encoding="utf-8")
    ids = [club_id(l) for l in CLUBS.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    cups = json.loads(CUPS.read_text("utf-8")) if CUPS.exists() else {}
    old = {c["id"]: c for c in json.loads(OUT.read_text("utf-8"))["clubs"]} if OUT.exists() else {}
    data = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page()
        login(pg)
        for i, cid in enumerate(dict.fromkeys(ids), 1):
            try:
                pg.goto(f"{BASE}/club/{cid}/", wait_until="domcontentloaded")
                c = parse(pg.content(), cups)
            except Exception as e:
                print(f"[{cid}] erreur : {e}")
                c = None
            if c:
                data[cid] = c
            elif cid in old:
                data[cid] = old[cid]  # garde l'ancienne donnée en cas d'échec
                print(f"[{cid}] page illisible, ancienne donnée conservée")
            time.sleep(1.5)
            if i % 50 == 0:
                print(f"{i}/{len(ids)} clubs lus")
        browser.close()
    if SEED.exists():
        learn_cups(data, cups)
        CUPS.write_text(json.dumps(cups, ensure_ascii=False, indent=1), encoding="utf-8")
    for c in data.values():  # applique les noms de coupe appris
        for t in c["trophies"] + [c["last"]]:
            if t["tier"] == 3:
                t["name"] = cups.get(c["country"], t["name"])
    ranked = sorted(data.values(), key=sort_key)
    for n, c in enumerate(ranked, 1):
        c["rank"] = n
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
                               "clubs": ranked}, ensure_ascii=False), encoding="utf-8")
    missing = sorted({c["country"] for c in ranked if c["country"] not in cups})
    if missing:
        print("Coupe inconnue pour ces pays (à ajouter dans cups.json) :", ", ".join(missing))


if __name__ == "__main__":
    main()
