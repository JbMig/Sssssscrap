# Sssssscrap

Site qui affiche les missions freelance de [mission-freelances.fr](https://www.mission-freelances.fr/), avec des filtres par ville, type d'emploi, expérience (< 1 an, 1-3 ans, 3 ans+) et diplôme minimum (Bac +3-4, Bac +5, Aucun diplôme), une page par offre (rémunération, durée, description), un bouton « Rechercher les offres » qui relance le scraper et un bouton « Télécharger en JSON » qui exporte les offres affichées (filtres compris, au même format que le scraper).

## Lancer le site

```bash
pip install -r requirements.txt
python app.py                         # http://localhost:5000
```

Au premier lancement il n'y a pas encore d'offres : cliquez sur « Rechercher les offres ». La récupération complète (≈ 10 000 offres) prend 10 à 15 minutes, et la page se met à jour toute seule à la fin.

En ligne :

```bash
gunicorn -w 1 --threads 8 app:app
```

Gardez un seul worker : c'est lui qui empêche deux recherches de tourner en même temps. Évitez les hébergeurs qui mettent l'application en veille, la recherche serait interrompue.

## Utiliser le scraper seul

```bash
python scraper_mission_freelances.py                         # toutes les offres -> offres.json
python scraper_mission_freelances.py --liste paris --jours 0 --csv paris.csv
```

Options : `--liste` (page du site : `paris`, `lyon`, `tech-it`…), `--jours` (ancienneté maximale en jours ; « Il y a 2 sem. » compte 14 jours, « Il y a 1 mois » 30), `--max` (nombre d'offres), `--sortie` (fichier JSON), `--csv` (export CSV).

Chaque offre contient : `intitule`, `description`, `remuneration` (ex. « 550 €/jour », « 45 000 €/an », ou « non défini »), `duree` (ou « non défini »), `experience` (ex. « 5 ans », « 3 à 6 ans », « Débutant accepté »), `diplome` (diplôme minimum : « Bac +5 », « Bac +3 », « Aucun diplôme »…) — ces deux derniers valent « Non précisé » quand l'offre ne le dit pas — et `url`. Le JSON les range dans `par_ville` et `par_type`.

Chaque offre n'apparaît qu'une fois : le scraper (et le site, au chargement) fusionne les offres qui ont le même identifiant sur mission-freelances.fr ou le même intitulé dans la même ville, et garde la version la plus complète.

## Fichiers

| Fichier | Rôle |
|---|---|
| `scraper_mission_freelances.py` | récupère les offres et extrait rémunération et durée |
| `app.py` | site Flask : liste filtrée, page d'une offre, lancement du scraper |
| `templates/`, `static/style.css` | pages et style |
| `test_app.py` | vérifications sans réseau : `python test_app.py` |
| `PRODUCT.md`, `DESIGN.md` | contexte produit et choix de design |
