# Reprise — Registre

À lire en premier dans une nouvelle session, et à mettre à jour à chaque fin de session, dans le même commit que le code.
Les décisions et le dossier complet sont dans le coffre de la maison (note de Registre) et dans le projet Claude
(`registre-dossier.md`, `registre-conseil.md`, `registre-avenant-2026-12-09.md`), pas ici (dépôt public).

## État (09/12/2026) — 0.1.0, tranche 1 sur le V1

Fait : cœur des séjours, dates, annonces garanties, calendrier et jetons de HA (contre un faux HA), adresses `/ha/…`,
compte hôte, écrans Séjours, fiche, Nouveau séjour, À traiter, Connexion, Réglages. 57 tests (API sans réseau,
écrans PC et iPhone).

**Jamais essayé sur la vraie installation** : rien. Le client de HA (`app/ha.py`) et le faux HA (`tests/faux_ha.py`)
suivent la documentation, pas encore la sonde.

## Prochaines tranches (dans l'ordre)

1. **Recaler sur la sonde** dès que son rapport arrive : uid gardé après modification, `custom_token`, utilisateur
   non administrateur ; corriger `app/ha.py` et `tests/faux_ha.py` ensemble.
2. **carnet** : recherche de personnes (assistant, `personne_id`), allergies / non aimés / plaisirs lus et écrits
   (`POST /ha/aliments/modifier`, échec affiché, pas de file), lien Immich par `personne_id` ; aliments de la chambre
   dans `/ha/etat` (allergies et non aimés seulement : les plaisirs restent hors de HA).
3. **Gazette et Sillage** : PDF approuvé relayé, page d'invité ; leurs routes `PUT /registre/sejours/{id}` (dans leurs dépôts).
4. **Accès** : invitation (modèle et balises, wifi remplacé côté HA), porte-carte PDF avec le QR du jeton.
5. **Reprise au premier démarrage** (séjours en cours et à venir lus dans HA, marqueur écrit, jetons rattachés,
   aucune annonce, « Invités à rattacher », profils de HA non perdus), comparaison du miroir chaque nuit (02:30).
6. **Bascule de HA** (paquet `registre.yaml`, paquets réécrits, cartes) et Bac à sable.

## Pièges

- Un seul worker uvicorn (tâches de fond et verrous en mémoire).
- `maison.py` et `$lib/services/` sont des copies signées du socle : ne pas les retoucher ici.
- Les jetons : une ligne `demande` est écrite AVANT `create_token` ; sans elle, un HA lent à montrer le jeton
  ferait créer un doublon au tour suivant (trouvé par le test `test_jeton_lent_a_apparaitre_et_pas_de_doublon`).
- Les chambres viennent de `/data/chambres.json` : jamais de vrai nom de chambre ni de tableau dans ce dépôt.
