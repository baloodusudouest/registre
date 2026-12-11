# Reprise — Registre

À lire en premier dans une nouvelle session, et à mettre à jour à chaque fin de session, dans le même commit que le code.
Les décisions et le dossier complet sont dans le coffre de la maison (note de Registre) et dans le projet Claude
(`registre-dossier.md`, `registre-conseil.md`, `registre-avenant-2026-12-09.md`), pas ici (dépôt public).

## État (11/12/2026) — 0.2.0, tranche 1 recalée sur la sonde

Fait : cœur des séjours, dates, annonces garanties, calendrier et jetons de HA, adresses `/ha/…`, compte hôte,
écrans Séjours, fiche, Nouveau séjour, À traiter, Connexion, Réglages. Client de HA recalé sur la sonde du
11/12/2026 (vrai HA 2026.12.2) : `custom_token`, utilisateur `registre` non administrateur pour tout sauf la
suppression des jetons d'invité, faite avec `REGISTRE_HA_TOKEN_ADMIN` (choix de Julien du 11/12/2026). 63 tests sans
réseau, plus les tests d'écran.

**Jamais essayé sur la vraie installation** : l'appli elle-même (seule la sonde a tourné contre le vrai HA).

## Prochaines tranches (dans l'ordre)

1. **carnet** : recherche de personnes (assistant, `personne_id`), allergies / non aimés / plaisirs lus et écrits
   (`POST /ha/aliments/modifier`, échec affiché, pas de file), lien Immich par `personne_id` ; aliments de la chambre
   dans `/ha/etat` (allergies et non aimés seulement : les plaisirs restent hors de HA).
2. **Gazette et Sillage** : PDF approuvé relayé, page d'invité ; leurs routes `PUT /registre/sejours/{id}` (dans leurs dépôts).
3. **Accès** : invitation (modèle et balises, wifi remplacé côté HA), porte-carte PDF avec le QR du jeton.
4. **Reprise au premier démarrage** (séjours en cours et à venir lus dans HA, marqueur écrit, jetons rattachés,
   aucune annonce, « Invités à rattacher », profils de HA non perdus), comparaison du miroir chaque nuit (02:30).
   Les jetons déjà présents n'ont pas l'uid de Registre : les rattacher par `list_users` (jeton administrateur).
5. **Bascule de HA** (paquet `registre.yaml`, paquets réécrits, cartes) et Bac à sable.

## Pièges

- Un seul worker uvicorn (tâches de fond et verrous en mémoire).
- `maison.py` et `$lib/services/` sont des copies signées du socle : ne pas les retoucher ici.
- Les jetons : une ligne `demande` (avec son `custom_token`) est écrite AVANT `create_token` ; une réponse perdue
  donne HTTP 400 à l'essai suivant (custom_token déjà pris) et le jeton est adopté (`test_reponse_perdue_jamais_de_doublon`).
- `username` de `create_token` = NOM AFFICHÉ d'un utilisateur existant de HA, sinon HTTP 400 (piège de la sonde 1.0.0).
- `list_users` et `delete_token` refusent un jeton non administrateur ; l'attribut `tokens` de l'image du QR est
  incomplet pour lui (5 jetons vus sur 21) : ne jamais s'en servir pour retrouver un jeton.
- Les chambres viennent de `/data/chambres.json` : jamais de vrai nom de chambre ni de tableau dans ce dépôt.
