# Registre

Seul maître des séjours d'une maison d'hôtes. Chaque séjour a un identifiant stable et un état
(réservé → en cours → terminé ; annulé) ; Registre annonce chaque changement, avec accusé de réception, au
calendrier et aux jetons d'invité de Home Assistant et aux autres applis de la maison (Gazette, Sillage, carnet).
C'est aussi le poste des hôtes : frise des séjours, fiche d'un séjour, assistant « Nouveau séjour ».

FastAPI + SQLite, interface Svelte 5 + Tailwind 4 (modèle commun : dépôt `socle`), image
`ghcr.io/baloodusudouest/registre`.

- Variables : `docker-compose.yml` et `.env.example` (aucune vraie valeur dans ce dépôt).
- Chambres : fichier `chambres.json` posé à la main dans le dossier de données (modèle : `chambres.exemple.json`).
- Reprise du travail : [`REPRISE.md`](REPRISE.md) ; historique : [`CHANGELOG.md`](CHANGELOG.md).

Essai à la main (maison inventée, faux Home Assistant) : `cd frontend && npx vite build && cd .. && python -m tests.demo`.
