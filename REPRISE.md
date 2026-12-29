# Reprise — Registre

À lire en premier dans une nouvelle session, et à mettre à jour à chaque fin de session, dans le même commit que le code.
Les décisions et le dossier complet sont dans le coffre de la maison (note de Registre) et dans le projet Claude
(`registre-dossier.md`, `registre-conseil.md`, `registre-avenant-2026-12-09.md`), pas ici (dépôt public).

> **0.17.0 (29 décembre 2026)** : bouton « Modifier » (chambre, dates, invités). Cœur : `sejours.modifier` (une version, une ligne d'historique ; `modifier_dates` et `modifier_invites` passent par lui). Une chambre quittée se lit dans l'historique (`abonnes.a_change_de_chambre`) : calendrier (`_deplacer_origine`, `_retirer_ailleurs`), jetons (colonne `jetons.chambre`, migration 5 ; `custom_token` suivi de la clé de la chambre), page Sillage (`main._relire_pages_quittees`). Demande Gazette ≥ 0.39.1. Tests : `tests/test_modifier.py`, `test_modifier_…` de `tests/test_ecran.py`. **Jamais essayé sur la vraie installation** : le déplacement d'un évènement et d'un jeton d'une chambre à l'autre dans le vrai Home Assistant.
>
> **0.16.0 (28 décembre 2026)** : `GET /externe/presents` (jeton commun) pour Comptoir ≥ 0.28.0 : personnes en séjour aujourd'hui, jour du départ compris ; `tests/test_presents.py`. Jamais essayé sur la vraie installation.
>
> **0.15.0 (28 décembre 2026)** : les soirées de Douze points, pour information. `app/soirees.py` (`Soirees` : lecture de `GET /externe/calendrier` de Douze points ≥ 1.57.0, cache d'une minute, **rien en base, aucune annonce**, pas dans `ETAT["abonnes"]`), routes `/api/soirees` et `/api/soirees/{id}/ouvrir` dans `main.py`. Écran : `lib/soirees.js`, `LigneSoiree.svelte`, `Sejours.svelte` (ligne de frise, deux listes), `Fiche.svelte`, `Nouveau.svelte`, `Calendrier.svelte` (`soirees`). « Dorment à la maison » : même `personne_id`, arrivée ≤ jour < départ, ni annulé ni test. Tests : `tests/test_soirees.py`, fin de `tests/test_ecran.py`. **Jamais essayé sur la vraie installation** : la lecture du vrai Douze points, l'adresse prise dans l'annuaire de l'Anneau, les vrais identifiants de carnet des deux côtés. Les tests d'écran ont un échec intermittent (délai de 30 s sur un écran pas encore chargé), déjà présent en 0.14.0.
>
> **0.14.0 (22 décembre 2026)** : rattrapage du socle 0.18.1 (boutons à bascule, Journal `maintenir`, heure de copie `maison.heure_copie`) ; détail dans `CHANGELOG.md`. Jamais essayé sur la vraie installation.
>
> **Fiches « Foyer » de carnet (3.27.0)** : un séjour noté avant peut garder dans `invites.personne_id` l'identifiant d'une fiche devenue un foyer. Pour repérer ces invités : les `personne_id` de la table `invites` absents de `GET /registre/personnes` chez carnet (qui ne rend plus les foyers ; une fiche retirée de carnet y manque aussi). Leur alimentation est la réunion des membres et sa modification est refusée (409). Depuis carnet 3.27.1 la réponse porte `foyer: true` : la fiche du séjour cache alors les champs d'ajout et de retrait.
>
> **Journal** : une ligne de réglages qui mêle une première saisie et une valeur modifiée s'annule entièrement par appui maintenu.
>
> **0.13.1 (20 décembre 2026)** : bouton du socle 0.17.3 (lien sans pourtour). Jamais essayé sur la vraie installation.
>
> **État (20/12/2026) — 0.13.0** : charte commune 0.17.0 (socle 0.17.1, comme Projectionniste 0.7.1 et Gazette 0.37.0). Menu À traiter / Séjours / Chambres / Personnes / Connexion / Réglages ; ouverture sur Séjours (`frontend/src/lib/config.js`, `docs/dossier.md`) ; À traiter en tuiles ; Réglages par blocs avec le Journal commun (`app/journal.py` signé, `app/ecritures.py` : phrases et reprise sans perte de l'ancienne table `journal_ecritures`, une clé par ligne) ; dates et nuits communes (`lib/dates.ts`, `lib/format.js`) ; photos ouvertes dans Immich (`/api/photos/<photo>/immich`, adresse lue dans l'annuaire de l'Anneau) ; même origine sur toute écriture ; `/api/etat`, `/api/changelog` ; suppressions en `BoutonMaintenu`. Tests : `tests/test_charte.py` (serveur), `tests/test_ecran_charte.py` (écran). CI : `tools/controle_boutons.py` et pyflakes sur `app/`. **Laissé** : « Reprise depuis Home Assistant » toujours dans Réglages (la fiche Home Assistant du socle n'a pas d'emplacement pour une action) ; « l'IA du PC » pour les textes d'invitation et de porte-carte (évolution à cadrer). Relu par Ultron (R1–R13) : `journal.db` dans la copie de nuit, nuits sur la fiche d'une personne, `/ha/etat` ne compte plus « version » et compte « donnees » (à reporter dans le coffre), l'Anneau écarte les tuiles hors badge, « Supprimé dans Home Assistant » refusé en lecture seule. **Jamais essayé sur la vraie installation** : l'ouverture d'une photo dans le vrai Immich (chemin `/photos/<identifiant>` supposé, identifiant de la photo tel que Sillage le relaie), l'annuaire réel de l'Anneau, la reprise de l'ancien historique sur la vraie base, l'affichage sur PC et iPhone réels.

> **État (19/12/2026) — 0.12.0** : listes repliables (`Repliable` du socle 0.15.0, ouvertes jusqu'à 5 éléments, repliées au-delà, aucune mémoire) : voir `CHANGELOG.md` pour la liste des listes. Laissées telles quelles : navigation et onglets, grille de tuiles de À traiter, listes principales d'un écran (Séjours passés, résultats de la recherche d'un invité, Personnes, tableau des chambres hors lignes), grille de photos, pastilles d'alimentation (jamais repliées : allergies visibles), listes déjà dans un bloc dédié du guide d'un service, champs de saisie des invités. Tests : `tests/test_listes_repliables.py`. À décider avec le propriétaire : replier aussi les listes principales (Séjours passés, Personnes, recherche) ? Jamais essayé sur la vraie installation : l'affichage sur PC et iPhone réels.

> **État (17/12/2026) — 0.11.0** : fiche Personne = reprise de tous ses séjours avec livre d'or (tous les mots du séjour, lecture seule) et 6 photos par séjour, résumé en tête (`GET /api/annuaire/souvenirs`, bloc « 0.11.0 » de `main.py` ; `lib/components/ReprisePersonne.svelte` ; `?onglet=souvenirs` dans `Fiche.svelte`). 4 séjours lus en même temps, coupe-circuit par source sur un lot tout en panne. « Jours » = départ − arrivée + 1, comme `periodeCourte`. Tests : `tests/test_souvenirs_personne.py`. Jamais essayé sur la vraie installation (en particulier : durée de la première lecture d'une personne à 20 séjours ou plus, avec le vrai carnet et le vrai Sillage).

> **0.10.0 (13/12/2026)** : frise des séjours sur deux semaines (lundi → dimanche, colonnes qui remplissent la largeur), flèches d'une semaine, « Aujourd'hui » = lundi de la semaine (`pages/Sejours.svelte`, `lundi()` dans `lib/format.js`, `.frise` dans `app.css`). Test `test_frise_deux_semaines_du_lundi`. Jamais essayé sur la vraie installation.

> **0.9.0 (13/12/2026)** : contrat 4, « À traiter » lu par l'Anneau (`maison.py` 0.12.0, `AllerALaTuile.svelte`). `GET /api/maison/a-traiter` publie les tuiles de l'écran (`_tuiles_a_traiter` dans `main.py`, même calcul que `/api/a-traiter` ; ids : `chambres`, `annonces`, `jetons`, `evenements`, `jetons-rattacher`, `ha-a-corriger`, `rattacher`, `mots`, sans « Annonces en attente de version » qui n'est qu'une information). `A_TRAITER.oublier()` après chaque écriture réussie (middleware). Écran : `section id=<id>` (tirets), routeur coupé au premier « ? ». Tests : `tests/test_a_traiter_anneau.py`, `test_a_traiter_ouvert_sur_une_tuile_par_l_anneau`. Jamais essayé sur la vraie installation.

> **0.8.0 (12/12/2026)** : ranger le livre d'or depuis Registre (tuile « Mots sans séjour » active, menu dans Souvenirs ; dossier « Ranger le livre d'or » et annexe). **Ordre de mise en service : carnet 3.14.0 d'abord (il annonce `livre-or-rangement` dans `/health`), Registre 0.8.0 ensuite** ; sans la capacité, tout reste en lecture seule avec un message. Où : `app/livre_or.py` (mots, propositions), `app/carnet.py` (client), routes `/api/livre-or/…` dans `main.py` (bloc 0.8.0), `MotLivreOr.svelte`, `tests/faux_carnet.py` (contrat simulé), `tests/test_livre_or.py`. **Jamais essayé sur la vraie installation** : tout (les 4 gestes contre le vrai carnet 3.14.0, le 409 « le mot a changé », les propositions sur les vrais séjours accusés, le message de suppression relayé, l'identité actuelle d'un signataire fusionné : Registre compare le `personne_id` gardé dans ses invités et, à défaut, le nom).

> **0.7.1 (12/12/2026)** : geste « Corriger » (dates, ou « n'a pas eu lieu ») sur un séjour REPRIS seulement, maître et hôte ; l'évènement de HA d'origine suit, une série répétée ou un évènement horaire va dans la tuile « Évènement HA à corriger à la main » (migration 4). Correctif de `ChoixPersonne` (liste de carnet tardive). **Jamais essayé sur la vraie installation.**

> **0.7.0 (12/12/2026)** : séjours passés, chambres, personnes, souvenirs, reprise des calendriers de HA (dossier v0.2 et contrat du 12/12/2026 ; livraison d'un seul coup avec Gazette 0.34.0, Sillage 0.29.0, carnet 3.13.0, Registre en dernier). **Jamais essayé sur la vraie installation** : tout est essayé avec de faux services (`tests/faux_ha.py`, `faux_abonne.py` : FauxGazette et FauxSillage, `faux_carnet.py`).

> **0.6.2 (12/12/2026)** : liste des séjours vide avec « Noter un séjour » sur place (composant `Vide` du socle 0.13.0). Jamais essayé sur la vraie installation.

> **0.6.1 (12/12/2026)** : icônes PNG refaites depuis `icone.svg` (c'étaient celles du socle). Jamais essayé sur la vraie installation.

## État (12/12/2026) — 0.6.0, calendrier des dates et deuxième invité sur une page

Fait : séjours, annonces, HA (sonde), carnet (0.3.0), Gazette et Sillage (0.4.0), invitation et porte-carte (0.5.0),
calendrier en deux clics et Nouveau séjour sur une seule page (0.6.0 : `lib/components/Calendrier.svelte`,
`lib/occupation.js` qui reprend la règle de `sejours.lit_libre`). Dans la stack depuis le 11/12/2026 (8090, Tailscale
9090) ; écrit dans HA avant la bascule (réserver dans Registre, plus dans la carte de HA).
**Jamais essayé sur la vraie installation.**

## 0.7.0 : où est quoi

- `app/reprise.py` (reprise, classement, « Invités à rattacher », « Évènements à vérifier »), `ha.poser_marqueur`,
  `sejours.reprendre / marquer_test / rattacher_invite / lit_libre_reprise`, `vues.py` (frise, passés, tableau des
  chambres, annuaire), `lectures.py` (cache 10 min, miniatures), routes dans `main.py` (bloc « 0.7.0 »).
- Ordre de mise en service : Gazette, Sillage et carnet d'abord (ils annoncent `capacites` dans `/health`), Registre en
  dernier ; copie de `registre.db` et du `.ics` de HA ; puis Réglages > « Lancer la reprise des séjours » (maître).
  Une annonce `repris` ou `test` attend (« en attente de version », sans alerte) tant qu'un abonné n'annonce pas les deux capacités.
- Avant la mise en service, une sonde reste à faire : lire les 3 calendriers sur toute leur durée, essayer
  `calendar/event/update` sur un ancien évènement d'essai, regarder ce que contiennent vraiment les mots du livre d'or.

## Jamais essayé sur la vraie installation (0.7.0)

Tout. En particulier : l'adoption d'un jeton existant (`list_users`) et la réutilisation de l'évènement d'origine par l'abonné calendrier ; la copie `registre.db` sur le vrai dossier de données ; la lecture de calendriers sur 8 ans (tranches de 366 jours, début réglable à 2018-01-01) ;
`calendar/event/update` pour le marqueur sur d'anciens évènements ; le découpage des titres (« & », « + », « , », « ; »,
« et ») et le suffixe « (dates) » sur les vrais titres ; l'index des noms de carnet (champ `nom`, comparaison sans
accents ni casse) ; les vraies routes `/registre/…` de Gazette, Sillage et carnet ; la redirection vers la page Sillage
(adresse de l'annuaire) ; les miniatures webp d'Immich ; le débit des ~200 annonces repris par lots de 30.

## Prochaines tranches (dans l'ordre)

1. ~~carnet~~ (0.3.0). Reste pour la reprise : « Invités à rattacher » (noms libres repris de HA).
2. ~~Gazette et Sillage~~ (0.4.0 ; Gazette 0.33, Sillage 0.28, carnet 3.11).
3. ~~Accès~~ (0.5.0 : invitation, porte-carte chevalet).
4. ~~Reprise au premier démarrage~~ : remplacée par la reprise de TOUS les séjours (0.7.0, lancée à la main). Reste :
   comparaison du miroir chaque nuit (heure à choisir : pas 02:30, réservée à la copie de nuit de l'Anneau) ; jetons déjà présents (sans l'uid de Registre) à rattacher par `list_users`
   (jeton administrateur) : voir la décision A (adoption ou « Jetons à rattacher »).
5. **Bascule de HA** (paquet `registre.yaml`, paquets réécrits, cartes) et Bac à sable.

## Pièges

- 0.7.1 : « un séjour fini ne se rouvre jamais » a UNE exception, écrite : `corriger_dates_repris` et `n_a_pas_eu_lieu`, seulement si `repris = 1` et état `termine` (l'état reste `termine` pour une correction de dates). Un séjour repris n'est annoncé au calendrier (`signaler(..., calendrier=True)`) que pour ces deux gestes, jamais aux jetons. Une série répétée ou un évènement horaire d'origine n'est jamais modifié (tuile à corriger à la main). Tests d'écran : la démo est partagée par module, un test qui change un séjour de la démo doit avoir le sien (Gaspard Fabre, Bérénice Perrin) ; ne jamais taper dans `ChoixPersonne` en comptant sur une liste déjà là.

- Calendrier : `occupation.js` doit rester d'accord avec `sejours.lit_libre` / `_occupe` (départ inclus, un lit sur
  toute la période). S'ils divergent, le serveur refuse quand même : jamais d'écrasement.

- Décisions du propriétaire du 12/12/2026 : (A) arrivée ET départ passés = séjour « repris » (annoncé à Gazette, Sillage et
  carnet seulement) ; en cours ou à venir = séjour NORMAL (`repris = 0`), annoncé à tous, évènement d'origine rattaché et
  réutilisé par l'abonné calendrier (repéré par `ha_uid`, jamais recopié) ; jetons : adoption d'un jeton existant avec
  le jeton administrateur, sinon rien de créé et tuile « Jetons à rattacher » ; (B) annuler ou déplacer un séjour issu
  d'un évènement met l'évènement à jour ou le supprime (titre, description, lieu gardés ; série jamais touchée) ;
  (C) copie de `registre.db` avant la reprise, copie ratée = refus.
- B ne joue pas pour un séjour « repris » (passé) : un séjour terminé ne s'annule ni ne se déplace. Il joue pour les séjours
  issus d'un évènement en cours ou à venir. Les séjours repris ne reçoivent ni calendrier ni jetons.
- Clé d'un évènement : (calendrier, uid, "") ; le début n'est rempli que pour une occurrence de série. Changer les dates
  d'un évènement dans HA après la reprise ne crée donc pas de doublon (le séjour de Registre ne suit pas : Registre est maître).
- Doublon probable : même chambre, mêmes dates et un invité en commun (nom normalisé ou `personne_id`) : « à vérifier »,
  jamais sur le lit 2. Un séjour issu de la reprise (`cree_par = 'reprise'`) dont un invité reste en nom libre est dans
  « Invités à rattacher » jusqu'à « Relier à carnet » ou « Garder en nom libre ».
- `ha.jeton_de_chambre` lit les champs `user`, `name`, `start_date`, `end_date`, `uid` de `list_users` : jamais essayé sur le vrai HA.
- La copie `registre-avant-reprise-*.db` n'est jamais purgée par Registre (à ranger à la main).
- Lecture seule : les nouveaux gestes (reprise, test, rattacher, corriger le numéro, écarter) sont refusés (409), plus
  strict que les gestes de séjours existants (qui restent locaux).
- Les clés `ha_*` d'un séjour repris sont internes : jamais dans l'API ni dans l'annonce. Un évènement qui porte déjà le
  marqueur d'un séjour de Registre n'est pas repris (sa clé est notée).
- La page Sillage des Souvenirs passe par `/api/sejours/{id}/sillage` (redirection) : aucune adresse de Sillage dans les
  réponses JSON. La fiche (onglet Séjour) garde le lien historique `sillage.lien` de la 0.4.0.
- Un seul worker uvicorn (tâches de fond et verrous en mémoire).
- `maison.py` et `$lib/services/` sont des copies signées du socle : ne pas les retoucher ici.
- Les jetons : une ligne `demande` (avec son `custom_token`) est écrite AVANT `create_token` ; une réponse perdue
  donne HTTP 400 à l'essai suivant (custom_token déjà pris) et le jeton est adopté (`test_reponse_perdue_jamais_de_doublon`).
- `username` de `create_token` = NOM AFFICHÉ d'un utilisateur existant de HA, sinon HTTP 400 (piège de la sonde 1.0.0).
- `list_users` et `delete_token` refusent un jeton non administrateur ; l'attribut `tokens` de l'image du QR est
  incomplet pour lui (5 jetons vus sur 21) : ne jamais s'en servir pour retrouver un jeton.
- Les chambres viennent de `/data/chambres.json` : jamais de vrai nom de chambre ni de tableau dans ce dépôt.
