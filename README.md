# Sssssscrap

**Site en ligne : [sssssscrap.vercel.app](https://sssssscrap.vercel.app/)**

Projet du **Groupe 8** : Jean Baptiste, Antonin B, Axil, Thomas et Félix.

Site qui affiche les missions freelance de [mission-freelances.fr](https://www.mission-freelances.fr/), avec des filtres par ville, type d'emploi, expérience (< 1 an, 1-3 ans, 3 ans+) et diplôme minimum (Bac +3-4, Bac +5, Aucun diplôme), une page par offre (rémunération, durée, expérience, diplôme, description), un bouton « Rechercher les offres » qui relance le scraper et un bouton « Télécharger en JSON » qui exporte les offres affichées (filtres compris, au même format que le scraper).

## En ligne sur Vercel

Sur Vercel, le site ne fait pas tourner le scraper lui-même (durée limitée, fichiers non conservés). Il a besoin de deux variables d'environnement dans le projet Vercel : `GH_TOKEN` (clé GitHub avec les droits Actions et Contents sur le dépôt) et `GH_REPO` (`JbMig/Sssssscrap`). Le travail est réparti ainsi :

1. le bouton « Rechercher les offres » lance le workflow GitHub Actions `.github/workflows/scraper.yml` ;
2. le workflow récupère toutes les offres (environ 7 minutes) et publie `offres.json.gz` sur la branche `donnees`, réécrite à chaque fois ;
3. le site lit ce fichier sur GitHub et affiche les nouvelles offres dès qu'il est publié. Le bandeau « Recherche en cours » suit le workflow et recharge la page à la fin.

Le workflow peut aussi être lancé à la main : onglet **Actions** → **Recherche des offres** → **Run workflow**. Il ne publie jamais une liste vide : si la recherche ne trouve rien, les offres précédentes restent.

Le site ne part jamais vide : `offres.json.gz`, à la racine du dépôt, contient des offres récupérées par le scraper. Le site les affiche tant qu'aucune recherche n'a été publiée sur la branche `donnees`, ou si GitHub est injoignable. La branche `donnees` contient son propre `vercel.json`, qui empêche Vercel de la déployer.

## En local

```bash
pip install -r requirements.txt
python app.py                         # http://localhost:5000 (sur Mac : PORT=8000 python app.py, le port 5000 est pris par AirPlay)
```

Sans `GH_TOKEN` ni `GH_REPO`, le site affiche `offres.json` s'il existe (sinon les offres de départ de `offres.json.gz`), et le bouton lance le scraper sur votre machine et écrit `offres.json` ; la page se met à jour toute seule à la fin. Avec ces deux variables, le site local se comporte comme la version en ligne.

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
| `scraper_mission_freelances.py` | récupère les offres, extrait rémunération, durée, expérience et diplôme, retire les doublons |
| `app.py` | site Flask : liste filtrée, page d'une offre, lancement de la recherche (GitHub Actions ou local) |
| `.github/workflows/scraper.yml` | recherche à la demande, publiée sur la branche `donnees` |
| `offres.json.gz` | offres de départ, affichées tant qu'aucune recherche n'est publiée |
| `templates/`, `static/style.css` | pages et style |
| `test_app.py` | vérifications sans réseau : `python test_app.py` |
| `PRODUCT.md`, `DESIGN.md` | contexte produit et choix de design |
