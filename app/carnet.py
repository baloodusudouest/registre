"""Client de carnet : personnes proposées dans « Nouveau séjour » et alimentation des invités (carnet ≥ 3.10).

Adresses de carnet ouvertes par le jeton commun (MAISON_JETON), choix du propriétaire du 11/12/2026 :
- GET  /registre/personnes                → {personnes: [{personne_id, nom, prenom, immich_id}]}
- GET  /registre/aliments?personne_id=…   → {allergies, intolerances, non_aimes, plaisirs, note, aucune, statut, …}
- POST /registre/aliments/modifier        → même réponse ; corps {operation, personne_id, ajouts, retraits, confirme}

Lecture : réponses gardées en mémoire quelques minutes ; carnet muet → la dernière valeur connue reste servie,
marquée « pas à jour », et carnet n'est plus appelé pendant une minute (Home Assistant lit /ha/etat chaque minute).
Écriture : directe, pas de file (dossier § 3.2) ; un échec remonte tout de suite à l'écran.
"""
from __future__ import annotations

import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

LISTES = ("allergies", "intolerances", "non_aimes", "plaisirs")
SANTE = ("allergies", "intolerances")
DUREE_PERSONNES_S = 300
DUREE_ALIMENTS_S = 120
PAUSE_PANNE_S = 60
DELAI_LECTURE_S = 4
DELAI_ECRITURE_S = 10
DELAI_LIRE_LIVRE_S = 8
DUREE_CAPACITES_S = 60
CAPACITE_RANGEMENT = "livre-or-rangement"      # carnet ≥ 3.14.0 : /health l'annonce dans « capacites »


class ErreurCarnet(Exception):
    def __init__(self, message: str, statut: int | None = None):
        super().__init__(message)
        self.statut = statut


class Carnet:
    """Le vrai client. Les tests passent un faux qui a les mêmes méthodes."""

    def __init__(self, adresse, jeton, ouvrir=None, horloge=None):
        self._adresse, self._jeton = adresse, jeton          # fonctions : relues à chaque appel
        self._ouvrir = ouvrir or urllib.request.urlopen
        self._horloge = horloge or time.monotonic
        self._personnes: tuple[float, list[dict]] | None = None
        self._aliments: dict[str, tuple[float, dict]] = {}
        self._panne_jusqu = 0.0
        self._capacites: tuple[float, list[str]] | None = None

    def adresse(self) -> str:
        return (self._adresse() or "").rstrip("/")

    def relie(self) -> bool:
        return bool(self.adresse() and self._jeton())

    # ------------------------------------------------------------------ HTTP
    def _appel(self, methode: str, chemin: str, corps=None, params=None, delai=DELAI_LECTURE_S):
        if not self.relie():
            raise ErreurCarnet("carnet n'est pas relié (adresse ou jeton commun absent).")
        url = self.adresse() + chemin + (("?" + urllib.parse.urlencode(params)) if params else "")
        req = urllib.request.Request(url, method=methode,
                                     data=json.dumps(corps, ensure_ascii=False).encode() if corps is not None else None,
                                     headers={"Authorization": f"Bearer {self._jeton()}",
                                              "Content-Type": "application/json"})
        try:
            with self._ouvrir(req, timeout=delai) as r:       # noqa: S310 — adresse de l'annuaire
                return json.loads(r.read().decode("utf-8", "replace") or "null")
        except urllib.error.HTTPError as exc:
            try:
                detail = json.loads(exc.read().decode() or "{}").get("detail")
            except Exception:                                 # noqa: BLE001 — corps illisible
                detail = None
            raise ErreurCarnet(str(detail or f"carnet a répondu HTTP {exc.code}"), statut=exc.code) from exc
        except OSError as exc:
            self._panne_jusqu = self._horloge() + PAUSE_PANNE_S
            raise ErreurCarnet(f"carnet injoignable ({exc.__class__.__name__})") from exc

    def _en_pause(self) -> bool:
        return self._horloge() < self._panne_jusqu

    # ------------------------------------------------------------------ personnes
    def personnes(self) -> list[dict]:
        maintenant = self._horloge()
        if self._personnes and (maintenant - self._personnes[0] < DUREE_PERSONNES_S or self._en_pause()):
            return self._personnes[1]
        if self._en_pause():
            raise ErreurCarnet("carnet injoignable (nouvel essai dans une minute)")
        rep = self._appel("GET", "/registre/personnes")
        liste = [p for p in (rep or {}).get("personnes") or [] if isinstance(p, dict) and p.get("personne_id")]
        self._personnes = (maintenant, liste)
        return liste

    def personnes_connues(self) -> list[dict]:
        """Dernière liste lue, sans appeler carnet (vide si jamais lue)."""
        return self._personnes[1] if self._personnes else []

    # ------------------------------------------------------------------ alimentation
    def aliments(self, personne_id: str) -> tuple[dict | None, bool]:
        """(fiche d'alimentation, à jour ?). Fiche None : jamais lue et carnet muet (ou personne inconnue)."""
        maintenant = self._horloge()
        garde = self._aliments.get(personne_id)
        if garde and maintenant - garde[0] < DUREE_ALIMENTS_S:
            return garde[1], True
        if self._en_pause():
            return (garde[1], False) if garde else (None, False)
        try:
            rep = self._appel("GET", "/registre/aliments", params={"personne_id": personne_id})
        except ErreurCarnet:
            return (garde[1], False) if garde else (None, False)
        fiche = _fiche(rep)
        self._aliments[personne_id] = (maintenant, fiche)
        return fiche, True

    def modifier(self, personne_id: str, ajouts: dict, retraits: dict, confirme: bool = False) -> dict:
        corps = {"operation": f"registre-{secrets.token_hex(8)}", "personne_id": personne_id,
                 "ajouts": ajouts or {}, "retraits": retraits or {}}
        if confirme:
            corps["confirme"] = True
        rep = self._appel("POST", "/registre/aliments/modifier", corps, delai=DELAI_ECRITURE_S)
        fiche = _fiche(rep)
        self._aliments[personne_id] = (self._horloge(), fiche)
        return fiche

    # ------------------------------------------------------------------ livre d'or (carnet ≥ 3.13, 0.7.0)
    def livre_or(self, sejour_id: str) -> list[dict]:
        """Mots du livre d'or des invités du séjour. Séjour inconnu de carnet (ou annulé) : ErreurCarnet 404."""
        rep = self._appel("GET", f"/registre/sejours/{urllib.parse.quote(sejour_id, safe='')}/livre-or",
                          delai=DELAI_LIRE_LIVRE_S)
        return [m for m in rep or [] if isinstance(m, dict)]

    def livre_or_sans_sejour(self) -> list[dict]:
        """Mots rattachés à aucun séjour connu (`sans_sejour=1` est obligatoire : carnet répond 400 sans)."""
        rep = self._appel("GET", "/registre/livre-or", params={"sans_sejour": 1}, delai=DELAI_LIRE_LIVRE_S)
        return [m for m in rep or [] if isinstance(m, dict)]

    # ------------------------------------------------------------------ rangement du livre d'or (carnet ≥ 3.14.0, 0.8.0)
    # Le livre d'or reste chez carnet : Registre envoie le geste, carnet l'enregistre, rien n'est gardé ici.
    # Un mot est identifié par sa `cle` stable (jamais l'id SQLite). Un refus de carnet remonte tel quel (ErreurCarnet).
    def capacites(self) -> list[str]:
        """Capacités annoncées par le /health de carnet, gardées une minute (une panne remonte)."""
        maintenant = self._horloge()
        if self._capacites and maintenant - self._capacites[0] < DUREE_CAPACITES_S:
            return self._capacites[1]
        rep = self._appel("GET", "/health", delai=DELAI_LECTURE_S)
        brut = rep.get("capacites") if isinstance(rep, dict) else None
        caps = [str(c) for c in brut] if isinstance(brut, list) else []
        self._capacites = (maintenant, caps)
        return caps

    @staticmethod
    def _chemin_mot(cle: str) -> str:
        return "/registre/livre-or/" + urllib.parse.quote(cle, safe="")

    def mot_rattacher(self, cle: str, sejour_id: str | None, auteur: str, cles_attendues: list[str]) -> dict:
        """`sejour_id` None : « hors séjour », choisi à la main. 404 mot inconnu, 422 séjour inconnu, 409 mot changé."""
        rep = self._appel("PUT", self._chemin_mot(cle) + "/sejour",
                          {"sejour_id": sejour_id, "auteur": auteur, "cles_attendues": list(cles_attendues or [])},
                          delai=DELAI_ECRITURE_S)
        return rep if isinstance(rep, dict) else {}

    def mot_retour_automatique(self, cle: str, auteur: str) -> dict:
        rep = self._appel("DELETE", self._chemin_mot(cle) + "/sejour", params={"auteur": auteur},
                          delai=DELAI_ECRITURE_S)
        return rep if isinstance(rep, dict) else {}

    def mot_changer_signataire(self, cle: str, ancienne_cle: str, personne_id: str, auteur: str) -> dict:
        """`ancienne_cle` : la `cle` du signataire à remplacer (chaque signataire porte la sienne), même sans fiche."""
        rep = self._appel("PUT", self._chemin_mot(cle) + "/signataire",
                          {"ancienne_cle": ancienne_cle, "personne_id": personne_id, "auteur": auteur},
                          delai=DELAI_ECRITURE_S)
        return rep if isinstance(rep, dict) else {}

    def mot_supprimer(self, cle: str, cles: list[str], auteur: str) -> dict:
        """{"supprimes": n, "message": …}. `cles` : celles du groupe affiché (409 si le mot a changé). 404 « mot
        inconnu » : déjà supprimé (traité comme réussi par l'appelant) ; tout autre 404 est une erreur."""
        rep = self._appel("DELETE", self._chemin_mot(cle), params={"cles": ",".join(cles or []), "auteur": auteur},
                          delai=DELAI_ECRITURE_S)
        return rep if isinstance(rep, dict) else {}

    # ------------------------------------------------------------------ essai léger (écran Connexion)
    def essai(self) -> tuple[bool, str]:
        try:
            n = len(self._appel("GET", "/registre/personnes").get("personnes") or [])
        except ErreurCarnet as exc:
            return False, str(exc)
        except AttributeError:
            return False, "Réponse inattendue de carnet (version 3.10 ou plus récente ?)."
        return True, f"carnet répond : {n} personne(s) proposée(s)."


def _fiche(rep) -> dict:
    rep = rep if isinstance(rep, dict) else {}
    return {**{k: [str(x) for x in rep.get(k) or []] for k in LISTES}, "note": str(rep.get("note") or ""),
            "aucune": bool(rep.get("aucune")), "statut": str(rep.get("statut") or "inconnu"),
            "verifiee_le": rep.get("verifiee_le"), "foyer": bool(rep.get("foyer"))}   # carnet ≥ 3.27.1


def nettoyer_listes(valeur) -> dict:
    """{liste: [éléments]} limité aux listes connues, éléments non vides, 80 caractères au plus."""
    if not isinstance(valeur, dict):
        return {}
    propre = {}
    for k in LISTES:
        elements = valeur.get(k)
        if isinstance(elements, list):
            vus = [str(x).strip()[:80] for x in elements if str(x).strip()]
            if vus:
                propre[k] = vus
    return propre


def aliments_de_chambre(carnet, invites: list[dict]) -> dict:
    """Ce que Home Assistant voit des invités affichés d'une chambre : allergies, intolérances et non aimés réunis.
    Jamais les plaisirs ni la note d'hôte. Trois états (conseil du 17/11/2026), jamais un vide qui se lit « rien » :
    « connu » (tout le monde lu dans carnet), « non_verifie » (un invité sans fiche carnet ou jamais lu),
    et `a_jour` faux quand une valeur vient d'une lecture ancienne (carnet muet)."""
    sortie = {"allergies": [], "intolerances": [], "non_aimes": [], "statut": "connu", "a_jour": True}
    if not invites:
        sortie["statut"] = "vide"
        return sortie
    for inv in invites:
        pid = inv.get("personne_id") or ""
        if not pid or carnet is None or not carnet.relie():
            sortie["statut"] = "non_verifie"
            continue
        fiche, a_jour = carnet.aliments(pid)
        if fiche is None:
            sortie["statut"] = "non_verifie"
            sortie["a_jour"] = False
            continue
        sortie["a_jour"] = sortie["a_jour"] and a_jour
        if fiche["statut"] == "inconnu":
            sortie["statut"] = "non_verifie"
        for k in ("allergies", "intolerances", "non_aimes"):
            for x in fiche[k]:
                if x.casefold() not in {y.casefold() for y in sortie[k]}:
                    sortie[k].append(x)
    return sortie
