# Journal des versions — Registre

## 0.1.0 — 9 décembre 2026

Première tranche : le cœur des séjours et les écrans des hôtes. **Jamais essayé sur la vraie installation.**

- Séjours dans SQLite (`/data/registre.db`) : un séjour = un lit d'une chambre, arrivée et départ inclus,
  identifiant ULID, état `reserve` → `en_cours` → `termine`, `annule` par un geste humain ; version + 1 et ligne
  d'historique (avant, après, auteur) à chaque changement ; jamais d'écrasement sur un lit.
- Conversion des dates unique et testée (fin exclusive du calendrier, jetons en heure de Paris relus en UTC,
  changements d'heure) ; « aujourd'hui » est le jour de Paris.
- Annonces garanties : une ligne par (abonné, séjour), dernière version complète, accusé de réception, nouvel
  essai toutes les 10 min, « Annonces non reçues » après une heure, « Renvoyer ».
- Abonnés : calendrier de la chambre dans Home Assistant (recopie, marqueur `registre:<id>`), jetons d'invité
  (demande notée avant l'appel : jamais de doublon si HA tarde à montrer le jeton ; raccourci = nouveau jeton puis
  l'ancien « à supprimer »), Gazette, Sillage, carnet (`PUT /registre/sejours/<id>`, routes encore à écrire chez eux).
- Client Home Assistant isolé dans `app/ha.py`, écrit avant la sonde : à recaler sur son rapport.
- Adresses pour Home Assistant (`/ha/etat`, `/ha/sejours…`, jeton `REGISTRE_JETON_HA`) : état de chaque chambre
  (libre, réservée, en préparation, occupée), séjour affiché, habitués, mode maison d'hôte.
- Compte hôte (code propre, blocage après 5 codes faux) à côté du compte maître ; Réglages réservés au maître.
- Écrans : Séjours (frise de quatre semaines par lit et liste), fiche d'un séjour, Nouveau séjour en deux étapes,
  À traiter, Connexion (écran commun), Réglages (chambres, « Terminer tous les séjours en cours », journal des écritures).
- Couleur : vert sauge `#9dc3a7`.
