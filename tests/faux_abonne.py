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
        self.apres = None                       # 0.4.0 : comme AbonneAppli (chemin de Sillage dans l'accusé)
        self.reponse = {}                       # champs ajoutés à l'accusé (ex. {"chemin": "/invite/x"})
        self.pages: dict[str, object] = {}      # 0.4.0 : GET chemin → réponse (lecture par la fiche)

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
        if self.apres:
            self.apres(annonce, {"version_recue": annonce["version"], **self.reponse})
        return annonce["version"] - (1 if self.accuse_ancien else 0)

    def lire(self, chemin, brut=False, delai=10):
        if self.panne:
            raise RuntimeError(f"{self.libelle} injoignable")
        if chemin not in self.pages:
            raise RuntimeError(f"{self.libelle} a répondu HTTP 404")
        return self.pages[chemin]

    def essai(self):
        return (True, "faux")
