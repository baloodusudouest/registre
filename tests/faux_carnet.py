"""Faux carnet des tests (et, plus tard, du Bac à sable) : imite les adresses /registre/ de carnet 3.10
(personnes, alimentation, modification par ajouts et retraits, retrait d'allergie seulement avec confirmation)."""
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
        self.appels: list[tuple] = []
        self.livres_or: dict[str, list[dict]] = {}      # 0.7.0 : id de séjour → mots rendus par carnet
        self.mots_sans_sejour: list[dict] = []
        self._dernier: dict[str, dict] = {}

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
        if pid not in self.gens:
            return None, True
        self._dernier[pid] = self._lire(pid)
        return self._dernier[pid], True

    def modifier(self, pid, ajouts, retraits, confirme=False):
        self._verifier("modifier", pid)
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

    def essai(self):
        return (not self.panne, "faux carnet")
