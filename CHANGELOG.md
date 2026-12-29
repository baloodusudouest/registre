# Journal des versions — Registre

## 0.17.0 — 29 décembre 2026 (« Modifier » : dates, chambre et nom ensemble)
- **Demande du propriétaire** : dans la fiche d'un séjour, « Modifier les dates » devient « **Modifier** » : chambre, dates et invités (personne de carnet ou nom libre), enregistrés d'un seul coup ou pas du tout. « Modifier les invités » est retiré.
- **Changer de chambre** : Registre prend le premier lit libre ; une chambre prise à ces dates est signalée avant d'enregistrer, et refusée par le serveur. Permis pendant le séjour (l'arrivée, elle, ne bouge plus), avec un avertissement : l'accès de l'ancienne chambre est remplacé, l'invitation et le porte-carte sont à redonner.
- **Home Assistant suit** : évènement créé dans le calendrier de la nouvelle chambre puis retiré de l'ancienne ; nouveau jeton d'accès puis ancien supprimé (sans jeton administrateur : « Jetons à supprimer »). Un évènement d'origine repris de Home Assistant garde sa description et son lieu ; une série répétée n'est jamais touchée (« Évènement HA à corriger à la main »).
- Changer les invités d'un séjour issu d'un évènement de Home Assistant met aussi à jour le titre de cet évènement (il gardait l'ancien nom).
- La page Sillage de la chambre quittée est relue.
- **Gazette 0.39.1 ou plus** : avant, un changement de chambre y supprimait le numéro de La Récidive de l'invité.
- `POST /api/sejours/{id}/modifier` ; base en version 5 (chambre de chaque jeton, remplie toute seule) : une image plus ancienne refuse ensuite cette base.
- Le choix de la chambre a un nom fixe pour les lecteurs d'écran.
- Jamais essayé sur la vraie installation.

## 0.16.0 — 28 décembre 2026 (qui est à la maison, pour Comptoir)
- **Demande du propriétaire** : à l'ouverture d'une soirée, Comptoir propose les personnes présentes.
- Nouvelle lecture `GET /externe/presents` (jeton commun ; sans lui, porte fermée) : nom et identifiant de carnet des personnes en séjour aujourd'hui, jour du départ compris. Ni chambre, ni dates ; jamais un séjour annulé, terminé ou test.
- Rien ne change à l'écran. Jamais essayé sur la vraie installation.

## 0.15.0 — 28 décembre 2026 (les soirées Douze points, pour information)
- **Demande du propriétaire** : une soirée Douze points s'inscrit dans Registre dès qu'elle a une date, et y reste une fois passée. C'est une information : elle ne prend aucun lit, n'est annoncée à aucun service et n'est pas gardée dans la base de Registre.
- **Séjours** : une ligne « Soirée » en tête de la frise, seulement s'il y en a une dans les deux semaines ; une ligne à sa date dans « En cours et à venir » et dans « Passés » (sauf quand une chambre est choisie), avec l'heure, le nombre d'invités, leurs prénoms et ceux qui dorment à la maison cette nuit-là.
- **Fiche d'un séjour** : « Soirée pendant ce séjour ». **Nouveau séjour** et « Modifier les dates » : un point sous le jour dans le calendrier, et un rappel sous les dates choisies.
- Toucher une soirée l'ouvre dans Douze points (nouvel onglet).
- « Dorment à la maison » se fonde sur la fiche carnet de l'invité, jamais sur son prénom : un invité tapé à la main dans Douze points ou dans Registre n'y figure pas.
- Une soirée supprimée ou déplacée dans Douze points l'est ici en une minute. Une soirée test ou sans date n'apparaît jamais. Si Douze points ne répond pas, les séjours s'affichent normalement et une ligne le dit.
- Connexion : fiche « Douze points ». Demande Douze points 1.57.0. Variable facultative `REGISTRE_DOUZE_POINTS_URL` (sinon l'annuaire de l'Anneau) : rien à changer dans la stack.
- Jamais essayé sur la vraie installation.

## 0.14.0 — 22 décembre 2026 (rattrapage du socle 0.18.1)
- Socle 0.18.1 recopié (`maison.py`, `journal.py`, les trois fichiers de `lib/services/`, `ui/button`, `BoutonMaintenu`, `Journal`, `Repliable`, `Rail`) ; aucune adaptation propre n'existait dans ces fichiers. 
- Boutons à bascule à la règle commune ; les jours du calendrier, les séjours proposés pour un mot et les tuiles d'À traiter gardent leur style (`data-selection="propre"`).
- Journal : annuler la première saisie d'un réglage (nom de la maison, phrases) l'efface, « Annuler » devient un appui maintenu.
- Copie de nuit : l'heure vient du socle (`maison.heure_copie`), 02:45 au lieu de 02:40.
- Fiches « Foyer » de carnet : quand carnet dit que la fiche est un foyer (3.27.1), l'alimentation se lit sans champ d'ajout ni bouton de retrait, avec « Cette fiche est un foyer : modifie l'alimentation de chaque personne dans carnet. »
- Copie de nuit : le Journal (`journal.db`) est copié avec la base.
- Journal : annuler une ligne qui a changé depuis l'affichage est refusé (409, « Cette ligne a changé, recharge le Journal. »).
- Connexion : en lecture seule, la fiche d'un service à geste dit « Lecture seule : ce geste est coupé. » au lieu d'un bouton grisé.
- Jamais essayé sur la vraie installation.

## 0.13.1 — 20 décembre 2026 (un lien n'a plus de pourtour)
- Bouton du socle 0.17.3 recopié : `Button variant="link"` n'a plus le pourtour couleur de l'appli, qui entourait le texte au ras et le laissait déborder (vu par le propriétaire dans Douze points le 20/12/2026).
- Jamais essayé sur la vraie installation.

## 0.13.0 — 20 décembre 2026 (charte commune 0.17.0, socle 0.17.1)

Décision du propriétaire du 20/12/2026 : toutes les applis passent à la charte commune, une par lot. Registre reprend celle du pilote (Projectionniste 0.7.1) et de Gazette 0.37.0, garde son vert sauge (`#9dc3a7`) et son icône, et traite les remarques faites sur l'écran de Registre le 20/12/2026. **Jamais essayé sur la vraie installation** : essayé avec le faux Home Assistant, de faux abonnés (Gazette, Sillage, carnet) et la maison de démonstration, sur PC et iPhone simulés.

### Interface
- **Menu** : « À traiter » en premier (avec son nombre, le même que celui de l'Anneau), puis Séjours, Chambres, Personnes, puis Connexion et Réglages en dernier. L'icône de l'appli (`/icone.svg`, la même que sa tuile dans l'Anneau) précède son nom en haut du rail ; la version est en bas du rail et ouvre le changelog ; sur iPhone elle est en bas de Réglages. Aucun surtitre. Registre s'ouvre sur **Séjours** (`lib/config.js`, écrit aussi dans `docs/dossier.md`) ; une adresse précise ouvre toujours l'écran demandé.
- **À traiter** : une grille de tuiles à nombre (aucune tuile à 0), une seule liste ouverte dessous ; rien à décider : « Rien à traiter. ». « Annonces en attente de version » n'attend aucune décision : elle quitte l'écran et le compteur, et devient une ligne de l'état dans Réglages. L'Anneau ouvre toujours la tuile visée (`#/a-traiter?tuile=<id>`, ids à tirets).
- **Réglages par blocs** : Chambres, Fin des séjours, Invitation et porte-carte (un seul « Enregistrer », en pourtour seul tant que rien n'a changé), Reprise depuis Home Assistant, puis le commun dans l'ordre : Restaurer les réglages, Journal, État, version et déconnexion. L'hôte ne voit que l'État, la version et la déconnexion. Plus aucun nom de variable, de calendrier ou de chemin, plus d'identifiant brut (« n° 7PZKER ») à l'écran.
- **Journal commun** (voir Serveur) : l'ancien bloc « Écritures chez les services » est remplacé par le Journal du socle : phrases françaises, nom affiché (« Maître », « Hôte » et non « maitre »), séjour reconnu par sa chambre et ses dates, « Annuler » seulement si rien n'a changé depuis, détail replié. L'historique d'UN séjour, dans sa fiche, s'appelle « Historique du séjour » : plus aucun autre écran ne s'appelle « Journal ».
- **Dates communes** (`lib/dates.ts`) : « 10 déc. 2026 » partout (plus de « 10/12/26 », de « 2026-11-20 », de « 12 déc., 17:22 »). Les durées se comptent en **nuits** : arrivée et départ sont tous deux des jours du séjour, donc du 10 au 11, c'est 1 nuit (l'ancien « 2 j » comptait les jours). Les dates du calendrier d'un séjour repris à corriger passent par le même calendrier que partout (plus de champ date du navigateur).
- **Chambres** : plus de liste repliable pour un seul séjour (l'en-tête et la flèche n'existent qu'au-delà de 5 éléments, règle du socle 0.17.1), plus de titre « Séjours de la chambre » répété dans chaque carte, plus de « · » isolé pour un lit libre.
- **Photos d'un séjour** : un clic sur une photo (fiche du séjour › Souvenirs, fiche d'une personne) ouvre **cette photo dans Immich**, dans un nouvel onglet. Le lien « Ouvrir la page Sillage » reste à part.
- **Boutons du socle**, par famille : plus aucun `<button>` écrit à la main (onglets, calendrier, alimentation, livre d'or, fiche) ; toute suppression ou clôture d'un coup passe par `BoutonMaintenu` (appui maintenu à la souris, « Valider » au toucher) : retirer un aliment, supprimer un mot du livre d'or, annuler un séjour, « n'a pas eu lieu », terminer tous les séjours. Plus de panneau ni de case de confirmation pour ces gestes. Restent en deux temps, volontairement : « Lancer la reprise des séjours » (« Oui, copies faites » puis « Laisser », car elle demande d'avoir fait les copies à la main), « Restaurer » les réglages (liste des différences, puis « Confirmer » ou « Annuler »), et les « Laisser » des formulaires de la fiche, qui ne suppriment rien. Tailles de texte de l'échelle commune, `--app-texte` / `--app-contraste` (vert sauge sur carte : plus de 4,5:1), rouge et orange réservés (orange : « Renvoyer »).
- Variables du milieu de l'écran : un message du carnet qui nommait une variable de sa stack (« CARNET_LECTURE_SEULE ») dit maintenant « un réglage de sa stack ».

### Serveur
- **Socle 0.17.1** (`tools/diffuser_maison.py --journal`) : `maison.py`, `journal.py` (Journal commun signé, base `journal.db` du dossier de données), fiches de Connexion et `AllerALaTuile`.
- **Journal commun** : `GET /api/journal` et l'annulation (maître seulement). Chaque geste qui écrit chez un service (Home Assistant, Gazette, Sillage, carnet, livre d'or, alimentation) ou qui change un réglage ou un état y laisse une phrase. Annulables « seulement si inchangé » : un réglage, une restauration de réglages, la marque « test » d'un séjour, un invité gardé en nom libre, un évènement écarté, un jeton rattaché ou supprimé, un évènement corrigé à la main. Les annulations qui touchent un autre service sont refusées en lecture seule (avec une phrase) ; celle d'un réglage reste permise (interne à l'appli).
- **Reprise sans perte de l'ancien historique** (`journal_ecritures`) : en tâche de fond, par lots, une clé par ligne (numéro et empreinte), jamais de marque globale ; « (maitre) » devient le nom affiché, le numéro de séjour devient chambre et dates, le texte technique d'avant est gardé dans le détail. La table n'est plus écrite, seulement lue.
- **`GET /api/etat`** (dossier de données, lecture seule, annonces en attente de version) ; **`GET /api/changelog`** (les 10 dernières versions, `CHANGELOG.md` embarqué par le Dockerfile). **Essai d'écriture** du dossier de données au démarrage puis chaque heure : un refus devient la tuile « Dossier de données » de « À traiter » et met la tâche en erreur dans `/health`.
- **`GET /api/reglages` / `PUT /api/reglages`** au socle (noms lisibles, erreur par champ) ; `GET/POST /api/restaurer` (sauvegarde du jour gardée par l'Anneau) ; `GET /externe/sauvegarde`.
- **Même origine** exigée sur toute écriture de `/api/` (sauf `/api/connexion`) et sur les écritures des fiches de Connexion : un autre site ne peut plus déclencher un geste avec la session de l'hôte.
- **Secrets** (§ 3.9) : aucun réglage n'est secret ; aucune valeur secrète n'est rendue par une route GET (test sur toutes les routes). Une seule exception, voulue : le texte d'invitation d'un séjour contient le mot de passe du wifi, car l'hôte le partage aux invités.
- **`GET /api/photos/<photo>/immich`** : redirige vers la photo dans Immich. Registre n'a aucune variable d'Immich : l'adresse vient de l'annuaire de l'Anneau (tuile « Immich », adresse privée si la page vient du réseau privé), comme celle de la page Sillage. Adresse inconnue : 404 avec une phrase, jamais une adresse devinée. L'adresse ne figure dans aucune réponse JSON.
- **À traiter** : « Annonces en attente de version » ne compte plus dans le badge ni dans `/health` ; le nombre « à traiter » de `/ha/etat` ne compte donc plus « version » et compte « donnees » (le dossier de données qui refuse l'écriture) — à reporter dans la note Home Assistant du coffre ; la lecture de l'Anneau (`/api/maison/a-traiter`) écarte aussi les tuiles hors badge (« version », « mots »), pour le même total que `/health` et `/ha/etat` ; « Supprimé dans Home Assistant » est refusé en lecture seule (comme son annulation au Journal) ; les annonces non reçues et les jetons à supprimer disent de quel séjour il s'agit (chambre et dates).
- **Copie de nuit** : `journal.db` (le Journal commun) est copié avec `registre.db` ; la reprise de l'ancien historique reconnaît aussi « par maitre » / « par hote » en fin de texte ; la fiche d'une personne compte des **nuits** (case « Nuits », départ moins arrivée) ; `tools/controle_boutons.py` n'autorise que `ui/button/` du socle (exceptions éventuelles : `tools/boutons_nus_permis.txt`, aucune) ; un seul bouton plein par bloc (contour sur les lignes d'À traiter, « Enregistrer » de la fiche en pourtour seul tant que rien n'a changé).
- CI : contrôle des boutons (`tools/controle_boutons.py`) et pyflakes sur `app/` en plus des tests.

### Tests
- 17 tests de serveur dans `tests/test_charte.py` (Journal, reprise de l'ancien historique (dont « par maitre »), copie de nuit, jeton supprimé en lecture seule, état, changelog, Dockerfile, tuile du dossier de données, même origine, Immich, secrets) et 14 tests d'écran PC et iPhone dans `tests/test_ecran_charte.py` (menu, rail, version et changelog, ouverture sur Séjours, tuiles, Réglages par blocs avec un seul « Enregistrer » et annulation au Journal, dates et nuits, photos vers Immich, geste tactile en deux temps, contraste) ; les anciens tests d'écran suivent la nouvelle interface (tuiles, appui maintenu, calendrier).

### Laissé pour une prochaine version
- **« Reprise depuis Home Assistant »** reste dans Réglages (action, pas un réglage) : la fiche Home Assistant de Connexion est un composant commun du socle, sans emplacement pour une action propre à l'appli ; à demander au socle.
- **« L'IA du PC »** pour proposer les phrases du porte-carte et le message d'invitation (demande du propriétaire du 20/12/2026) : c'est une évolution à part (nouvelle fiche « IA du PC » dans Connexion, appel direct à l'IA du PC, une dépendance de plus). À cadrer ; rien n'est remplacé sans le choix du propriétaire, le wifi et le jeton ne partiraient jamais à l'IA (balises seulement).

## 0.12.0 — 19 décembre 2026 (listes repliables)
Choix du propriétaire (19/12/2026) : toute liste vit dans un bloc qu'on peut replier pour moins faire défiler ; ouverte au départ jusqu'à 5 éléments, repliée au-delà ; aucune mémoire de l'état (un rechargement repart de l'état de départ). Composant `Repliable` du socle 0.15.0 (`frontend/src/lib/components/Repliable.svelte`, copié tel quel).
- **Listes passées dans `Repliable`** : Séjours › Séjours en cours et à venir ; Chambres › Séjours de la chambre (une liste par chambre) ; Fiche du séjour › Invités du séjour, › Jetons d'accès, › Journaux, › Prévenus, › Journal du séjour ; Souvenirs › Mots du livre d'or, › Journaux du séjour ; fiche Personne › Journaux parus, › séjours à venir et séjours passés (reprise) ; Réglages › Écritures.
- **Laissées telles quelles** : navigation et onglets, grille de tuiles de À traiter, listes principales d'un écran (Séjours passés, résultats de la recherche d'un invité, Personnes, tableau des chambres hors lignes), grille de photos, pastilles d'alimentation (jamais repliées : allergies visibles), listes déjà dans un bloc dédié du guide d'un service, champs de saisie des invités.
- Les titres de liste qui doublaient l'en-tête du bloc restent dans la page, masqués à l'œil (`sr-only`).
- Tests : `tests/test_listes_repliables.py` (écran PC et iPhone : six séjours à venir, liste repliée au départ, s'ouvre au clic, se referme, rechargement : repliée de nouveau ; ouvertes jusqu'à 5) ; `test_deux_invites_sur_une_page` ouvre la liste avant de la lire.
- **Jamais essayé sur la vraie installation** : l'affichage sur PC et iPhone réels.

## 0.11.0 — 17 décembre 2026 (fiche Personne : séjours, livre d'or et photos de tous ses séjours)

Demande du propriétaire du 17/12/2026 : en ouvrant une personne, retrouver tous ses séjours avec leur livre d'or et leurs photos. Choix : une carte par séjour ; résumé (nombres, premier et dernier séjour) ; tous les mots du séjour, lecture seule ; 6 photos par séjour. **Jamais essayé sur la vraie installation** : essayé avec les faux carnet et Sillage des tests.

- **`GET /api/annuaire/souvenirs?cle=…`** (session, maître ou hôte, lecture seule) : pour chaque séjour commencé de la personne, tous les mots du livre d'or du séjour (même ceux d'autres signataires) et ses 6 premières photos (`photos_total`, `photos_plus` quand Sillage en a rendu 24) ; résumé `sejours`, `jours`, `mots`, `photos`, `premier`, `dernier`, `prochain` (les séjours test ne comptent pas, mais restent affichés barrés). Réutilise les lectures des Souvenirs (même cache de 10 minutes, `?rafraichir=true` relit tout).
- **Au plus 4 séjours lus en même temps** ; **coupe-circuit** : si carnet (ou Sillage) est en panne sur tout un lot, il n'est plus appelé pour le reste de la fiche (dernière lecture connue servie, message `carnet_erreur` / `sillage_erreur`). « Je n'ai pas ce séjour » (404) n'est pas une panne.
- **Écran** (`lib/components/ReprisePersonne.svelte`, remplace la liste des séjours de `Personne.svelte`) : quatre nombres, dates du premier, du dernier et du prochain séjour, puis En cours / À venir (simple ligne) / Passés, une carte par séjour avec les mots (signataires et date) et une bande de 6 vignettes ; « Voir les autres photos » ouvre la fiche du séjour sur l'onglet Souvenirs (`#/sejour/<id>?onglet=souvenirs`, lu par `Fiche.svelte`). Aucun geste de rangement ici.
- **Tests** : `tests/test_souvenirs_personne.py` (résumé, 6 photos sur 9, 24+, séjour test, nom libre, coupe-circuit, lecture seule) ; écran PC et iPhone dans `test_personnes_et_corriger_le_prochain_journal` (mots, 6 vignettes chargées, pas de bouton « Ranger »).

## 0.10.0 — 13 décembre 2026 (frise : une semaine à la fois)

Demande du propriétaire du 13/12/2026 : avec quatre semaines affichées, les derniers jours étaient cachés à droite. **Jamais essayé sur la vraie installation.**

- La frise des séjours montre **deux semaines, du lundi au dimanche** ; les colonnes s'élargissent pour remplir la largeur (plus de défilement sur PC ; sur iPhone, colonnes étroites, défilement dans son cadre seulement si l'écran est plus étroit qu'un iPhone).
- Boutons « ‹ Semaine » et « Semaine › » : un pas de 7 jours (au lieu de 28). « Aujourd'hui » revient au lundi de la semaine en cours.
- Bandes placées en pourcentage de la ligne (`format.js` : `lundi()`), plus en largeur fixe de colonne.
- Tests : `test_frise_deux_semaines_du_lundi` (14 jours, lundi → dimanche, aucun défilement, pas d'une semaine, retour à aujourd'hui), `test_passes_recherche_et_frise_qui_recule` recule de 9 semaines.

## 0.9.0 — 13 décembre 2026 (contrat 4 : nombres « À traiter » lus par l'Anneau ; maison.py 0.12.0)

Choix du propriétaire du 13/12/2026 : l'icône « À traiter » de l'Anneau reprend chaque tuile « À traiter » de chaque appli ; un toucher ouvre Registre sur cette tuile. **Jamais essayé sur la vraie installation** : essayé avec les faux services des tests.

- **`GET /api/maison/a-traiter`** (monté par `maison.py` 0.12.0, session ou `ANNEAU_CLE`, jamais le jeton commun) : même calcul que l'écran (`_a_traiter`, complet), sans second calcul. Tuiles publiées : « Chambres à régler » (`chambres`), « Annonces non reçues » (`annonces`), « Jetons à supprimer » (`jetons`), « Évènements à vérifier » (`evenements`), « Jetons à rattacher » (`jetons-rattacher`), « Évènement HA à corriger à la main » (`ha-a-corriger`), « Invités à rattacher » (`rattacher`), « Mots sans séjour » (`mots`). Pas « Annonces en attente de version » : c'est une information, rien à décider.
- **Après chaque geste d'écriture réussi** (POST, PUT, PATCH, DELETE hors `/api/maison/`), le calcul gardé 60 s est oublié (`A_TRAITER.oublier()`, un seul endroit : middleware).
- **Écran** : chaque tuile porte `id` (les `_` deviennent `-`), `AllerALaTuile` défile jusqu'à elle ; le routeur ignore ce qui suit « ? » (`#/a-traiter?tuile=mots`).
- **Tests** : `tests/test_a_traiter_anneau.py` (accès, ids et nombres égaux à l'écran, geste puis relecture, chambres) ; écran PC et iPhone `test_a_traiter_ouvert_sur_une_tuile_par_l_anneau`.

## 0.8.0 — 12 décembre 2026 (ranger le livre d'or depuis Registre)

Dossier « Ranger le livre d'or » et son annexe d'arbitrages (12/12/2026) ; contrat de carnet 3.14.0. **Mise en service : carnet 3.14.0 d'abord, Registre 0.8.0 ensuite.** **Jamais essayé sur la vraie installation** : essayé avec un faux carnet qui simule le contrat (`tests/faux_carnet.py`).

- **Le livre d'or reste chez carnet.** Registre relaie (`app/carnet.py` : `capacites`, `mot_rattacher`, `mot_retour_automatique`, `mot_changer_signataire`, `mot_supprimer`) et ne garde rien ; une erreur de carnet (404, 409, 422, panne) est affichée telle quelle.
- **Capacité `livre-or-rangement`** lue dans le `/health` de carnet (gardée une minute). Absente, ou Registre/carnet en lecture seule : tuile et menus en lecture seule avec un message clair ; les routes d'écriture répondent 409 (502 si carnet est muet).
- **Mot = groupe** (`cle`, `cles`, `signataires`, `place`, `motif`) : affiché une fois, rattaché, déplacé, détaché ou supprimé en entier ; `cles_attendues` envoyées (409 si le mot a changé : l'écran relit). Les anciens champs de carnet (`id`, `signataire`, `personne_id`) sont ignorés.
- **Routes** `/api/livre-or/…` : `PUT {cle}/sejour` (rattacher, déplacer, détacher avec `sejour_id: null`), `DELETE {cle}/sejour?auteur=…` (retour à l'automatique), `PUT {cle}/signataire` (`ancienne_cle` : chaque signataire porte sa `cle`, un signataire sans fiche se change aussi), `DELETE {cle}` (**maître seulement**, 403 pour l'hôte, le bouton n'existe pas pour lui ; le 404 de carnet « mot inconnu » = déjà supprimé = réussi, tout autre 404 est une erreur ; la suppression envoie `?cles=<groupe affiché>&auteur=maitre`, 409 = le mot a changé, l'écran relit), `GET propositions`. Journal des écritures (jamais le texte du mot ni un nom) ; après chaque geste, caches oubliés : livre d'or de tous les séjours, mots sans séjour, prochain journal et journaux des personnes.
- **Propositions de séjours** (`app/livre_or.py`) : seulement les séjours que carnet a accusés (table `envois`), jamais un annulé ; d'abord ceux où un signataire est invité (`personne_id`, repli sur le nom), puis la même chambre aux dates les plus proches ; recherche par nom ou date (`12/08/2026`, `08/2026`, `2026-08-12`, `12/08`). Un séjour non accusé ou annulé est aussi refusé en écriture (422).
- **Écrans** : tuile « Mots sans séjour » active (Ranger : Rattacher à un séjour, Changer le signataire, Laisser hors séjour, Supprimer [maître] avec « Supprimer ce mot du livre d'or ? » et message de carnet relayé ; motif « séjour annulé ») ; Souvenirs › Livre d'or (« automatique » / « placé à la main » ; Déplacer, Détacher, Rendre au rangement automatique, Changer le signataire, Supprimer [maître]). Composant `MotLivreOr.svelte`. La tuile est « hors badge » (elle ne compte pas dans le nombre à traiter, qui n'appelle jamais carnet).
- **Tests** : `tests/test_livre_or.py` (droits hôte/maître, suppression maître seul, lecture seule, capacité absente, 404 d'un DELETE réussi, 409/422 affichés, cache vidé, propositions limitées aux séjours accusés, vrai client HTTP) ; écrans PC et iPhone (tuile, Souvenirs, hôte, lecture seule) ; démo : mots inventés dont un à deux signataires et un sur séjour annulé.

## 0.7.1 — 12 décembre 2026 (« Corriger » un séjour repris)

Décision du propriétaire du 12/12/2026. **Jamais essayé sur la vraie installation** : essayé avec le faux HA et de faux abonnés.

- **Geste « Corriger »** sur un séjour **repris** seulement (`repris = 1`, maître ou hôte ; refusé en lecture seule, 409 ; refusé 409 sur un vrai séjour). Bouton « Corriger » dans la fiche (onglet Séjour), boîte à deux actions avec aperçu avant / après :
  - **Corriger les dates** (arrivée, départ inclus) : contrôle d'occupation de la reprise (compte aussi les séjours terminés, jamais le séjour lui-même) ; chevauchement refusé avec un message ; le départ doit rester avant aujourd'hui ; l'aperçu (`apercu: true`) ne fait que lire, permis même en lecture seule ; version + 1, ligne d'historique `dates_corrigees`, annonce à Gazette, Sillage, carnet (le drapeau `repris` reste).
  - **N'a pas eu lieu** : état `annule`, motif facultatif (200 signes, dans l'historique), annonce.
  - **Exception écrite à la règle « un séjour fini ne se rouvre jamais »** : seulement pour un séjour repris ; l'état reste `termine` pour une correction de dates.
- **L'évènement de HA d'origine suit** (décision B) : dates mises à jour, ou évènement supprimé pour « N'a pas eu lieu » ; titre, description et lieu gardés ; évènement déjà disparu : pas recréé. Une **série répétée** (ou un évènement à heure donnée) n'est jamais touchée : tuile « Évènement HA à corriger à la main » (bouton « Corrigé à la main », table `evenements_ha_a_corriger`, migration 4). Un séjour repris n'est annoncé au calendrier que pour ces deux gestes, jamais aux jetons.
- **Correction d'un test d'écran instable** (`test_fiche_test_et_rattachement_sur_un_sejour_termine`, rouge sur le contrôle « Image Docker » de e3fcbe7, Locator.wait_for 30 s) : cause racine = course dans `ChoixPersonne` : la liste de carnet arrive après coup, et un nom tapé avant sa réception restait « Nom libre » pour toujours (le test tape tout de suite après « Relier à carnet »). Le composant relie maintenant le nom dès que la liste arrive. Test déterministe `test_rattacher_tape_avant_la_fin_de_la_lecture_de_carnet` (réponse retenue jusqu'après la frappe : échoue sans le correctif, passe avec). Ni délai allongé ni nouvel essai.
- **Tests** : `tests/test_correction.py` (API, faux HA, lecture seule, hôte, série, évènement horaire, évènement disparu) ; écrans PC (dates, chevauchement) et iPhone (« N'a pas eu lieu ») ; démo : deux séjours repris à corriger.

## 0.7.0 — 12 décembre 2026 (séjours passés, chambres, personnes, souvenirs)

Dossier « Séjours passés, chambres et personnes » v0.2 et contrat d'échange avec Gazette 0.34.0, Sillage 0.29.0 et carnet 3.13.0 (livrés ensemble ; Registre en dernier). **Jamais essayé sur la vraie installation** : tout a été essayé avec de faux services écrits d'après le contrat.

- **Reprise de tous les séjours depuis les calendriers de HA** (`app/reprise.py`, Réglages, maître, lancée à la main, refusée en lecture seule) : journée entière = séjour ; à heure donnée, répété, titre vide, plus de 4 noms, dates illisibles, sans identifiant ou marqueur d'un séjour inconnu = tuile « Évènements à vérifier » (bouton « Écarter », jamais de séjour automatique). Suffixe « (dates) » retiré des noms ; deux évènements de même chambre et mêmes dates tombent sur le lit 1 puis le lit 2 (`lit_libre_reprise`, contrôle propre à la reprise qui compte aussi les séjours terminés) ; aucun lit libre : chevauchement signalé, jamais fusionné. Clé unique (`ha_calendrier`, `ha_uid`, `ha_debut`) : relancer, même après un plantage, ne crée jamais de doublon. Marqueur `registre:<id>` par `ha.poser_marqueur` (titre gardé, une ligne ajoutée, type de date inchangé, série répétée jamais touchée ; un échec n'arrête rien). Invités reliés à carnet seulement si le nom est sûr (un seul nom identique, accents et casse à part), sinon tuile « Invités à rattacher » et geste `rattacher_invite` (personne_id seul, version + 1, permis sur un séjour terminé).
- **Boucle pompier (revue d'Ultron, décisions du propriétaire du 12/12/2026)** :
  - **A** : seuls les séjours dont l'arrivée ET le départ sont passés sont « repris » (terminés, annoncés à Gazette, Sillage, carnet). Un évènement en cours ou à venir devient un **séjour normal** (`repris = 0`), annoncé à tous ; l'évènement d'origine est rattaché (clé + marqueur) et **réutilisé** par l'abonné calendrier, jamais recopié. Jetons : avec le jeton administrateur, Registre cherche le jeton déjà présent pour la chambre et ces dates (`ha.jeton_de_chambre`) et l'adopte, sinon en crée un ; sans jeton administrateur il n'en crée aucun et la tuile « Jetons à rattacher » (bouton « Rattaché à la main ») le dit.
  - **B** : déplacer ou annuler dans Registre un séjour issu d'un évènement de HA met à jour (dates) ou supprime l'évènement d'origine par son uid, en gardant titre, description et lieu ; une série répétée n'est jamais touchée ; évènement disparu : recréé une fois.
  - **C** : copie cohérente de `registre.db` (API de sauvegarde SQLite) dans un fichier horodaté `registre-avant-reprise-….db` du dossier de données, juste avant la reprise ; copie ratée = reprise refusée (409).
  - Clé unique (calendrier, uid) pour un évènement non répété (le début ne sert qu'à une occurrence de série) ; un séjour de mêmes chambre et dates qui partage un invité (nom normalisé ou personne) envoie l'évènement dans « à vérifier » (jamais un doublon sur le lit 2) ; `calendar/event/update` recopie le lieu ; marqueur aussi sur les séjours à venir rattachés ; échec de `/health` d'un abonné gardé 60 s ; lecture seule vérifiée avant chaque évènement et chaque marqueur (arrêt net) ; cache des lectures purgé à chaque écriture (la page Sillage est relue au besoin) ; « Garder en nom libre » dans « Invités à rattacher » (colonne `invites.libre`).
- **Base** : migration 3 (colonnes `repris`, `test`, clé de l'évènement d'origine, table `evenements_a_verifier`), recopiées dans `annonce()`.
- **Annonces** : un séjour repris (passé) n'est jamais annoncé au calendrier ni aux jetons ; une annonce `repris` ou `test` ne part qu'à un abonné dont `/health` annonce `["repris", "test"]` (sinon « en attente de version », une seule tuile avec le nombre, sans alerte) ; la file passe d'abord les séjours non repris, les repris partent par lots de 30 par tour ; Sillage : le `chemin` d'un séjour repris ou test est ignoré. `habitue()` ne compte ni repris ni test.
- **Geste « Marquer comme test »** (et son inverse) sur tout séjour, terminé compris : version + 1, annonce ; séjours test barrés partout.
- **Écrans** : Séjours (onglet Passés, filtres chambre et année, recherche par invité, frise qui recule de 4 semaines, terminés grisés) ; Chambres (un bloc par chambre, une ligne par séjour, lits regroupés, À venir / Passés) ; Personnes (liste, recherche, fiche : séjours, prochain journal lu chez Gazette avec « Corriger » Gazette ou Récidive 2 à 99 ou retrait, journaux parus en PDF relayés, alimentation lue chez carnet sans plaisirs ni note) ; fiche d'un séjour : onglets Séjour et Souvenirs (livre d'or de carnet, photos de Sillage relayées par Registre avec cache, page Sillage par redirection, journaux du séjour), « Relier à carnet » ; À traiter : 4 nouvelles tuiles dont « Mots sans séjour » (lecture seule, hors badge) ; Connexion : voyants Sillage (photos) et carnet (livre d'or) ; Réglages : lancement de la reprise.
- **Lectures à la demande** (`app/lectures.py`) : cache de 10 min, bouton Rafraîchir, une source en panne n'éteint que son bloc ; miniatures relayées avec le type d'image d'origine (liste blanche), jamais d'adresse de Sillage ou d'Immich ni de jeton dans le navigateur.
- **Lecture seule** : reprise, test, rattachement, correction du numéro et « Écarter » refusés (409) ; preuve par test (aucune ligne, aucun appel, aucune écriture).
- **Tests** : faux HA (évènements d'avant Registre), faux Gazette, faux Sillage, faux carnet (livre d'or), démo mise à jour (séjours passés repris, chambre à deux lits, personne avec prochain journal) ; tests d'écran PC et iPhone.

## 0.6.2 — 12 décembre 2026 (une action dans la liste vide)
- **Séjours** (audit « 20 signes » du 12/12/2026) : « Aucun séjour prévu. « Nouveau séjour » pour en noter un. » devient l'état vide du socle 0.13.0 (`lib/components/Vide.svelte`) : « Personne n'est attendu pour l'instant. » et le bouton « Noter un séjour » sur place. Test d'écran `test_aucun_sejour_une_action_sur_place`. **Jamais essayé sur la vraie installation.**

## 0.6.1 — 12 décembre 2026 (icônes de l'écran d'accueil)
- **Audit « 20 signes » du 12/12/2026** : `icone-180.png` et `icone-512.png` étaient octet pour octet celles du socle ; l'écran d'accueil de l'iPhone montrait donc l'icône du socle. Refaites depuis `icone.svg` (bandes de séjour vertes). Test `tests/test_icones.py`. **Jamais essayé sur la vraie installation** (ajouter de nouveau Registre à l'écran d'accueil pour voir la nouvelle icône : iOS garde l'ancienne).

## 0.6.0 — 12 décembre 2026

Dates en deux clics et deuxième invité sur la même page (demandes du propriétaire). **Jamais essayé sur la vraie installation.**

- **Calendrier des dates** (`Calendrier.svelte`, `occupation.js`) : on ouvre le champ Arrivée, on clique le jour
  d'arrivée puis le dernier jour, le calendrier se referme ; un clic avant l'arrivée la recommence. Deux mois sur un
  cadre large, un sur iPhone. Jours barrés : tous les lits de la chambre sont pris ; après l'arrivée, les derniers
  jours impossibles (aucun lit libre sur toute la période, même règle que le serveur) sont grisés. Le serveur
  revérifie toujours à l'enregistrement.
- **Nouveau séjour sur une seule page** : l'étape 2 disparaît. « + Ajouter un invité » (chambre de 2 lits ou plus),
  mêmes dates par défaut, case « À d'autres dates » avec son propre calendrier (le premier invité y compte déjà comme
  posé sur le premier lit libre). Plus de dates proposées d'office : « Choisir ».
- **Fiche › Modifier les dates** : le même calendrier, limité au lit du séjour (lui-même exclu) ; séjour commencé :
  seul le dernier jour se clique.
- Tests d'écran : parcours au calendrier, jours complets barrés (PC et iPhone), deux invités, dates de la fiche.

## 0.5.0 — 11 décembre 2026

Tranche invitation et porte-carte. **Jamais essayé sur la vraie installation.**

- **Invitation** : modèle commun dans Réglages (nom de la maison, message, balises `{prenoms} {maison} {chambre}
  {dates} {lien_acces} {wifi_ssid} {wifi_mdp}`) ; dans la fiche, l'invitation prête (« Partager l'invitation » :
  partage du téléphone ou copie) et ce qui manque encore (jeton pas créé, wifi pas réglé…). Pour Home Assistant,
  `/ha/etat` donne l'invitation de chaque chambre avec les balises du wifi laissées telles quelles (HA les remplit).
- **Lien d'accès** : `REGISTRE_LIEN_INVITE_BASE` + `/guest-mode/login?token=` + uid du jeton actif du séjour.
- **Wifi** connu par la stack (`REGISTRE_WIFI_SSID`, `REGISTRE_WIFI_MDP`, `REGISTRE_WIFI_SECURITE`), choix du propriétaire
  du 11/12/2026 (l'avenant du 09/12 le laissait à HA).
- **Porte-carte** : chevalet de chevet (A6 plié) sur une feuille A4 par séjour, face noire et or (maison, prénoms,
  chambre, dates, QR d'accès), face ivoire retournée pour le pli (QR du wifi, réseau, mot de passe, phrase de la
  chambre réglée dans Réglages), repères de coupe et pli. `reportlab` et `segno` ajoutés.

## 0.4.0 — 11 décembre 2026

Tranche Gazette et Sillage (avec Gazette 0.33, Sillage 0.28, carnet 3.11). **Jamais essayé sur la vraie installation.**

- Chaque annonce porte la personne d'Immich de chaque invité (lue chez carnet) : Sillage retrouve les invités sans
  passer par le nom.
- **Sillage** : son accusé porte le chemin de la page d'invitation de la chambre ; Registre le garde (table
  `pages_sillage`, migration 2), le donne à Home Assistant (`/ha/etat`, `sillage` par chambre) et le montre dans la
  fiche (lien vers la page, adresse lue dans l'annuaire de l'Anneau).
- **Gazette** : bloc « Gazette et Sillage » de la fiche : le journal de chaque invité (La Gazette ou La Récidive n°…,
  son état) lu chez Gazette, et « Ouvrir le PDF » quand il est approuvé, relayé par Registre (aucune copie gardée) ;
  permis au compte hôte.

## 0.3.0 — 11 décembre 2026

Tranche carnet (demande carnet 3.10 ou plus récent). **Jamais essayé sur la vraie installation.**

- **Nouveau séjour** et **Modifier les invités** : chaque invité se choisit dans la liste des personnes de carnet
  pendant la frappe (`personne_id` gardé, « Relié à carnet »), ou reste un nom libre (« allergies non vérifiées »).
  carnet muet : la saisie libre reste possible.
- **Fiche d'un séjour, bloc Invités** : allergies et intolérances (en rouge), aliments non aimés, plaisirs coupables
  et note d'hôte de chaque invité, lus chez carnet. Ajout et retrait écrits directement chez carnet (pas de file, un
  échec s'affiche tout de suite) ; retirer une allergie ou une intolérance demande une confirmation. Permis au compte
  hôte ; refusé en lecture seule.
- **Pour Home Assistant** (`/ha/etat`) : par chambre, `aliments` = allergies, intolérances et non aimés réunis des
  invités affichés, avec `statut` (« connu », « non_verifie » dès qu'un invité n'a pas de fiche ou n'a jamais été
  vérifié, « vide ») et `a_jour` (faux si carnet se tait : dernière valeur connue). **Jamais les plaisirs ni la note
  d'hôte.** Chaque invité porte sa personne d'Immich (`immich_id`).
- carnet lu par ses adresses `/registre/…` au jeton commun (choix du propriétaire du 11/12/2026) ; réponses gardées
  quelques minutes, une minute de pause après une panne pour ne pas ralentir Home Assistant.
- Journal des écritures : « alimentation modifiée par <rôle> », jamais le contenu ni le nom.

## 0.2.0 — 11 décembre 2026

Client de Home Assistant recalé sur la sonde lancée contre le vrai HA (2026.12.2). **Jamais essayé sur la vraie
installation** (seule la sonde l'a été).

- Jetons d'invité créés avec un `custom_token` choisi par Registre (`registre-<id>-<arrivée>-<départ>`), gardé tel
  quel par HA comme uid : plus de relecture de l'attribut `tokens` (incomplet pour un utilisateur non administrateur).
  Réponse perdue : le nouvel essai reçoit HTTP 400 (custom_token déjà pris) et adopte le jeton, jamais de doublon.
- Utilisateur inconnu de HA (`username` = nom affiché) : refus net, demande retirée, annonce gardée.
- Nouvelle variable facultative `REGISTRE_HA_TOKEN_ADMIN` (jeton administrateur) : sert seulement à supprimer les
  jetons d'invité (`ha_guest_mode/list_users` puis `ha_guest_mode/delete_token`, refusés au jeton non
  administrateur). Le jeton à supprimer est retiré dans HA juste après la création du nouveau ; jeton déjà absent :
  marqué supprimé. Sans elle : « Jetons à supprimer » dans À traiter, comme avant. Seuls les jetons créés par
  Registre sont touchés.
- `REGISTRE_HA_TOKEN` : jeton de l'utilisateur non administrateur `registre`, suffisant pour les calendriers et la
  création des jetons.
- `ErreurHA.statut` distingue un refus de HA (code HTTP) d'une panne réseau.
- Faux HA des tests calé sur le rapport de la sonde ; tests du vrai client contre un petit serveur local.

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
