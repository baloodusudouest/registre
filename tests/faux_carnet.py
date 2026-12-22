"""Faux carnet des tests (et, plus tard, du Bac à sable) : imite les adresses /registre/ de carnet 3.10
(personnes, alimentation, modification par ajouts et retraits, retrait d'allergie seulement avec confirmation) et,
0.8.0, le contrat de carnet 3.14.0 (rangement du livre d'or : capacité « livre-or-rangement », mots en groupes).

Un mot = {"cle", "cles", "message", "signataires": [{"personne_id", "nom"}], "chambre", "le", "place", "motif"}.
`livres_or[sejour_id]` : mots rendus pour ce séjour ; `mots_sans_sejour` : ceux de la tuile ; `hors_sejour` : mots
« laissés hors séjour » à la main (ni dans l'un ni dans l'autre) ; `supprimes` : clés supprimées."""
from __future__ import annotations

from app.carnet import LISTES, SANTE, ErreurCarnet, _fiche


class FauxCarnet:
    def __init__(self, relie: bool = True):
        self._relie = relie
        self.panne = False
        self.gens = {
            "p-alice": {"nom": "Alice Martin", "prenom": "Alice", "immich_id": "im-alice"},
            "p-bruno": {"nom": "Bruno Petit", "prenom": "Bruno", "immich_id": ""},
        }
        self.alim = {"p-alice": {"allergies": ["arachide"], "intolerances": [], "non_aimes": ["céleri"],
                                 "plaisirs": ["chips au vinaigre"], "note": "café serré", "aucune": False}}
        self.foyers: dict[str, list[str]] = {}         # carnet 3.27 : identifiant du foyer → ses membres
        self.appels: list[tuple] = []
        self.livres_or: dict[str, list[dict]] = {}      # 0.7.0 : id de séjour → mots rendus par carnet
        self.mots_sans_sejour: list[dict] = []
        self._dernier: dict[str, dict] = {}
        # 0.8.0 : carnet 3.14.0
        self.capacites_annoncees = ["livre-or-rangement"]
        self.lecture_seule = False                     # carnet en lecture seule : écritures refusées 409
        self.sejours_connus: set[str] | None = None    # None : carnet connaît tous les séjours ; sinon 422 hors liste
        self.sejours_annules: set[str] = set()         # carnet 3.14.0 : un séjour annulé répond 422, comme un inconnu
        self.hors_sejour: list[dict] = []
        self.supprimes: list[str] = []
        self.ecritures: list[tuple] = []
        self.message_suppression = ("Mot supprimé de carnet. Il reste dans todo.livre_or de Home Assistant, "
                                    "mais il ne reviendra pas.")

    def relie(self) -> bool:
        return self._relie

    def _verifier(self, *quoi):
        self.appels.append(quoi)
        if self.panne:
            raise ErreurCarnet("carnet injoignable (faux)")

    def personnes(self):
        self._verifier("personnes")
        return [{"personne_id": k, **v} for k, v in self.gens.items()]

    def personnes_connues(self):
        return [] if self.panne else [{"personne_id": k, **v} for k, v in self.gens.items()]

    def _lire(self, pid):
        if pid in self.foyers:                         # la réunion des membres, marquée « foyer » (carnet 3.27.1)
            parts = [self.alim.get(m) or {} for m in self.foyers[pid]]
            listes = {k: sorted({x for a in parts for x in a.get(k, [])}) for k in LISTES}
            statut = "a_connaitre" if listes["allergies"] or listes["intolerances"] else "inconnu"
            return _fiche({**listes, "statut": statut, "foyer": True})
        a = self.alim.get(pid)
        if a is None:
            return _fiche({"statut": "inconnu"})
        statut = "a_connaitre" if a["allergies"] or a["intolerances"] else ("aucune" if a["aucune"] else "inconnu")
        return _fiche({**a, "statut": statut})

    def aliments(self, pid):
        try:
            self._verifier("aliments", pid)
        except ErreurCarnet:
            return (self._dernier[pid], False) if pid in self._dernier else (None, False)
        if pid not in self.gens and pid not in self.foyers:
            return None, True
        self._dernier[pid] = self._lire(pid)
        return self._dernier[pid], True

    def modifier(self, pid, ajouts, retraits, confirme=False):
        self._verifier("modifier", pid)
        if pid in self.foyers:
            raise ErreurCarnet("Cette fiche est un foyer : modifie l'alimentation de la personne concernée.", statut=409)
        if pid not in self.gens:
            raise ErreurCarnet("Personne inconnue de carnet (identifiant maison).", statut=404)
        if any(retraits.get(k) for k in SANTE) and not confirme:
            raise ErreurCarnet("Retirer une allergie ou une intolérance demande une confirmation (confirme: true).",
                               statut=400)
        a = self.alim.setdefault(pid, {**{k: [] for k in LISTES}, "note": "", "aucune": False})
        for k in LISTES:
            sortis = {x.casefold() for x in retraits.get(k, [])}
            a[k] = [x for x in a[k] if x.casefold() not in sortis]
            a[k] += [x for x in ajouts.get(k, []) if x.casefold() not in {y.casefold() for y in a[k]}]
        self._dernier[pid] = self._lire(pid)
        return self._dernier[pid]

    def livre_or(self, sejour_id):
        self._verifier("livre_or", sejour_id)
        if sejour_id not in self.livres_or:
            raise ErreurCarnet("carnet a répondu HTTP 404", statut=404)
        return list(self.livres_or[sejour_id])

    def livre_or_sans_sejour(self):
        self._verifier("livre_or_sans_sejour")
        return list(self.mots_sans_sejour)

    # ------------------------------------------------------------------ 0.8.0 : rangement du livre d'or
    def capacites(self):
        self._verifier("capacites")
        return list(self.capacites_annoncees)

    def _ecrire(self, *quoi):
        self._verifier(*quoi)
        self.ecritures.append(quoi)
        if self.lecture_seule:
            raise ErreurCarnet("carnet est en lecture seule (CARNET_LECTURE_SEULE).", statut=409)

    def _trouver(self, cle):
        listes = [self.mots_sans_sejour, self.hors_sejour, *self.livres_or.values()]
        for liste in listes:
            for m in liste:
                if m.get("cle") == cle or cle in (m.get("cles") or []):
                    return liste, m
        raise ErreurCarnet("mot inconnu", statut=404)

    def mot_rattacher(self, cle, sejour_id, auteur, cles_attendues):
        self._ecrire("mot_rattacher", cle, sejour_id, auteur)
        liste, m = self._trouver(cle)
        if cles_attendues and set(cles_attendues) != set(m.get("cles") or [m["cle"]]):
            raise ErreurCarnet("Le mot a changé depuis son affichage : relis le livre d'or.", statut=409)
        if sejour_id is not None and self.sejours_connus is not None and sejour_id not in self.sejours_connus:
            raise ErreurCarnet("Séjour inconnu de carnet.", statut=422)
        if sejour_id is not None and sejour_id in self.sejours_annules:
            raise ErreurCarnet("Séjour annulé : un mot ne s'y range pas.", statut=422)
        liste.remove(m)
        m.update({"place": "main", "motif": ""})
        m.setdefault("_auto", None)
        (self.hors_sejour if sejour_id is None else self.livres_or.setdefault(sejour_id, [])).append(m)
        return {"ok": True}

    def mot_retour_automatique(self, cle, auteur):
        self._ecrire("mot_retour_automatique", cle, auteur)
        liste, m = self._trouver(cle)
        if m.get("place") != "main":
            return {"ok": True}
        liste.remove(m)
        m.update({"place": "auto", "motif": ""})
        auto = m.get("_auto")
        (self.livres_or.setdefault(auto, []) if auto else self.mots_sans_sejour).append(m)
        return {"ok": True}

    def mot_changer_signataire(self, cle, ancienne_cle, personne_id, auteur):
        self._ecrire("mot_changer_signataire", cle, ancienne_cle, personne_id, auteur)
        _, m = self._trouver(cle)
        if personne_id not in self.gens:
            raise ErreurCarnet("Personne inconnue de carnet.", statut=422)
        if not any(x["cle"] == ancienne_cle for x in m["signataires"]):
            raise ErreurCarnet("Ce signataire n'est plus sur ce mot : relis le livre d'or.", statut=409)
        nouveau = {"personne_id": personne_id, "nom": self.gens[personne_id]["nom"], "cle": ancienne_cle}
        sig = [nouveau if x["cle"] == ancienne_cle else x for x in m["signataires"]]
        m["signataires"] = [x for i, x in enumerate(sig)
                            if not x["personne_id"] or x["personne_id"] not in {y["personne_id"] for y in sig[:i]}]
        return {"ok": True}

    def mot_supprimer(self, cle, cles, auteur):
        self._ecrire("mot_supprimer", cle, tuple(cles), auteur)
        liste, m = self._trouver(cle)          # 404 « mot inconnu » si déjà supprimé
        if cles and set(cles) != set(m.get("cles") or [m["cle"]]):
            raise ErreurCarnet("Le mot a changé depuis son affichage : relis le livre d'or.", statut=409)
        liste.remove(m)
        self.supprimes += m.get("cles") or [m["cle"]]
        return {"supprimes": len(m.get("cles") or [m["cle"]]), "message": self.message_suppression}

    def essai(self):
        return (not self.panne, "faux carnet")


def mot(cle, message, signataires, le="2026-08-12", chambre="", place="auto", motif="", cles=None):
    """Un mot (groupe) comme le rend carnet 3.14.0. `signataires` : [(personne_id, nom), …] (noms inventés)."""
    return {"cle": cle, "cles": cles or [cle], "message": message,
            "signataires": [{"personne_id": p, "nom": n, "cle": (cles or [cle])[i] if i < len(cles or [cle]) else f"{cle}-s{i}"}
                            for i, (p, n) in enumerate(signataires)], "chambre": chambre, "le": le,
            "place": place, "motif": motif,
            # anciens champs, rendus par carnet 3.14.0 pour compatibilité : Registre lit les nouveaux
            "id": 1, "signataire": signataires[0][1] if signataires else "",
            "personne_id": signataires[0][0] if signataires else ""}
