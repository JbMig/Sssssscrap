"""
Site des missions freelance : affiche offres.json et le rafraîchit avec le scraper.

  pip install -r requirements.txt
  python app.py                       # http://localhost:5000
  gunicorn -w 1 --threads 8 app:app   # en ligne (un seul worker : le verrou de recherche est en mémoire)
"""
import json, os, subprocess, sys, threading, time
from collections import Counter
from pathlib import Path

from flask import Flask, Response, abort, jsonify, redirect, render_template, request, url_for
from werkzeug.utils import secure_filename

from scraper_mission_freelances import NON_DEFINI, dedoublonner, extraire_duree, extraire_remuneration

ICI = Path(__file__).parent
DONNEES = ICI / "offres.json"
PAR_PAGE = 30

app = Flask(__name__)
_cache = {"mtime": None, "offres": [], "villes": [], "types": []}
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
                liste.append(o)
        liste = dedoublonner(liste)  # aussi pour les fichiers produits avant le dédoublonnage
        compte = lambda cle: sorted(Counter(o[cle] for o in liste).items(), key=lambda c: c[0].lower())
        _cache.update(mtime=mtime, offres=liste, villes=compte("ville"), types=compte("type"),
                      par_id={o["id"]: o for o in liste})
    return _cache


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


def filtrer(ville, type_):
    return [o for o in offres()["offres"] if (not ville or o["ville"] == ville) and (not type_ or o["type"] == type_)]


@app.get("/telecharger")
def telecharger():
    """Les offres affichées (filtres compris), au même format que la sortie du scraper."""
    ville, type_ = request.args.get("ville", ""), request.args.get("type", "")
    par_ville, par_type = {}, {}
    for o in filtrer(ville, type_):
        item = {k: o[k] for k in ("intitule", "description", "remuneration", "duree", "url")}
        par_ville.setdefault(o["ville"], []).append(item)
        par_type.setdefault(o["type"], []).append(item)
    nom = "-".join(filter(None, ["offres", secure_filename(ville), secure_filename(type_)])) + ".json"
    return Response(json.dumps({"par_ville": par_ville, "par_type": par_type}, ensure_ascii=False, indent=2),
                    mimetype="application/json", headers={"Content-Disposition": f'attachment; filename="{nom}"'})


@app.get("/")
def liste():
    c = offres()
    ville, type_ = request.args.get("ville", ""), request.args.get("type", "")
    # chaque menu compte les offres en tenant compte de l'autre filtre
    villes = Counter(o["ville"] for o in c["offres"] if not type_ or o["type"] == type_)
    types = Counter(o["type"] for o in c["offres"] if not ville or o["ville"] == ville)
    c = {**c, "villes": [(v, villes[v]) for v, _ in c["villes"] if villes[v] or v == ville],
         "types": [(t, types[t]) for t, _ in c["types"] if types[t] or t == type_]}
    resultats = filtrer(ville, type_)
    pages = max(1, -(-len(resultats) // PAR_PAGE))
    page = min(max(request.args.get("page", 1, type=int), 1), pages)
    return render_template("index.html", c=c, ville=ville, type_=type_, total=len(resultats), page=page,
                           pages=pages, offres=resultats[(page - 1) * PAR_PAGE: page * PAR_PAGE],
                           recherche=recherche, NON_DEFINI=NON_DEFINI)


@app.get("/offre/<id>")
def offre(id):
    o = offres().get("par_id", {}).get(id) or abort(404)
    retour = url_for("liste", **{k: v for k, v in request.args.items() if k in ("ville", "type", "page") and v})
    return render_template("offre.html", o=o, retour=retour, NON_DEFINI=NON_DEFINI, recherche=recherche)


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
