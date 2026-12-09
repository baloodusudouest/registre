"""Faux abonné (Gazette, Sillage, carnet) : garde la dernière version reçue, comme le feront les vraies applis."""
from __future__ import annotations


class FauxAbonne:
    def __init__(self, nom: str, relie: bool = True):
        self.nom = nom
        self.libelle = nom.capitalize()
        self._relie = relie
        self.panne = False
        self.recus: dict[str, dict] = {}        # id → dernière annonce gardée
        self.livraisons = 0
        self.accuse_ancien = False              # vrai : accuse une version de moins (abonné bogué)

    def relie(self):
        return self._relie

    def livrer(self, annonce):
        self.livraisons += 1
        if self.panne:
            raise RuntimeError(f"{self.libelle} injoignable")
        deja = self.recus.get(annonce["id"])
        if deja and (deja["version"] >= annonce["version"] or deja["etat"] in ("annule", "termine")):
            return deja["version"] if not self.accuse_ancien else deja["version"] - 1
        self.recus[annonce["id"]] = annonce
        return annonce["version"] - (1 if self.accuse_ancien else 0)

    def essai(self):
        return (True, "faux")
