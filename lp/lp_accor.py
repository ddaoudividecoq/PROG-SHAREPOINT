"""Flux « Les prochains shows » de la landing page BtB Accor Arena (Delight).

Lit la programmation publiée sur accorarena.com (API publique du site, sans identifiant),
garde les séances à venir non annulées, range chaque spectacle dans une catégorie
et écrit docs/lp-accor.json, lu par la landing page à chaque affichage.

Catégorie, par ordre de priorité :
  1. identifiant de séance billetterie trouvé dans lp_genres_accor.json ("seances")
  2. nom du spectacle trouvé dans lp_genres_accor.json ("noms")
  3. règle automatique d'après le titre et le sous-genre du site (marqué "auto",
     listé dans "a_classer" pour être ajouté à la main dans lp_genres_accor.json)
"""
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

API = "https://www.accorarena.com/api-cms/custom/items/event"
FIELDS = ("id,uuid,status,status_code,publication_date,display_title,artist_reference,display_url,"
          "room.full_name,list_image.*,presentation_event.*,sessions.*,"
          "translations.language,translations.category,translations.sub_category,translations.url")
PARIS = ZoneInfo("Europe/Paris")
CATS = ["Pop Stars", "Rock/Metal", "Urbain moderne", "Rap/RnB", "Variété FR", "Légendes", "Sport NBA", "MMA"]
ALIAS = {"Sport Evénementiel (NBA)": "Sport NBA"}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).upper()
    s = re.sub(r"[^A-Z0-9]+", " ", s).strip()
    return re.sub(r"^PACKAGE ", "", s)


def parse_dt(x):
    return datetime.fromisoformat(x.replace("Z", "+00:00")).astimezone(PARIS)


def image(ev):
    for k in ("list_image", "presentation_event"):
        for t in ((ev.get(k) or {}).get("thumbnails") or []):
            if t.get("format") == "card_md":
                return "https://www.accorarena.com" + t["url"]
    return ""


def auto_cat(title, sub):
    t, s = norm(title), norm(sub)
    if re.search(r"\bNBA\b", t):
        return "Sport NBA"
    if re.search(r"\b(MMA|UFC|PFL|ARES|HEXAGONE MMA)\b", t):
        return "MMA"
    if re.search(r"RAP|HIP HOP|RNB|R B", s):
        return "Rap/RnB"
    if re.search(r"METAL|ROCK", s):
        return "Rock/Metal"
    if re.search(r"VARIETE.*FRANC|CHANSON FRANC", s):
        return "Variété FR"
    return "Autres"


def main(genres_path, out_path):
    g = json.load(open(genres_path, encoding="utf-8"))
    by_id = {k: ALIAS.get(v, v) for k, v in g.get("seances", {}).items()}
    by_name = {norm(k): ALIAS.get(v, v) for k, v in g.get("noms", {}).items()}
    names_long = sorted(by_name, key=len, reverse=True)

    if os.environ.get("LP_SOURCE"):                                  # test local : fichier déjà téléchargé
        rows = json.load(open(os.environ["LP_SOURCE"], encoding="utf-8"))["data"]
    else:
        for essai in range(3):
            try:
                r = requests.get(API, params={"limit": -1, "frontendClient": 1, "fields": FIELDS},
                                 headers={"User-Agent": "lp-accor/1.0"}, timeout=120)
                r.raise_for_status()
                rows = r.json()["data"]
                break
            except Exception:
                if essai == 2:
                    raise
                time.sleep(20)

    now = datetime.now(PARIS)
    today = now.date().isoformat()
    shows, a_classer = [], []
    for ev in rows:
        if ev.get("status") != "published" or (ev.get("room") or {}).get("full_name") != "Accor Arena":
            continue
        if str(ev.get("status_code") or "").upper() == "H":          # « Show annulé » sur le site
            continue
        if ev.get("publication_date") and parse_dt(ev["publication_date"]) > now:
            continue
        title = (ev.get("display_title") or ev.get("artist_reference") or "").strip()
        if not title or "PARKING" in norm(title):
            continue
        ses = [s for s in (ev.get("sessions") or [])
               if s.get("status") == "published" and s.get("date") and not s.get("cancelled_date_announcement")
               and not (s.get("publication_date") and parse_dt(s["publication_date"]) > now)]
        dates = sorted({parse_dt(s["date"]).date().isoformat() for s in ses})
        dates = [d for d in dates if d >= today]
        if not dates:
            continue
        fr = next((t for t in ev.get("translations") or [] if t.get("language") == "fr"), {})
        url = fr.get("url") or ""
        link = "https://www.accorarena.com/fr/" + url if url else "https://www.accorarena.com/fr/programmation"

        cat, how = None, ""
        ids = {str(s.get("session")) for s in ses if s.get("session")}
        found = [by_id[i] for i in ids if i in by_id]
        if found:
            cat, how = max(set(found), key=found.count), "seance"
        else:
            n = norm(title)
            hit = by_name.get(n) and n
            if not hit:
                hit = next((k for k in names_long if len(k) >= 4 and (n.startswith(k + " ") or k.startswith(n + " "))), None)
            if hit:
                cat, how = by_name[hit], "nom"
        if not cat:
            cat, how = auto_cat(title, fr.get("sub_category")), "auto"
            a_classer.append(f"{title} ({dates[0]}) -> {cat} [sous-genre du site : {fr.get('sub_category') or '-'}]")
        shows.append({"t": title, "c": cat, "s": dates, "l": link, "i": image(ev), "auto": how == "auto"})

    shows.sort(key=lambda x: (x["s"][0], x["t"]))
    if len(shows) < 10:
        sys.exit(f"Seulement {len(shows)} spectacles : flux non remplacé (API du site incomplète ?)")
    out = {"maj": now.isoformat(timespec="minutes"), "categories": CATS, "shows": shows, "a_classer": a_classer}
    json.dump(out, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(shows)} spectacles à venir, {len(a_classer)} classés automatiquement")
    for x in a_classer:
        print("  à vérifier :", x)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "lp_genres_accor.json",
         sys.argv[2] if len(sys.argv) > 2 else "docs/lp-accor.json")
