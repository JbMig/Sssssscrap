# Design

Category-standard job board, chosen by the user over the rolled directions: clean, quiet, built to disappear into the task.

## Color (Restrained)

| Token | Value | Use |
|---|---|---|
| `--fond` | `#ffffff` | frames, top bar, inputs |
| `--fond-2` | `#f5f6f8` | page ground |
| `--encre` | `#15171c` | text |
| `--encre-2` | `#4f5562` | labels, secondary text (≥ 4.5:1 on both grounds) |
| `--trait` / `--trait-fort` | `#e3e5ea` / `#c9ccd4` | borders at rest / hover and inputs |
| `--accent` / `--accent-fonce` | `#2743c9` / `#1c33a3` | primary action, links, focus ring, selection |
| `--accent-pale` | `#eef1fd` | progress banner, text selection |
| `--erreur` / `--erreur-pale` | `#b42318` / `#fef3f2` | failed refresh banner |

The accent is only for actions, links, focus and selection, never for decoration.

## Type

System UI stack, one family. Tabular numerals everywhere. Sizes: 32 (offer title), 20 (count, section), 17 (frame title), 16 (body), 15 (controls), 14 (labels), 13 (frame type). Weights 400 / 500 / 600 / 650 / 700. Description text at 68ch, 1.65 line height.

## Components

- **Frame (`.cadre`)**: white, 1px border, 12px radius, 20px padding; type label, title, then a label/value grid (Ville, Rémunération, Durée, Expérience, Diplôme) pinned to the bottom. Missing values show "Non précisé", muted. Hover (fine pointers only): stronger border, soft offset shadow, title in accent. Press: scale 0.99.
- **Button (`.bouton`)**: 40px high, 8px radius; primary is solid accent. Press: scale 0.97, 160ms ease-out. Busy state: disabled, spinner, "Recherche en cours…".
- **Select**: 44px, native control with a custom chevron; four filters in one row (Ville and Type d'emploi 240px, Expérience and Diplôme minimum 170px), each option showing its count given the other filters.
- **Banner**: full content width, pale tint, enters with `@starting-style` (opacity + 4px, 250ms).
- **Empty state**: white panel, centered heading, one explanation, one action.
- **Offer page**: 760px column; facts panel (Ville, Rémunération, Durée, Expérience, Diplôme; "Non précisé" muted when missing), primary link to the source, description split into headings, paragraphs and bullet lists.

## Motion

Only feedback and state: press scale, hover color and border (150ms), banner entry. `prefers-reduced-motion` keeps color changes and drops transforms.

## Layout

1200px container, 24px gutters (16px under 640px). Grid `auto-fill, minmax(300px, 1fr)`, 16px gaps. Sticky 64px top bar.
