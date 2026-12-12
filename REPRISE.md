# Reprise — Registre

À lire en premier dans une nouvelle session, et à mettre à jour à chaque fin de session, dans le même commit que le code.
Les décisions et le dossier complet sont dans le coffre de la maison (note de Registre) et dans le projet Claude
(`registre-dossier.md`, `registre-conseil.md`, `registre-avenant-2026-12-09.md`), pas ici (dépôt public).

> **0.6.2 (12/12/2026)** : liste des séjours vide avec « Noter un séjour » sur place (composant `Vide` du socle 0.13.0). Jamais essayé sur la vraie installation.

> **0.6.1 (12/12/2026)** : icônes PNG refaites depuis `icone.svg` (c'étaient celles du socle). Jamais essayé sur la vraie installation.

## État (12/12/2026) — 0.6.0, calendrier des dates et deuxième invité sur une page

Fait : séjours, annonces, HA (sonde), carnet (0.3.0), Gazette et Sillage (0.4.0), invitation et porte-carte (0.5.0),
calendrier en deux clics et Nouveau séjour sur une seule page (0.6.0 : `lib/components/Calendrier.svelte`,
`lib/occupation.js` qui reprend la règle de `sejours.lit_libre`). Dans la stack depuis le 11/12/2026 (8090, Tailscale
9090) ; écrit dans HA avant la bascule (réserver dans Registre, plus dans la carte de HA).
**Jamais essayé sur la vraie installation.**

## Prochaines tranches (dans l'ordre)

1. ~~carnet~~ (0.3.0). Reste pour la reprise : « Invités à rattacher » (noms libres repris de HA).
2. ~~Gazette et Sillage~~ (0.4.0 ; Gazette 0.33, Sillage 0.28, carnet 3.11).
3. ~~Accès~~ (0.5.0 : invitation, porte-carte chevalet).
4. **Reprise au premier démarrage** (séjours en cours et à venir lus dans HA, marqueur écrit, jetons rattachés,
   aucune annonce, « Invités à rattacher », profils de HA non perdus), comparaison du miroir chaque nuit (02:30).
   Les jetons déjà présents n'ont pas l'uid de Registre : les rattacher par `list_users` (jeton administrateur).
5. **Bascule de HA** (paquet `registre.yaml`, paquets réécrits, cartes) et Bac à sable.

## Pièges

- Calendrier : `occupation.js` doit rester d'accord avec `sejours.lit_libre` / `_occupe` (départ inclus, un lit sur
  toute la période). S'ils divergent, le serveur refuse quand même : jamais d'écrasement.

- Un seul worker uvicorn (tâches de fond et verrous en mémoire).
- `maison.py` et `$lib/services/` sont des copies signées du socle : ne pas les retoucher ici.
- Les jetons : une ligne `demande` (avec son `custom_token`) est écrite AVANT `create_token` ; une réponse perdue
  donne HTTP 400 à l'essai suivant (custom_token déjà pris) et le jeton est adopté (`test_reponse_perdue_jamais_de_doublon`).
- `username` de `create_token` = NOM AFFICHÉ d'un utilisateur existant de HA, sinon HTTP 400 (piège de la sonde 1.0.0).
- `list_users` et `delete_token` refusent un jeton non administrateur ; l'attribut `tokens` de l'image du QR est
  incomplet pour lui (5 jetons vus sur 21) : ne jamais s'en servir pour retrouver un jeton.
- Les chambres viennent de `/data/chambres.json` : jamais de vrai nom de chambre ni de tableau dans ce dépôt.
