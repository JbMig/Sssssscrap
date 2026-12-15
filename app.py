"""
Site des missions freelance : affiche les offres et les rafraîchit avec le scraper.

Deux modes, choisis automatiquement :
- en ligne (Vercel) : avec les variables GH_TOKEN et GH_REPO, le bouton lance le workflow GitHub Actions
  et les offres sont lues sur la branche « donnees » du dépôt ;
- en local : sans ces variables, le scraper tourne sur la machine et écrit offres.json.

  pip install -r requirements.txt
  python app.py                       # http://localhost:5000
"""
import gzip, json, os, re, subprocess, sys, threading, time
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import requests

from flask import Flask, Response, abort, jsonify, redirect, render_template, request, url_for
from werkzeug.utils import secure_filename

from scraper_mission_freelances import (NON_DEFINI, NON_PRECISE, dedoublonner, extraire_diplome, extraire_duree,
                                        extraire_experience, extraire_remuneration)

ICI = Path(__file__).parent
DONNEES = ICI / "offres.json"            # écrit par une recherche en local
BASE = ICI / "offres.json.gz"            # offres de départ livrées avec le site
PAR_PAGE = 30
CHAMPS = ("intitule", "description", "remuneration", "duree", "experience", "diplome", "url")
# filtre de l'URL -> champ de l'offre comparé ; les niveaux ont des valeurs fixes, dans cet ordre
FILTRES = {"ville": "ville", "type": "type", "experience": "niveau_experience", "diplome": "niveau_diplome"}
NIVEAUX = {"experience": ["< 1 an", "1-3 ans", "3 ans+"], "diplome": ["Bac +3-4", "Bac +5", "Aucun diplôme"]}

GH_TOKEN, GH_REPO = os.environ.get("GH_TOKEN"), os.environ.get("GH_REPO")
GITHUB = bool(GH_TOKEN and GH_REPO)
WORKFLOW, BRANCHE, FICHIER = "scraper.yml", "donnees", "offres.json.gz"
VERIF_DONNEES, VERIF_STATUT = 30, 10  # secondes entre deux questions à GitHub, par instance

app = Flask(__name__)
_cache = {"version": None, "verifie": 0, "offres": [], "valeurs": {"ville": [], "type": [], **NIVEAUX}}
recherche = {"en_cours": False, "debut": None, "fin": None, "erreur": None}  # mode local
_gh = {"etat": None, "lu": 0, "lance": 0, "erreur_lancement": None}         # mode GitHub
_verrou = threading.Lock()


def gh(methode, chemin, **options):
    """Appel à l'API GitHub du dépôt GH_REPO."""
    entetes = {"Authorization": f"Bearer {GH_TOKEN}", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28", **options.pop("headers", {})}
    r = requests.request(methode, f"https://api.github.com/repos/{GH_REPO}{chemin}", headers=entetes,
                         timeout=30, **options)
    r.raise_for_status()
    return r


def source():
    """(version, fonction qui lit les données) : la dernière recherche publiée si elle existe, sinon les
    offres de départ livrées avec le site. Le site n'est donc jamais vide."""
    if GITHUB:
        if time.time() - _cache["verifie"] < VERIF_DONNEES:
            return _cache["version"], None
        _cache["verifie"] = time.time()
        try:
            sha = gh("GET", f"/commits/{BRANCHE}").json()["sha"]
            brut = lambda: gh("GET", f"/contents/{FICHIER}", params={"ref": sha},
                              headers={"Accept": "application/vnd.github.raw"}).content
            return sha, lambda: json.loads(gzip.decompress(brut()))
        except requests.RequestException as e:
            # branche absente (aucune recherche publiée) ou GitHub injoignable : on garde ce qu'on a, sinon la base
            app.logger.warning("Offres publiées illisibles : %s", e)
            if _cache["version"]:
                return _cache["version"], None
    elif DONNEES.exists():
        return DONNEES.stat().st_mtime, lambda: json.loads(DONNEES.read_text(encoding="utf-8"))
    return lire_base()


def lire_base():
    if not BASE.exists():
        return None, None
    return "base", lambda: json.loads(gzip.decompress(BASE.read_bytes()))


def offres():
    """Les offres, rechargées seulement quand une nouvelle version est publiée."""
    try:
        version, lire = source()
        d = lire() if version and version != _cache["version"] and lire else None
    except requests.RequestException as e:  # fichier publié illisible : on garde ce qu'on a, sinon la base
        app.logger.warning("Lecture des offres impossible : %s", e)
        version, lire = (None, None) if _cache["version"] else lire_base()
        d = lire() if lire else None
    if d:
        type_par_url = {o["url"]: t for t, l in d["par_type"].items() for o in l}
        liste = []
        for ville, l in d["par_ville"].items():
            for o in l:
                texte = o["intitule"] + "\n" + o["description"]
                o = {**o, "ville": ville, "type": type_par_url.get(o["url"], ""),
                     "id": o["url"].rstrip("/").rsplit("/", 1)[-1]}
                # fichiers produits avant l'ajout de ces champs
                for champ, extraire in (("remuneration", extraire_remuneration), ("duree", extraire_duree),
                                        ("experience", extraire_experience), ("diplome", extraire_diplome)):
                    if champ not in o:  # pas setdefault : l'extraction est lente, on ne la fait que si besoin
                        o[champ] = extraire(texte)
                for k in ("experience", "diplome"):  # fichiers écrits avec l'ancien libellé « non précisé »
                    if o[k].lower() == NON_PRECISE.lower():
                        o[k] = NON_PRECISE
                o["niveau_experience"], o["niveau_diplome"] = niveau_experience(o["experience"]), niveau_diplome(o["diplome"])
                liste.append(o)
        liste = dedoublonner(liste)  # aussi pour les fichiers produits avant le dédoublonnage
        valeurs = lambda cle: sorted({o[cle] for o in liste}, key=str.lower)
        _cache.update(version=version, offres=liste, valeurs={"ville": valeurs("ville"), "type": valeurs("type"), **NIVEAUX},
                      par_id={o["id"]: o for o in liste})
    return _cache


def niveau_experience(experience):
    """« 5 ans » -> « 3 ans+ », « 1 an » -> « 1-3 ans » ; classé selon le minimum demandé."""
    if experience == "Débutant accepté":
        return "< 1 an"
    m = re.match(r"\d+", experience)
    if not m:
        return ""
    ans = int(m.group())
    return "< 1 an" if ans < 1 else "1-3 ans" if ans < 3 else "3 ans+"


def niveau_diplome(diplome):
    """« Bac +4 » -> « Bac +3-4 », « Bac +8 » -> « Bac +5 » ; Bac et Bac +2 n'entrent dans aucun filtre."""
    if diplome == "Aucun diplôme":
        return diplome
    m = re.match(r"Bac \+(\d)", diplome)
    n = int(m.group(1)) if m else 0
    return "Bac +5" if n >= 5 else "Bac +3-4" if n >= 3 else ""


def etat_recherche():
    """{"en_cours", "debut" (timestamp), "erreur"} : lu sur GitHub en ligne, en mémoire en local."""
    if not GITHUB:
        return recherche
    if _gh["etat"] and time.time() - _gh["lu"] < VERIF_STATUT:
        return _gh["etat"]
    try:
        runs = gh("GET", f"/actions/workflows/{WORKFLOW}/runs", params={"per_page": 1}).json()["workflow_runs"]
    except requests.RequestException as e:
        return {"en_cours": False, "debut": None, "erreur": f"GitHub injoignable ({e.__class__.__name__})"}
    dernier = runs[0] if runs else None
    debut = datetime.fromisoformat(dernier["created_at"].replace("Z", "+00:00")).timestamp() if dernier else 0
    etat = {"en_cours": bool(dernier) and dernier["status"] != "completed", "debut": debut, "erreur": None}
    if not etat["en_cours"] and time.time() - _gh["lance"] < 60 and debut < _gh["lance"]:
        etat.update(en_cours=True, debut=_gh["lance"])  # lancée à l'instant, GitHub ne la liste pas encore
    elif dernier and not etat["en_cours"] and dernier["conclusion"] not in ("success", "cancelled"):
        etat["erreur"] = f"le workflow GitHub s'est terminé avec le statut « {dernier['conclusion']} »"
    if _gh["erreur_lancement"]:
        etat["erreur"] = _gh["erreur_lancement"]
    if _gh["etat"] and _gh["etat"]["en_cours"] and not etat["en_cours"]:
        _cache["verifie"] = 0  # la recherche vient de finir : relire les données tout de suite
    _gh.update(etat=etat, lu=time.time())
    return etat


@app.context_processor
def contexte():
    return {"recherche": etat_recherche()}


def lancer_scraper():
    """Mode local : exécute le scraper dans un fichier temporaire, puis remplace offres.json d'un coup."""
    tmp = DONNEES.with_suffix(".tmp.json")
    try:
        r = subprocess.run([sys.executable, str(ICI / "scraper_mission_freelances.py"), "--sortie", str(tmp)],
                           cwd=ICI, capture_output=True, text=True, timeout=3 * 3600)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout).strip().splitlines()[-1])
        os.replace(tmp, DONNEES)  # le site ne voit jamais un fichier à moitié écrit
        recherche["erreur"] = None
    except Exception as e:
        recherche["erreur"] = str(e) or e.__class__.__name__
    finally:
        recherche.update(en_cours=False, fin=time.time())


@app.template_filter("blocs")
def blocs(texte):
    """Découpe la description en titres, paragraphes et listes à puces pour la page d'une offre."""
    sortie = []
    for ligne in filter(None, (l.strip() for l in texte.splitlines())):
        if not re.search(r"\w", ligne):  # ligne faite seulement de tirets ou de puces
            continue
        if ligne[0] in "•-–*·▪✔✅➤>" and len(ligne) > 1:
            item = ligne.lstrip("•-–*·▪✔✅➤> ").strip()
            if sortie and sortie[-1][0] == "ul":
                sortie[-1][1].append(item)
            else:
                sortie.append(("ul", [item]))
        elif len(ligne) <= 60 and not ligne.endswith((".", ";", ",")) and (":" not in ligne or ligne.endswith(":")):
            sortie.append(("h", ligne.rstrip(" :")))
        else:
            sortie.append(("p", ligne))
    return sortie


def choix():
    """Filtres demandés dans l'URL, ex. {"ville": "Lyon", "type": "", "experience": "3 ans+", "diplome": ""}."""
    return {k: request.args.get(k, "") for k in FILTRES}


def filtrer(choisis, sauf=None):
    return [o for o in offres()["offres"]
            if all(not v or o[FILTRES[k]] == v for k, v in choisis.items() if k != sauf)]


@app.get("/telecharger")
def telecharger():
    """Les offres affichées (filtres compris), au même format que la sortie du scraper."""
    choisis = choix()
    par_ville, par_type = {}, {}
    for o in filtrer(choisis):
        item = {k: o[k] for k in CHAMPS}
        par_ville.setdefault(o["ville"], []).append(item)
        par_type.setdefault(o["type"], []).append(item)
    nom = "-".join(filter(None, ["offres", *(secure_filename(v) for v in choisis.values())])) + ".json"
    return Response(json.dumps({"par_ville": par_ville, "par_type": par_type}, ensure_ascii=False, indent=2),
                    mimetype="application/json", headers={"Content-Disposition": f'attachment; filename="{nom}"'})


@app.get("/")
def liste():
    c, choisis = offres(), choix()
    # chaque menu compte les offres en tenant compte des autres filtres
    menus = {}
    for k in FILTRES:
        n = Counter(o[FILTRES[k]] for o in filtrer(choisis, sauf=k))
        menus[k] = [(v, n[v]) for v in c["valeurs"][k] if n[v] or v == choisis[k] or k in NIVEAUX]
    resultats = filtrer(choisis)
    pages = max(1, -(-len(resultats) // PAR_PAGE))
    page = min(max(request.args.get("page", 1, type=int), 1), pages)
    return render_template("index.html", vide=not c["offres"], menus=menus, choisis=choisis,
                           actifs={k: v for k, v in choisis.items() if v}, total=len(resultats), page=page,
                           pages=pages, offres=resultats[(page - 1) * PAR_PAGE: page * PAR_PAGE],
                           NON_DEFINI=NON_DEFINI, NON_PRECISE=NON_PRECISE)


@app.get("/offre/<id>")
def offre(id):
    o = offres().get("par_id", {}).get(id) or abort(404)
    retour = url_for("liste", **{k: v for k, v in request.args.items() if (k in FILTRES or k == "page") and v})
    return render_template("offre.html", o=o, retour=retour, NON_DEFINI=NON_DEFINI, NON_PRECISE=NON_PRECISE)


@app.post("/rechercher")
def rechercher():
    with _verrou:  # une seule recherche à la fois, même si plusieurs visiteurs cliquent
        if GITHUB:
            _gh["lu"] = 0
            if not etat_recherche()["en_cours"]:
                try:
                    gh("POST", f"/actions/workflows/{WORKFLOW}/dispatches", json={"ref": "main"})
                    _gh.update(lance=time.time(), erreur_lancement=None, lu=0)
                except requests.RequestException as e:
                    code = getattr(e.response, "status_code", "")
                    _gh.update(erreur_lancement=f"impossible de lancer le workflow GitHub ({code or e.__class__.__name__}) ; "
                                                "vérifiez GH_TOKEN et GH_REPO", lu=0)
        elif not recherche["en_cours"]:
            recherche.update(en_cours=True, debut=time.time(), erreur=None)
            threading.Thread(target=lancer_scraper, daemon=True).start()
    # on revient sur la page d'où vient le clic, seulement si elle est sur ce site
    precedente = urlsplit(request.referrer or "")
    if precedente.netloc == request.host and precedente.path.startswith("/"):
        return redirect(precedente.path + (f"?{precedente.query}" if precedente.query else ""))
    return redirect(url_for("liste"))


@app.get("/statut")
def statut():
    return jsonify(etat_recherche())


@app.errorhandler(404)
def introuvable(_):
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(debug=False, port=int(os.environ.get("PORT", 5000)))
