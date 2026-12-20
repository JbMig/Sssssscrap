# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Flask (Python) serving server-rendered pages, deployed on Vercel. The scraper runs in GitHub Actions and publishes offres.json.gz on the `donnees` branch, which the site reads.

## Users

Not specified by the user ("peu importe"). Anyone browsing freelance missions; no particular tone to set.

## Product Purpose

Display the freelance missions collected from mission-freelances.fr by `scraper_mission_freelances.py`, filter them by city, job type, required experience and minimum diploma, open each mission on its own readable page, and refresh the data on demand with a "Rechercher les offres" button that runs the scraper.

## Capabilities and Constraints

- Data per mission: intitulé, type (catégorie métier), ville, ancienneté, url (source page), description (plain text), rémunération (string or "non défini"), durée (string or "non défini"), expérience and diplôme (string or "Non précisé"). Each mission appears once (duplicates merged).
- About 11 000 missions, 6 job types; a full scrape takes about 7 minutes in GitHub Actions, so refresh runs there, never in the Vercel request.
- Language: French.

## Evidence on Hand

Real data only, from the scraper output. No invented missions, figures or testimonials.

## Product Principles

- The list must be fast to scan: title, city, rémunération, durée.
- Missing information says "Non précisé", never a guess.
- Refreshing never leaves the site empty or broken.
