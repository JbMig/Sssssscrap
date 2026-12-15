"""Vérifications rapides du site, sans réseau : python test_app.py"""
import json, subprocess, tempfile, types
from pathlib import Path

import app

o1 = {"intitule": "Data Engineer", "description": "Contexte\n• Python\n• SQL\nTJM : 550 €/jour. Durée : 6 mois",
      "remuneration": "550 €/jour", "duree": "6 mois", "url": "https://x/missions/data-engineer-lyon-1/"}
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

r = c.get("/offre/data-engineer-lyon-1?ville=Lyon").get_data(as_text=True)
assert "<h3>Contexte</h3>" in r and "<li>Python</li>" in r and 'href="/?ville=Lyon"' in r
assert "Non indiquée" in c.get("/offre/monteur-paris-2").get_data(as_text=True)  # champs calculés pour l'ancien format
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

# une recherche qui échoue garde les anciennes offres et affiche l'erreur
app.subprocess = types.SimpleNamespace(run=lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "erreur : réseau"))
avant = tmp.read_text(encoding="utf-8")
app.recherche["en_cours"] = True
app.lancer_scraper()
assert tmp.read_text(encoding="utf-8") == avant and not app.recherche["en_cours"]
assert "erreur : réseau" in c.get("/").get_data(as_text=True)
print("ok")
