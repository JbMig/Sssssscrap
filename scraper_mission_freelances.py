"""
Scraper mission-freelances.fr : classe les offres par ville et par type d'emploi.
Prérequis : pip install requests beautifulsoup4

  python scraper_mission_freelances.py --liste paris --jours 0 --max 50
"""
import argparse, csv, json, re, unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import requests
from bs4 import BeautifulSoup

BASE = "https://www.mission-freelances.fr"
session = requests.Session()
session.headers["User-Agent"] = "Mozilla/5.0 (scraper-perso)"
NON_DEFINI = "non défini"
NON_PRECISE = "Non précisé"
DUREE = r"(?:environ\s+|d[’']?environ\s+)?(?:\d+\s*(?:à|-)\s*)?(?:\d+|un|une|deux|trois|six|douze)\s*(?:mois|ans?|semaines?)(?:\s+renouvelables?)?"


def soupe(url):
    r = session.get(url, timeout=30)
    r.raise_for_status()
    return BeautifulSoup(r.text, "html.parser")


def lire_liste(url):
    """La page de liste contient toutes les offres dans un bloc JSON."""
    d = json.loads(soupe(url).find("script", id="mf-missions").string)
    return [{
        "intitule": titre,
        "type": d["c"][c],
        "ville": d["v"][v].split(",")[0].strip(),   # "Paris, Île-de-France" -> "Paris"
        "anciennete": d["d"][a],
        "url": f"{BASE}/missions/{slug}/",
    } for slug, titre, c, v, _, a in d["m"]]


def description(offre):
    """La fiche contient la description dans un bloc JSON-LD JobPosting."""
    try:
        for s in soupe(offre["url"]).find_all("script", type="application/ld+json"):
            d = json.loads(s.string)
            if d.get("@type") == "JobPosting":
                return BeautifulSoup(d["description"], "html.parser").get_text("\n", strip=True)
    except Exception as e:
        print("erreur :", offre["url"], e)
    return ""


MOTS = (r"tjm|taux journalier|daily rate|tarif|budget|r[ée]mun[ée]ration|salaire|honoraires|"
        r"prix d'achat|prix de vente|conditions financi[èe]res|package|r[ée]tribution|gratification|indemnit[ée]")
MONTANT = r"(?<![\d/.,])(\d{1,3}(?:[  .,]\d{3})+|\d+(?:[.,]\d{1,2})?)\s*([kK](?:e\b|(?![a-z])))?"
DEVISE = r"€|euros?\b|eur\b|chf|\$|usd|£|dhs|mad\b"
UNITES = [  # (motif, unité affichée, description)
    (r"/\s*j(?:our)?\b|par jour|par journ[ée]e|/\s*day|per day", "€/jour", "TJM"),
    (r"/\s*h\b|heure|horaire|hourly", "€/heure", "Taux horaire"),
    (r"/\s*mois|par mois|mensuel|monthly", "€/mois", "Salaire mensuel"),
    (r"/\s*an\b|par an|annuel|brut|\bk€|\d\s*k\b|yearly|per year", "€/an", "Salaire annuel"),
]

def _nombre(txt, k):
    n = re.sub(r"[  .,](?=\d{3}\b)", "", txt).replace(",", ".")
    return float(n) * (1000 if k else 1)

def _fmt(x):
    return f"{x:,.0f}".replace(",", " ") if x == int(x) else f"{x:.2f}".replace(".", ",")

def extraire_remuneration(texte):
    """Renvoie le montant (« 550 €/jour », « 45 000 €/an »…) : TJM en priorité, sinon salaire, taux horaire, budget…"""
    autre = None
    for m in re.finditer(MOTS + r"|\d[\d  .,]*\s*(?:k\s*)?(?:" + DEVISE + r")\s*(?:ht\s*|brut\s*)?(?:/\s*(?:j|h|mois|an)|par (?:jour|journ[ée]e|heure|mois|an))", texte, re.I):
        bout = texte[m.start(): m.start() + 90].split("\n")[0]
        bout = re.sub(r"(\d{3,})\s*/\s*(\d{3,})", r"\1 - \2", bout)   # « 550/570 » = fourchette
        bout = re.split(r"frais", bout, flags=re.I)[0]                # « (hors frais de mission…) »
        if re.search(r"retard|p[ée]nalit|date", bout, re.I):
            continue
        trouves = [(a, k) for a, k in re.findall(MONTANT, bout)
                   if not re.match(r"\s*(?:%|ans?\b|mois|jours?\b|h\b|heures|semaines?|\d|m\b|m€|millions?|md|/\s*\d)", bout[bout.find(a) + len(a):], re.I)]
        en_k = any(k for _, k in trouves)          # « 55-65 k€ » : le k vaut pour les deux
        nombres = [_nombre(a, en_k and _nombre(a, "") < 1000) for a, _ in trouves]
        nombres = [n for n in nombres if n >= 4][:2]
        if not nombres:
            continue
        unite, desc = None, None
        positions = [(x.start(), u, d) for motif, u, d in UNITES if (x := re.search(motif, bout, re.I))]
        if positions:                               # l'unité écrite la plus proche du début
            _, unite, desc = min(positions)
        elif re.search(r"tjm|journalier|daily|diari", bout, re.I):
            unite, desc = "€/jour", "TJM"
        # montants incohérents avec l'unité trouvée : on passe au suivant
        if (desc == "Salaire annuel" and min(nombres) < 5000) or (desc == "Salaire mensuel" and min(nombres) < 300) \
                or (desc == "Taux horaire" and max(nombres) > 500):
            continue
        if not desc and not (re.search(DEVISE, bout, re.I) or re.match(r"[^:\n]{0,40}:\s*(?:entre\s*)?\d", bout)):
            continue
        if desc == "TJM" and not all(80 <= n <= 3000 for n in nombres):
            desc = None if all(n >= 10000 for n in nombres) else desc
            if desc is None:
                unite, desc = "€/an", "Salaire annuel"
        devise = re.search(DEVISE, bout, re.I)
        sym = "€" if not devise or devise.group(0).lower().startswith(("€", "eur")) else devise.group(0).upper()
        a, b = min(nombres), max(nombres)
        montant = _fmt(a) if a == b else f"{_fmt(a)} - {_fmt(b)}"
        res = f"{montant} {unite.replace('€', sym)}" if unite else f"{montant} {sym}"
        if desc == "TJM":
            return res
        autre = autre or res
    return autre or NON_DEFINI


def extraire_duree(texte):
    """Durée : « Durée : 6 mois », « durée de 12 mois », « mission de 2 ans »…"""
    m = re.search(r"dur[ée]e(?: (?:de la |du |de )?(?:mission|contrat|prestation|engagement))?"
                  r"(?: (?:estim[ée]e|pr[ée]vue|initiale|indicative))?\s*[:·]\s*([^\n|;]{1,90})", texte, re.I)
    if m:
        d = m.group(1).strip()
        if len(d) > 80:
            d = d[:80].rsplit(" ", 1)[0] + "…"
        return d.strip(" .-–,")
    m = re.search(r"(?:dur[ée]e|mission|contrat|prestation|cdd)[^\n.]{0,40}?\b(" + DUREE + ")", texte, re.I)
    return m.group(1).strip() if m else NON_DEFINI


def anciennete_en_jours(texte):
    """« Aujourd'hui » -> 0, « Hier » -> 1, « Il y a 4 jours » -> 4, « Il y a 2 sem. » -> 14, « Il y a 1 mois » -> 30."""
    t = texte.lower()
    if "aujourd" in t:
        return 0
    if "hier" in t:
        return 1
    m = re.search(r"(\d+)\s*(jour|sem|mois|an)", t)
    if not m:
        return 9999  # format inconnu : l'offre est considérée comme ancienne
    return int(m.group(1)) * {"jour": 1, "sem": 7, "mois": 30, "an": 365}[m.group(2)]


ANS = r"(\d{1,2})\s*(?:\+\s*)?(?:(?:à|-|–|et|ou)\s*(\d{1,2})\s*)?\+?\s*(?:ans|années|an)\b"

def extraire_experience(texte):
    """Années d'expérience demandées : « 5 ans », « 3 à 6 ans », « Débutant accepté »."""
    for ligne in texte.split("\n"):
        if not re.search(r"exp[ée]rience|s[ée]niorit[ée]|experience", ligne, re.I):
            continue
        for m in re.finditer(ANS, ligne, re.I):
            # le mot « expérience » doit être dans la même phrase (« Mission de 3 ans. Expérience en Java… » : non)
            fins = [x.end() for x in re.finditer(r"[.!]\s", ligne)]   # fins de phrase (pas « .NET »)
            debut = max([f for f in fins if f <= m.start()], default=0)
            fin = min([f for f in fins if f > m.end()], default=len(ligne))
            contexte = ligne[debut:fin]
            if not re.search(r"exp[ée]rience|s[ée]niorit[ée]|experience", contexte, re.I):
                continue
            a, b = int(m.group(1)), int(m.group(2) or 0)
            if not 0 <= a <= 40 or (b and not a < b <= 45):
                continue
            return f"{a} à {b} ans" if b else f"{a} an{'s' if a > 1 else ''}"
    if re.search(r"d[ée]butant(?:\(?e\)?)?s?\s*(?:\(?e?s?\)?\s*)?(?:accept|bienvenu)|sans exp[ée]rience (?:requise|exig)|aucune exp[ée]rience",
                 texte, re.I):
        return "Débutant accepté"
    return NON_PRECISE

def extraire_diplome(texte):
    """Diplôme minimum demandé : « Bac +5 », « Bac +3 », « Aucun diplôme »…"""
    m = re.search(r"bac\s*\+\s*(\d)(?:\s*(?:/|à|-|–|ou)\s*(?:bac\s*)?\+?\s*(\d))?", texte, re.I)
    if m:
        return f"Bac +{min(int(m.group(1)), int(m.group(2) or 9))}"
    for motif, niveau, options in [
        (r"\b(?:doctorat|ph\.?d)\b", 8, re.I),
        (r"\b(?:master\s*(?:1|2|\b(?:en|de|d['’]|of))|niveau master|un master|master['’]s|mba|msc|[ée]cole d['’]ing[ée]nieur"
         r"|dipl[ôo]me d['’]ing[ée]nieur|ing[ée]nieur dipl[ôo]m[ée]|grande [ée]cole|[ée]cole de commerce)", 5, re.I),
        (r"\b(?:licence\s*(?:pro|professionnelle|en|de|d['’]|\d)|niveau licence|une licence|bachelor)", 3, re.I),
        (r"\b(?:[Bb][Tt][Ss]|[Dd][Uu][Tt]|[Ii][Uu][Tt]|BUT)\b", 2, 0),   # « BUT » en majuscules seulement (≠ « but »)
    ]:
        if re.search(motif, texte, options):
            return f"Bac +{niveau}"
    if re.search(r"aucun dipl[ôo]me|sans dipl[ôo]me|dipl[ôo]me non requis|pas de dipl[ôo]me", texte, re.I):
        return "Aucun diplôme"
    return NON_PRECISE


LIEUX_VAGUES = {"France", "Télétravail", "Île-de-France"}


def dedoublonner(offres):
    """Garde une seule fois chaque offre. Deux offres sont la même si elles ont le même identifiant
    sur le site (fin d'URL en 8 caractères hexadécimaux, ex. « …-puteaux-a055e80b ») ou le même
    intitulé dans la même ville. Dans chaque groupe on garde la version la plus complète."""
    def titre(o):
        t = unicodedata.normalize("NFKD", o["intitule"]).encode("ascii", "ignore").decode().lower()
        t = re.sub(r"\(?\b[hf]\s*/\s*[hf]\b\)?", " ", t)          # « (H/F) », « F/H »
        return " ".join(re.findall(r"[a-z0-9]+", t))

    def cles(o):
        ident = re.search(r"-([0-9a-f]{8})/?$", o["url"])
        return ([f"id:{ident.group(1)}"] if ident else []) + [f"titre:{titre(o)}|{o['ville']}"]

    def completude(o):
        return (o.get("remuneration", NON_DEFINI) != NON_DEFINI, o.get("duree", NON_DEFINI) != NON_DEFINI,
                (o.get("experience", NON_PRECISE) != NON_PRECISE) + (o.get("diplome", NON_PRECISE) != NON_PRECISE),
                o["ville"] not in LIEUX_VAGUES, len(o.get("description", "")))

    # union-find : regroupe aussi les chaînes (A = B par identifiant, B = C par intitulé)
    parent = list(range(len(offres)))
    def racine(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    premier = {}
    for i, o in enumerate(offres):
        for k in cles(o):
            if k in premier:
                parent[racine(i)] = racine(premier[k])
            else:
                premier[k] = i

    meilleure = {}
    for i, o in enumerate(offres):
        r = racine(i)
        if r not in meilleure or completude(o) > completude(offres[meilleure[r]]):
            meilleure[r] = i
    return [offres[i] for i in sorted(meilleure.values())]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--liste", default="", help="ex. paris, tech-it, teletravail (vide = tout)")
    p.add_argument("--jours", type=int, help="0 = offres du jour, 2 = moins de 2 jours…")
    p.add_argument("--max", type=int, help="nombre maximum d'offres")
    p.add_argument("--sortie", default="offres.json")
    p.add_argument("--csv", help="export CSV en plus du JSON")
    a = p.parse_args()

    url = f"{BASE}/missions/{a.liste + '/' if a.liste else ''}"
    try:
        offres = lire_liste(url)
    except requests.HTTPError as e:
        raise SystemExit(f"Page introuvable ({e.response.status_code}) : {url}\n"
                         "Vérifiez --liste : un nom de ville ou de catégorie du site, ex. paris, lyon, tech-it.")
    if a.jours is not None:
        offres = [o for o in offres if anciennete_en_jours(o["anciennete"]) <= a.jours]
    offres = offres[: a.max]
    print(len(offres), "offres, téléchargement des descriptions…")

    with ThreadPoolExecutor(6) as ex:
        for o, desc in zip(offres, ex.map(description, offres)):
            o["description"] = desc
            texte = o["intitule"] + "\n" + desc
            o["remuneration"] = extraire_remuneration(texte)
            o["duree"] = extraire_duree(texte)
            o["experience"] = extraire_experience(texte)
            o["diplome"] = extraire_diplome(texte)

    avant = len(offres)
    offres = dedoublonner(offres)
    print(avant - len(offres), "doublons retirés")

    par_ville, par_type = defaultdict(list), defaultdict(list)
    for o in offres:
        item = {k: o[k] for k in ("intitule", "description", "remuneration", "duree", "experience", "diplome", "url")}
        par_ville[o["ville"]].append(item)
        par_type[o["type"]].append(item)

    with open(a.sortie, "w", encoding="utf-8") as f:
        json.dump({"par_ville": par_ville, "par_type": par_type}, f, ensure_ascii=False, indent=2)
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=offres[0].keys() if offres else [], delimiter=";")
            w.writeheader(); w.writerows(offres)

    print(f"-> {a.sortie} : {len(par_ville)} villes, {len(par_type)} types")
    for t, l in sorted(par_type.items(), key=lambda kv: -len(kv[1])):
        print(f"   {t:28} {len(l)}")


if __name__ == "__main__":
    main()
