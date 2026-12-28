# Registre : dossier (charte commune 0.17.0)

Registre est le seul maître des séjours de la maison d'hôtes : chambres, lits, dates, invités. Il prévient Home Assistant, Gazette, Sillage et carnet de chaque changement. Le dossier complet de cadrage est dans le coffre « Maison » (note Registre) ; ce fichier ne garde que ce qui regarde l'interface.

## Écran principal

**Séjours.** Registre s'ouvre sur « Séjours » quand l'adresse est vide (frise des deux semaines, liste de ce qui est en cours et à venir). C'est le geste répété : noter un séjour, en ouvrir un, voir qui est là. Le réglage est dans `frontend/src/lib/config.js` (`ECRAN_PRINCIPAL`). Une adresse précise (`#/reglages`, `#/a-traiter?tuile=…`, un lien de l'Anneau) ouvre toujours l'écran demandé.

## Menu (format.md § 1)

1. **À traiter** (avec son nombre, le même que celui de l'Anneau) : ce qui attend une décision. Rien : « Rien à traiter. »
2. **Séjours**, **Chambres**, **Personnes** : le travail.
3. **Connexion** : une fiche par service (Home Assistant, Gazette, Sillage, carnet, photos, livre d'or).
4. **Réglages** : chambres, invitation et porte-carte, reprise depuis Home Assistant, fin des séjours, restaurer, Journal commun, lignes d'état, version et déconnexion. L'hôte ne voit que les lignes d'état, la version et la déconnexion.

Écrans sans entrée de menu : la fiche d'un séjour (`#/sejour/<id>`), le nouveau séjour (`#/nouveau`), la fiche d'une personne (`#/personne/<clé>`).

## Dates et durées

Format commun (`lib/dates.ts`) : « 10 déc. 2026 ». Un séjour se compte en **nuits** : l'arrivée et le départ sont tous deux des jours du séjour, donc du 10 au 11 décembre, c'est 1 nuit.

## Photos

Un clic sur une photo d'un séjour ouvre cette photo dans Immich (nouvel onglet) : `GET /api/photos/<identifiant>/immich` redirige vers l'adresse d'Immich lue dans l'annuaire de l'Anneau (réseau local ou privé selon d'où l'on vient). Sans adresse connue, la route le dit en une phrase.

## Soirées de Douze points (0.15.0)

Pour information seulement : une soirée n'est pas un séjour, ne prend aucun lit et n'est ni gardée ni annoncée. Elle apparaît dans la frise et les listes de Séjours, dans la fiche d'un séjour qui la couvre et dans le calendrier des dates. La toucher l'ouvre dans Douze points (nouvel onglet).

## Hors périmètre de cette version

« L'IA du PC » pour proposer des phrases de porte-carte et un message d'invitation : demande du propriétaire du 20/12/2026, non faite (nouvelle fiche de Connexion, appel direct à l'IA du PC, une dépendance de plus) ; à cadrer comme évolution.
