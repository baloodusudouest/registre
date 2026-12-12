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
        self.capacites_annoncees = ["repris", "test"]   # 0.7.0 : /health de l'appli à jour ; [] = appli trop ancienne
        self.ecritures: list[tuple] = []        # 0.7.0 : (méthode, chemin, corps) envoyés par Registre
        self.reponses_ecriture: dict[str, object] = {}

    def relie(self):
        return self._relie

    def livrer(self, annonce):
        self.livraisons += 1
        if self.panne:
            raise RuntimeError(f"{self.libelle} injoignable")
        deja = self.recus.get(annonce["id"])
        # un séjour fini ne se rouvre jamais ; une version plus récente qui le laisse fini est acceptée (0.7.0 :
        # « test » et rattachement d'un invité repris sur un séjour terminé)
        fini = ("annule", "termine")
        if deja and (deja["version"] >= annonce["version"] or (deja["etat"] in fini and annonce["etat"] not in fini)):
            return deja["version"] if not self.accuse_ancien else deja["version"] - 1
        self.recus[annonce["id"]] = annonce
        if self.apres:
            self.apres(annonce, {"version_recue": annonce["version"], **self.reponse})
        return annonce["version"] - (1 if self.accuse_ancien else 0)

    def capacites(self):
        if self.panne:
            raise RuntimeError(f"{self.libelle} injoignable")
        return list(self.capacites_annoncees)

    def lire(self, chemin, brut=False, delai=10):
        if self.panne:
            raise RuntimeError(f"{self.libelle} injoignable")
        if chemin not in self.pages:
            raise RuntimeError(f"{self.libelle} a répondu HTTP 404")
        p = self.pages[chemin]
        return p() if callable(p) else p

    def ecrire(self, chemin, corps, methode="PUT", delai=10):
        if self.panne:
            raise RuntimeError(f"{self.libelle} injoignable")
        self.ecritures.append((methode, chemin, corps))
        rep = self.reponses_ecriture.get(chemin, {"journal": corps.get("journal") or "gazette",
                                                    "numero": corps.get("numero"), "force": corps.get("journal") is not None})
        if isinstance(rep, Exception):
            raise rep
        return rep

    def essai(self):
        return (True, "faux")


class FauxGazette(FauxAbonne):
    """Gazette 0.34 (d'après le contrat § 4) : prochain journal par personne (choisi ou calculé), journaux parus.
    `PUT …/prochain` garde le choix ; `{"journal": null}` le retire. Hors bornes : HTTP 422."""

    def __init__(self, relie: bool = True):
        super().__init__("gazette", relie)
        self.prochains: dict[str, dict] = {}          # personne_id → {"journal", "numero", "force"}
        self.parus: dict[str, list[dict]] = {}        # personne_id → journaux approuvés
        self.pdf: dict[str, bytes] = {}               # cle → octets

    def lire(self, chemin, brut=False, delai=10):
        if self.panne:
            raise RuntimeError(f"{self.libelle} injoignable")
        parties = chemin.strip("/").split("/")
        if parties[:2] == ["registre", "personnes"] and len(parties) == 4:
            pid = parties[2]
            if parties[3] == "prochain":
                return dict(self.prochains.get(pid, {"journal": "gazette", "numero": None, "force": False}))
            if parties[3] == "journaux":
                return list(self.parus.get(pid, []))
        if parties[:2] == ["registre", "journaux"] and brut and parties[2].endswith(".pdf"):
            cle = parties[2][:-4]
            if cle in self.pdf:
                return self.pdf[cle], "application/pdf"
        return super().lire(chemin, brut=brut, delai=delai)

    def ecrire(self, chemin, corps, methode="PUT", delai=10):
        if self.panne:
            raise RuntimeError(f"{self.libelle} injoignable")
        self.ecritures.append((methode, chemin, corps))
        pid = chemin.strip("/").split("/")[2]
        journal = corps.get("journal")
        if journal == "recidive" and not (isinstance(corps.get("numero"), int) and 2 <= corps["numero"] <= 99):
            raise RuntimeError(f"{self.libelle} a répondu HTTP 422")
        if journal is None:
            self.prochains.pop(pid, None)
        else:
            self.prochains[pid] = {"journal": journal, "numero": corps.get("numero") if journal == "recidive" else None,
                                   "force": True}
        return self.lire(chemin)


class FauxSillage(FauxAbonne):
    """Sillage 0.29 (contrat § 5) : photos par séjour, miniatures seulement pour une photo d'un séjour connu."""

    def __init__(self, relie: bool = True):
        super().__init__("sillage", relie)
        self.photos: dict[str, dict] = {}             # id de séjour → {"page": …, "photos": [{id, date, personnes}]}
        self.miniatures: dict[str, tuple[bytes, str]] = {}

    def lire(self, chemin, brut=False, delai=10):
        if self.panne:
            raise RuntimeError(f"{self.libelle} injoignable")
        parties = chemin.split("?")[0].strip("/").split("/")
        if parties[:2] == ["registre", "sejours"] and len(parties) == 4 and parties[3] == "photos":
            if parties[2] not in self.photos:
                raise RuntimeError(f"{self.libelle} a répondu HTTP 404")
            v = self.photos[parties[2]]
            return {"page": v.get("page", ""), "photos": [{**p, "miniature": f"/registre/photos/{p['id']}/miniature"}
                                                          for p in v["photos"]]}
        if parties[:2] == ["registre", "photos"] and len(parties) == 4 and brut:
            if parties[2] not in self.miniatures:
                raise RuntimeError(f"{self.libelle} a répondu HTTP 404")
            return self.miniatures[parties[2]]
        return super().lire(chemin, brut=brut, delai=delai)
