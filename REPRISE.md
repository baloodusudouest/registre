# Reprise — Registre

À lire en premier dans une nouvelle session, et à mettre à jour à chaque fin de session, dans le même commit que le code.
Les décisions et le dossier complet sont dans le coffre de la maison (note de Registre) et dans le projet Claude
(`registre-dossier.md`, `registre-conseil.md`, `registre-avenant-2026-12-09.md`), pas ici (dépôt public).

## État (11/12/2026) — 0.3.0, tranche carnet faite

Fait : cœur des séjours, dates, annonces garanties, calendrier et jetons de HA (recalés sur la sonde du 11/12/2026 :
`custom_token`, utilisateur `registre`, `REGISTRE_HA_TOKEN_ADMIN` pour supprimer), adresses `/ha/…`, compte hôte,
écrans. Tranche carnet (0.3.0) : `app/carnet.py` (client des adresses `/registre/…` de carnet ≥ 3.10, jeton commun ;
mémoire `DUREE_PERSONNES_S` / `DUREE_ALIMENTS_S`, `PAUSE_PANNE_S`), `aliments_de_chambre` (ce que voit HA : jamais
plaisirs ni note), routes `/api/personnes`, `/api/sejours/{id}/aliments`, `/api/personnes/{pid}/aliments`,
`_completer_pour_ha` dans `/ha/etat`. Écran : `ChoixPersonne.svelte`, `Aliments.svelte`. Faux carnet :
`tests/faux_carnet.py`. 79 tests, plus 7 tests d'écran.

**Jamais essayé sur la vraie installation** : l'appli elle-même (seule la sonde a tourné contre le vrai HA).

## Prochaines tranches (dans l'ordre)

1. ~~carnet~~ (0.3.0). Reste pour la reprise : « Invités à rattacher » (noms libres repris de HA).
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
