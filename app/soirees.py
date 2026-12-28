"""Les soirées de Douze points, inscrites dans Registre pour information (0.15.0, demande du propriétaire du 28/12/2026).

Douze points (≥ 1.57.0) rend `GET /externe/calendrier` (jeton commun) : les soirées datées, à venir et passées, jamais une
soirée test. Registre ne garde rien dans sa base et n'annonce rien : une soirée supprimée ou déplacée là-bas l'est ici à la
lecture suivante (cache d'une minute en mémoire). Douze points en panne : la dernière lecture reste montrée, avec un mot.
"""
from __future__ import annotations

from . import dates
from .lectures import Cache

DUREE_S = 60
CHEMIN = "/externe/calendrier"
TROP_ANCIEN = "Douze points ne donne pas encore ses soirées (version 1.57.0 attendue)."


def _texte(v, limite: int) -> str:
    return " ".join(str(v or "").split())[:limite]


def _propre(brut) -> dict | None:
    """Une soirée bien formée, ou None : une ligne abîmée ne fait pas perdre les autres."""
    if not isinstance(brut, dict) or not isinstance(brut.get("id"), int) or isinstance(brut["id"], bool):
        return None
    try:
        jour = dates.jour(str(brut.get("date") or "")).isoformat()
    except ValueError:
        return None
    invites = brut.get("invites") if isinstance(brut.get("invites"), list) else []
    return {"id": brut["id"], "nom": _texte(brut.get("nom"), 80) or "Soirée", "date": jour,
            "heure": _texte(brut.get("heure"), 5),
            "invites": [{"prenom": _texte(i.get("prenom"), 60), "personne_id": _texte(i.get("personne_id"), 80)}
                        for i in invites if isinstance(i, dict) and _texte(i.get("prenom"), 60)]}


class Soirees:
    """`client` : un `AbonneAppli` dont on ne prend que la lecture (il n'est pas dans la liste des abonnés)."""

    def __init__(self, client, base, chambres, cache: Cache | None = None):
        self.client, self.base, self.chambres = client, base, chambres
        self.cache = cache or Cache(DUREE_S)

    def relie(self) -> bool:
        return self.client.relie()

    def _lire(self) -> list[dict]:
        try:
            rep = self.client.lire(CHEMIN, delai=8)
        except RuntimeError as exc:
            raise RuntimeError(TROP_ANCIEN if "HTTP 404" in str(exc) else str(exc)) from exc
        except ValueError as exc:                 # une page au lieu de données : route inconnue de cette version
            raise RuntimeError(TROP_ANCIEN) from exc
        if not isinstance(rep, dict) or not isinstance(rep.get("soirees"), list):
            raise RuntimeError(TROP_ANCIEN)
        return sorted((s for s in map(_propre, rep["soirees"]) if s), key=lambda s: (s["date"], s["heure"], s["id"]))

    def _nuits(self, jours: set[str]) -> dict[str, dict[str, str]]:
        """Pour chaque jour : personne_id → nom de la chambre où elle dort CETTE nuit-là (arrivée ≤ jour < départ).
        Séjours annulés et séjours « test » écartés. Le rapprochement se fait par la fiche carnet, jamais par le prénom."""
        if not jours:
            return {}
        lignes = self.base.lignes(
            "SELECT i.personne_id, s.chambre, s.arrivee, s.depart FROM invites i JOIN sejours s ON s.id = i.sejour_id "
            "WHERE s.etat != 'annule' AND s.test = 0 AND i.personne_id != '' AND s.arrivee <= ? AND s.depart > ?",
            (max(jours), min(jours)))
        sortie: dict[str, dict[str, str]] = {j: {} for j in jours}
        for l in lignes:
            ch = self.chambres.get(l["chambre"])
            for j in jours:
                if l["arrivee"] <= j < l["depart"]:
                    sortie[j].setdefault(l["personne_id"], ch.nom if ch else l["chambre"])
        return sortie

    def lire(self) -> dict:
        """{soirees, relie, erreur, a_jour} : jamais d'exception, une panne n'éteint rien d'autre."""
        if not self.relie():
            return {"soirees": [], "relie": False, "erreur": "", "a_jour": False}
        r = self.cache.lire("soirees", self._lire)
        soirees = r["valeur"] or []
        nuits = self._nuits({s["date"] for s in soirees})
        return {"relie": True, "erreur": r["erreur"], "a_jour": r["a_jour"], "soirees": [
            {"id": s["id"], "nom": s["nom"], "date": s["date"], "heure": s["heure"], "nombre": len(s["invites"]),
             "prenoms": [i["prenom"] for i in s["invites"]],
             "dorment": [{"prenom": i["prenom"], "chambre": nuits[s["date"]][i["personne_id"]]} for i in s["invites"]
                         if i["personne_id"] in nuits[s["date"]]]} for s in soirees]}

    def essai(self) -> tuple[bool, str]:
        n = len(self._lire())
        return True, f"Douze points répond : {n} soirée{'s' if n > 1 else ''} datée{'s' if n > 1 else ''}."
