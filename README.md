# Sssssscrap

Site qui affiche les missions freelance de [mission-freelances.fr](https://www.mission-freelances.fr/), avec des filtres par ville, type d'emploi, expérience (< 1 an, 1-3 ans, 3 ans+) et diplôme minimum (Bac +3-4, Bac +5, Aucun diplôme), une page par offre (rémunération, durée, description), un bouton « Rechercher les offres » qui relance le scraper et un bouton « Télécharger en JSON » qui exporte les offres affichées (filtres compris, au même format que le scraper).

## En ligne sur Vercel

Sur Vercel, le site ne fait pas tourner le scraper lui-même (durée limitée, fichiers non conservés). Le travail est réparti ainsi :

1. le bouton « Rechercher les offres » lance le workflow GitHub Actions `.github/workflows/scraper.yml` ;
2. le workflow récupère toutes les offres (10 à 15 minutes) et publie `offres.json.gz` sur la branche `donnees`, réécrite à chaque fois ;
3. le site lit ce fichier sur GitHub et affiche les nouvelles offres dès qu'il est publié. Le bandeau « Recherche en cours » suit le workflow et recharge la page à la fin.

Le workflow tourne aussi chaque matin (6 h 17 à Paris en hiver) et peut être lancé à la main : onglet **Actions** → **Recherche des offres** → **Run workflow**. Il ne publie jamais une liste vide : si la recherche ne trouve rien, les offres précédentes restent.

### Configuration

1. **Clé GitHub** : github.com → Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token. Accès au seul dépôt `JbMig/Sssssscrap`, permissions **Actions : Read and write** et **Contents : Read-only**.
2. **Variables Vercel** : projet → Settings → Environment Variables :

   | Clé | Valeur |
   |---|---|
   | `GH_TOKEN` | la clé `github_pat_…` |
   | `GH_REPO` | `JbMig/Sssssscrap` |

   puis redéployez le projet.
3. **Premières offres** : cliquez sur « Rechercher les offres » (ou lancez le workflow à la main). Tant que la branche `donnees` n'existe pas, le site affiche « Aucune offre pour l'instant ».

`vercel.json` empêche Vercel de déployer la branche `donnees`, qui ne contient que les données. Gardez la clé GitHub uniquement dans les variables Vercel, jamais dans le code.

## En local

```bash
pip install -r requirements.txt
python app.py                         # http://localhost:5000 (sur Mac : PORT=8000 python app.py, le port 5000 est pris par AirPlay)
```

Sans `GH_TOKEN` ni `GH_REPO`, le bouton lance le scraper sur votre machine et écrit `offres.json` ; la page se met à jour toute seule à la fin. Avec ces deux variables, le site local se comporte comme la version en ligne.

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
| `.github/workflows/scraper.yml` | recherche quotidienne ou à la demande, publiée sur la branche `donnees` |
| `vercel.json` | réglage Vercel : pas de déploiement de la branche `donnees` |
| `templates/`, `static/style.css` | pages et style |
| `test_app.py` | vérifications sans réseau : `python test_app.py` |
| `PRODUCT.md`, `DESIGN.md` | contexte produit et choix de design |
