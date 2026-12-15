"""
Site des missions freelance : affiche offres.json et le rafraîchit avec le scraper.

  pip install -r requirements.txt
  python app.py                       # http://localhost:5000
  gunicorn -w 1 --threads 8 app:app   # en ligne (un seul worker : le verrou de recherche est en mémoire)
"""
import json, os, re, subprocess, sys, threading, time
from collections import Counter
from pathlib import Path

from flask import Flask, Response, abort, jsonify, redirect, render_template, request, url_for
from werkzeug.utils import secure_filename

from scraper_mission_freelances import (NON_DEFINI, NON_PRECISE, dedoublonner, extraire_diplome, extraire_duree,
                                        extraire_experience, extraire_remuneration)

ICI = Path(__file__).parent
DONNEES = ICI / "offres.json"
PAR_PAGE = 30
CHAMPS = ("intitule", "description", "remuneration", "duree", "experience", "diplome", "url")
# filtre de l'URL -> champ de l'offre comparé ; les niveaux ont des valeurs fixes, dans cet ordre
FILTRES = {"ville": "ville", "type": "type", "experience": "niveau_experience", "diplome": "niveau_diplome"}
NIVEAUX = {"experience": ["< 1 an", "1-3 ans", "3 ans+"], "diplome": ["Bac +3-4", "Bac +5", "Aucun diplôme"]}

app = Flask(__name__)
_cache = {"mtime": None, "offres": [], "valeurs": {"ville": [], "type": [], **NIVEAUX}}
recherche = {"en_cours": False, "debut": None, "fin": None, "erreur": None}
_verrou = threading.Lock()


def offres():
    """Charge offres.json (recharge seulement si le fichier a changé)."""
    if not DONNEES.exists():
        return _cache
    mtime = DONNEES.stat().st_mtime
    if mtime != _cache["mtime"]:
        d = json.loads(DONNEES.read_text(encoding="utf-8"))
        type_par_url = {o["url"]: t for t, l in d["par_type"].items() for o in l}
        liste = []
        for ville, l in d["par_ville"].items():
            for o in l:
                texte = o["intitule"] + "\n" + o["description"]
                o = {**o, "ville": ville, "type": type_par_url.get(o["url"], ""),
                     "id": o["url"].rstrip("/").rsplit("/", 1)[-1]}
                # fichiers produits avant l'ajout de ces champs
                o.setdefault("remuneration", extraire_remuneration(texte))
                o.setdefault("duree", extraire_duree(texte))
                o.setdefault("experience", extraire_experience(texte))
                o.setdefault("diplome", extraire_diplome(texte))
                for k in ("experience", "diplome"):  # fichiers écrits avec l'ancien libellé « non précisé »
                    if o[k].lower() == NON_PRECISE.lower():
                        o[k] = NON_PRECISE
                o["niveau_experience"], o["niveau_diplome"] = niveau_experience(o["experience"]), niveau_diplome(o["diplome"])
                liste.append(o)
        liste = dedoublonner(liste)  # aussi pour les fichiers produits avant le dédoublonnage
        valeurs = lambda cle: sorted({o[cle] for o in liste}, key=str.lower)
        _cache.update(mtime=mtime, offres=liste, valeurs={"ville": valeurs("ville"), "type": valeurs("type"), **NIVEAUX},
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


def lancer_scraper():
    """Exécute le scraper dans un fichier temporaire, puis remplace offres.json d'un coup."""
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
                           recherche=recherche, NON_DEFINI=NON_DEFINI, NON_PRECISE=NON_PRECISE)


@app.get("/offre/<id>")
def offre(id):
    o = offres().get("par_id", {}).get(id) or abort(404)
    retour = url_for("liste", **{k: v for k, v in request.args.items() if (k in FILTRES or k == "page") and v})
    return render_template("offre.html", o=o, retour=retour, NON_DEFINI=NON_DEFINI, NON_PRECISE=NON_PRECISE,
                           recherche=recherche)


@app.post("/rechercher")
def rechercher():
    with _verrou:  # une seule recherche à la fois, même si plusieurs visiteurs cliquent
        if not recherche["en_cours"]:
            recherche.update(en_cours=True, debut=time.time(), erreur=None)
            threading.Thread(target=lancer_scraper, daemon=True).start()
    return redirect(request.referrer or url_for("liste"))


@app.get("/statut")
def statut():
    return jsonify(recherche)


@app.errorhandler(404)
def introuvable(_):
    return render_template("404.html", recherche=recherche), 404


if __name__ == "__main__":
    app.run(debug=False, port=int(os.environ.get("PORT", 5000)))
