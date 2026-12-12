"""Lectures du registre pour les écrans de 0.7.0 : frise qui recule, séjours passés et recherche, tableau par
chambre, annuaire des personnes. Rien ne s'écrit ici."""
from __future__ import annotations

from datetime import date, timedelta

from . import dates
from .noms import normaliser
from .sejours import Registre

VIVANTS = ("reserve", "en_cours")
VISIBLES = ("reserve", "en_cours", "termine")
LIMITE_DEFAUT = 300


def frise(reg: Registre, debut: date, jours: int = 29) -> list[dict]:
    """Séjours (hors annulés) qui touchent la fenêtre : la frise peut reculer dans le passé."""
    fin = debut + timedelta(days=jours - 1)
    return reg.lire_lot("etat IN ('reserve', 'en_cours', 'termine') AND depart >= ? AND arrivee <= ?",
                        (debut.isoformat(), fin.isoformat()))


def _a_invite(s: dict, q: str) -> bool:
    return any(q in normaliser(i["nom"]) for i in s["invites"])


def recherche(reg: Registre, portee: str = "tous", chambre: str = "", annee: int | None = None, q: str = "",
              limite: int = LIMITE_DEFAUT) -> dict:
    """`portee` : « passes » (séjours terminés) ou « tous » (tous les états ; la recherche par invité les trouve
    tous). Du plus récent au plus ancien."""
    cond, params = [], []
    if portee == "passes":
        cond.append("etat = 'termine'")
    if chambre:
        cond.append("chambre = ?")
        params.append(chambre)
    if annee:
        cond.append("arrivee >= ? AND arrivee <= ?")
        params += [f"{int(annee):04d}-01-01", f"{int(annee):04d}-12-31"]
    lignes = reg.lire_lot(" AND ".join(cond) or "1 = 1", params, ordre="arrivee DESC, chambre, lit")
    q = normaliser(q)
    if q:
        lignes = [s for s in lignes if _a_invite(s, q)]
    total = len(lignes)
    annees = sorted({int(l["arrivee"][:4]) for l in reg.base.lignes("SELECT arrivee FROM sejours "
                                                                     "WHERE etat = 'termine'")}, reverse=True)
    return {"sejours": lignes[:limite], "total": total, "annees": annees}


def tableau_chambres(reg: Registre, portee: str = "venir", limite: int = 60) -> list[dict]:
    """Un bloc par chambre ; une ligne par séjour, les séjours de mêmes dates réunis (Lit 1, Lit 2…)."""
    if portee == "passes":
        lignes = reg.lire_lot("etat = 'termine'", ordre="arrivee DESC, depart DESC, lit")
    else:
        lignes = reg.lire_lot("etat IN ('reserve', 'en_cours')", ordre="arrivee, depart, lit")
    blocs = []
    for ch in reg.chambres.toutes():
        rangees: dict[tuple, dict] = {}
        for s in (x for x in lignes if x["chambre"] == ch.cle):
            r = rangees.setdefault((s["arrivee"], s["depart"]), {
                "arrivee": s["arrivee"], "depart": s["depart"],
                "jours": (dates.jour(s["depart"]) - dates.jour(s["arrivee"])).days + 1,
                "lits": {str(n): None for n in range(1, ch.lits + 1)}})
            r["lits"][str(s["lit"])] = {"id": s["id"], "invites": s["invites"], "etat": s["etat"],
                                        "test": s["test"], "repris": s["repris"]}
        liste = list(rangees.values())
        blocs.append({"cle": ch.cle, "nom": ch.nom, "lits": ch.lits, "total": len(liste), "lignes": liste[:limite]})
    return blocs


def _cle_personne(personne_id: str, nom: str) -> str:
    return f"p:{personne_id}" if personne_id else f"n:{normaliser(nom)}"


def _rangees_personnes(reg: Registre) -> list[dict]:
    return reg.base.lignes(
        "SELECT i.nom, i.personne_id, s.id AS sejour_id, s.chambre, s.lit, s.arrivee, s.depart, s.etat, s.test, "
        "s.repris FROM invites i JOIN sejours s ON s.id = i.sejour_id WHERE s.etat != 'annule' "
        "ORDER BY s.arrivee DESC")


def annuaire(reg: Registre, q: str = "") -> list[dict]:
    """Toutes les personnes qui ont au moins un séjour : de carnet (par personne_id) ou nom libre (par nom)."""
    groupes: dict[str, dict] = {}
    for r in _rangees_personnes(reg):
        g = groupes.setdefault(_cle_personne(r["personne_id"], r["nom"]), {
            "cle": _cle_personne(r["personne_id"], r["nom"]), "personne_id": r["personne_id"], "nom": r["nom"],
            "relie": bool(r["personne_id"]), "sejours": 0, "dernier": r["depart"]})
        g["sejours"] += 1
    nq = normaliser(q)
    sortie = [g for g in groupes.values() if not nq or nq in normaliser(g["nom"])]
    return sorted(sortie, key=lambda g: normaliser(g["nom"]))


def fiche_personne(reg: Registre, cle: str) -> dict | None:
    auj = reg.aujourdhui().isoformat()
    lignes = [r for r in _rangees_personnes(reg) if _cle_personne(r["personne_id"], r["nom"]) == cle]
    if not lignes:
        return None
    sejours = []
    for r in lignes:
        ch = reg.chambres.get(r["chambre"])
        quand = "passe" if r["etat"] == "termine" or r["depart"] < auj else (
            "en_cours" if r["arrivee"] <= auj else "a_venir")
        sejours.append({"id": r["sejour_id"], "chambre_nom": ch.nom if ch else r["chambre"], "lit": r["lit"],
                        "arrivee": r["arrivee"], "depart": r["depart"], "etat": r["etat"], "quand": quand,
                        "test": bool(r["test"]), "repris": bool(r["repris"])})
    return {"cle": cle, "personne_id": lignes[0]["personne_id"], "nom": lignes[0]["nom"],
            "relie": bool(lignes[0]["personne_id"]), "sejours": sejours}
