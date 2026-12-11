# Reprise — Registre

À lire en premier dans une nouvelle session, et à mettre à jour à chaque fin de session, dans le même commit que le code.
Les décisions et le dossier complet sont dans le coffre de la maison (note de Registre) et dans le projet Claude
(`registre-dossier.md`, `registre-conseil.md`, `registre-avenant-2026-12-09.md`), pas ici (dépôt public).

## État (11/12/2026) — 0.5.0, tranche invitation et porte-carte faite

Fait : séjours, annonces, HA (sonde), carnet (0.3.0), Gazette et Sillage (0.4.0), invitation et porte-carte (0.5.0) :
`app/invitation.py` (`MODELE_DEFAUT`, `prenoms`, `periode_longue`, `lien_acces`, `remplir`, `manques`, `porte_carte`
— reportlab + segno, A4, deux faces de 148 × 105 mm, face arrière tournée de 180°, `_wifi_qr` échappé) ;
réglages `maison`, `invitation`, `phrases` (« cle=phrase ») ; config `wifi_ssid`, `wifi_mdp`, `wifi_securite`,
`lien_invite_base` ; routes `/api/sejours/{id}/invitation`, `/api/sejours/{id}/porte-carte.pdf` ; `/ha/etat` ›
`invitation` (wifi en balises). 89 tests, plus 8 tests d'écran.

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

- Un seul worker uvicorn (tâches de fond et verrous en mémoire).
- `maison.py` et `$lib/services/` sont des copies signées du socle : ne pas les retoucher ici.
- Les jetons : une ligne `demande` (avec son `custom_token`) est écrite AVANT `create_token` ; une réponse perdue
  donne HTTP 400 à l'essai suivant (custom_token déjà pris) et le jeton est adopté (`test_reponse_perdue_jamais_de_doublon`).
- `username` de `create_token` = NOM AFFICHÉ d'un utilisateur existant de HA, sinon HTTP 400 (piège de la sonde 1.0.0).
- `list_users` et `delete_token` refusent un jeton non administrateur ; l'attribut `tokens` de l'image du QR est
  incomplet pour lui (5 jetons vus sur 21) : ne jamais s'en servir pour retrouver un jeton.
- Les chambres viennent de `/data/chambres.json` : jamais de vrai nom de chambre ni de tableau dans ce dépôt.
