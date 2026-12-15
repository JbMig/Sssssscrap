"""Vérifications rapides du site, sans réseau : python test_app.py"""
import json, subprocess, tempfile, time, types
from pathlib import Path

import app

o1 = {"intitule": "Data Engineer", "description": "Contexte\n• Python\n• SQL\nTJM : 550 €/jour. Durée : 6 mois",
      "remuneration": "550 €/jour", "duree": "6 mois", "experience": "5 ans", "diplome": "Bac +5",
      "url": "https://x/missions/data-engineer-lyon-1/"}
o2 = {"intitule": "Monteur vidéo", "description": "Montage.", "url": "https://x/missions/monteur-paris-2/"}  # ancien format
tmp = Path(tempfile.mkdtemp()) / "offres.json"
tmp.write_text(json.dumps({"par_ville": {"Lyon": [o1], "Paris": [o2]},
                           "par_type": {"Tech & IT": [o1], "Photo, Vidéo & Son": [o2]}}), encoding="utf-8")
app.DONNEES = tmp
c = app.app.test_client()

r = c.get("/").get_data(as_text=True)
assert "2 offres" in r and "550 €/jour" in r
r = c.get("/?ville=Lyon").get_data(as_text=True)
assert "Data Engineer" in r and "Monteur vidéo" not in r
assert "Tech &amp; IT (1)" in r and "Photo, Vidéo &amp; Son" not in r   # compteurs croisés
assert "Aucune offre ne correspond" in c.get("/?ville=Lyon&type=Photo, Vidéo %26 Son").get_data(as_text=True)

# expérience et diplôme : affichés, filtrables, « Non précisé » quand absents
r = c.get("/?experience=3 ans%2B&diplome=Bac %2B5").get_data(as_text=True)
assert "1 offre" in r and "Data Engineer" in r and "Bac +5" in r
assert "1-3 ans (0)" in r and "Aucun diplôme (0)" in r
r = c.get("/?ville=Paris").get_data(as_text=True)
assert r.count('class="absent">Non précisé') == 4   # rémunération, durée, expérience, diplôme
assert "Aucune offre ne correspond" in c.get("/?experience=< 1 an").get_data(as_text=True)
assert [app.niveau_experience(e) for e in ["Débutant accepté", "0 an", "1 an", "2 à 4 ans", "3 ans", "10 ans", "Non précisé"]] \
    == ["< 1 an", "< 1 an", "1-3 ans", "1-3 ans", "3 ans+", "3 ans+", ""]
assert [app.niveau_diplome(d) for d in ["Aucun diplôme", "Bac +2", "Bac +3", "Bac +4", "Bac +5", "Bac +8", "Non précisé"]] \
    == ["Aucun diplôme", "", "Bac +3-4", "Bac +3-4", "Bac +5", "Bac +5", ""]
from scraper_mission_freelances import extraire_diplome, extraire_experience
assert extraire_experience("Profil\nVous avez entre 3 et 6 ans d'expérience en BI.") == "3 à 6 ans"
assert extraire_experience("Débutant(e)s bienvenu(e)s !") == "Débutant accepté"
assert extraire_experience("Mission de 12 mois") == "Non précisé"
assert extraire_diplome("Formation BAC+4/5 souhaitée") == "Bac +4"
assert extraire_diplome("Le but de la mission est de…") == "Non précisé"   # « but » n'est pas le BUT
# bugs trouvés en recette
from scraper_mission_freelances import extraire_remuneration
assert extraire_remuneration("TJM : 450 € HT. Démarrage le 05/01/2027") == "450 €/jour"          # pas « 5 - 450 »
assert extraire_experience("Mission de 3 ans. Expérience en Java appréciée.") == "Non précisé"  # durée ≠ expérience
assert extraire_experience("Expérience avancée sur .NET (5 à 8 ans) et Angular") == "5 à 8 ans"
assert app.blocs("-\n•Point\nTexte normal.") == [("ul", ["Point"]), ("p", "Texte normal.")]       # ligne « - » ignorée

r = c.get("/offre/data-engineer-lyon-1?ville=Lyon").get_data(as_text=True)
assert "<h3>Contexte</h3>" in r and "<li>Python</li>" in r and 'href="/?ville=Lyon"' in r
assert "Non précisé" in c.get("/offre/monteur-paris-2").get_data(as_text=True)  # champs calculés pour l'ancien format
assert c.get("/offre/inconnue").status_code == 404

r = c.get("/telecharger?ville=Lyon")
assert r.headers["Content-Disposition"] == 'attachment; filename="offres-Lyon.json"'
assert r.get_json() == {"par_ville": {"Lyon": [o1]}, "par_type": {"Tech & IT": [o1]}}
assert len(c.get("/telecharger").get_json()["par_ville"]) == 2

# dédoublonnage : même identifiant, même intitulé + ville, et chaîne des deux
from scraper_mission_freelances import dedoublonner
def offre(slug, titre, ville, desc="", remu=app.NON_DEFINI):
    return {"intitule": titre, "ville": ville, "description": desc, "remuneration": remu,
            "duree": app.NON_DEFINI, "url": f"https://x/missions/{slug}/"}
oa = offre("dba-paris-2c62e5cd", "DBA Oracle", "Paris", "court")
ob = offre("dba-bordeaux-2c62e5cd", "DBA Oracle", "Bordeaux", "description plus longue")   # même id que oa
oc = offre("dba-oracle-bordeaux-11111111", "DBA ORACLE (H/F)", "Bordeaux", remu="500 €/jour")  # même titre+ville que ob
od = offre("dba-oracle-lyon-22222222", "DBA Oracle", "Lyon")                               # autre ville : autre offre
assert dedoublonner([oa, ob, oc, od]) == [oc, od]   # oa, ob, oc ne font qu'une ; oc est la plus complète (rémunération)

from scraper_mission_freelances import anciennete_en_jours
assert [anciennete_en_jours(t) for t in ["Aujourd'hui", "Hier", "Il y a 4 jours", "Il y a 2 sem.", "Il y a 1 mois", "?"]] \
    == [0, 1, 4, 14, 30, 9999]

# après « Rechercher », retour sur la page d'origine seulement si elle est sur ce site
app.subprocess = types.SimpleNamespace(run=lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "erreur : réseau"))
r = c.post("/rechercher", headers={"Referer": "https://site-malveillant.example/piege"})
assert r.headers["Location"] == "/"
app.recherche["en_cours"] = False
r = c.post("/rechercher", headers={"Referer": "http://localhost/?ville=Lyon"})
assert r.headers["Location"] == "/?ville=Lyon"
time.sleep(0.2); app.recherche.update(en_cours=False, erreur=None)

# une recherche qui échoue garde les anciennes offres et affiche l'erreur
app.subprocess = types.SimpleNamespace(run=lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "erreur : réseau"))
avant = tmp.read_text(encoding="utf-8")
app.recherche["en_cours"] = True
app.lancer_scraper()
assert tmp.read_text(encoding="utf-8") == avant and not app.recherche["en_cours"]
assert "erreur : réseau" in c.get("/").get_data(as_text=True)

# mode en ligne (Vercel) : offres lues sur la branche « donnees », bouton qui lance le workflow GitHub
import gzip, requests
appels, runs = [], []
def faux_github(methode, url, **k):
    appels.append((methode, url.split(app.GH_REPO, 1)[1]))
    r = requests.Response(); r.status_code = 200
    if url.endswith("/commits/donnees"):
        r._content = json.dumps({"sha": "abc"}).encode()
    elif "/contents/offres.json.gz" in url:
        r._content = gzip.compress(tmp.read_bytes())
    elif url.endswith("/runs"):
        r._content = json.dumps({"workflow_runs": runs}).encode()
    elif url.endswith("/dispatches"):
        r.status_code = 204; r._content = b""
    return r
app.requests.request = faux_github
app.GITHUB, app.GH_TOKEN, app.GH_REPO = True, "jeton", "moi/depot"
app._cache.update(version=None, verifie=0)
r = c.get("/").get_data(as_text=True)
assert "2 offres" in r and "Rechercher les offres" in r
c.post("/rechercher")
assert ("POST", "/actions/workflows/scraper.yml/dispatches") in appels
assert c.get("/statut").get_json()["en_cours"]               # lancée à l'instant, pas encore listée par GitHub
runs.append({"status": "in_progress", "conclusion": None, "created_at": "2099-01-01T00:00:00Z"})
app._gh["lu"] = 0; appels.clear()
c.post("/rechercher")                                          # déjà en cours : pas de second lancement
assert not any(m == "POST" for m, _ in appels)
runs[0].update(status="completed", conclusion="failure")
app._gh["lu"] = 0
assert "terminé avec le statut « failure »" in c.get("/").get_data(as_text=True)

# le site ne part jamais vide : sans offres publiées (ou GitHub injoignable), il lit le JSON de base
base = tmp.with_name("base.json.gz")
base.write_bytes(gzip.compress(json.dumps({"par_ville": {"Nantes": [o1]}, "par_type": {"Tech & IT": [o1]}}).encode()))
app.BASE = base
def branche_absente(methode, url, **k):
    r = requests.Response(); r.status_code = 404; r._content = b"{}"; r.url = url
    return r
app.requests.request = branche_absente
app._cache.update(version=None, verifie=0)
assert "Nantes (1)" in c.get("/").get_data(as_text=True)
app.GITHUB = False
app.DONNEES = tmp.with_name("absent.json")
app._cache.update(version=None, verifie=0)
assert "Nantes (1)" in c.get("/").get_data(as_text=True)
print("ok")
