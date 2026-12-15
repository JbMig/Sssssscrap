---
version: 1
slug: "templates-index-html"
primary_target: "templates/index.html"
related_targets: ["templates/offre.html"]
---

Scope: mission list (/) and mission detail (/offre/<id>). Mode: Operate.
Task: filter ~10 000 freelance missions by ville and type d'emploi, scan title/ville/rémunération/durée, open one, refresh data via scraper.
Constraints: French copy; missing info omitted on cards, "Non indiqué" on detail; refresh runs in background (10–15 min).

## Direction contract
THESIS: the category standard played straight: a clean, trustworthy job board that disappears into the task. Refuses decoration, not polish.
OWN-WORLD: cool white ground, ink #15171c text, one deep blue accent for actions, selection and focus only; 1px neutral borders, 12px radius, system UI sans, tabular numerals.
STORY: the visitor narrows by ville and type, scans frames, opens one mission, reads it, follows the source link; anyone can refresh the data.
FIRST VIEWPORT: top bar with site name left and "Rechercher les offres" primary button right; filter row (Ville select, Type d'emploi select, reset); result count; three-column grid of mission frames.
FORM: canon (category standard), chosen by the user over the roll. seed:fc7a64a84e7b0e9b
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
