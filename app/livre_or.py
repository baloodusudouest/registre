"""Rangement du livre d'or depuis Registre (0.8.0, dossier « Ranger le livre d'or », annexe des arbitrages).

Le livre d'or reste chez carnet (≥ 3.14.0) : ici, seulement la mise en forme des mots rendus par carnet et le calcul
des séjours proposés pour un mot. Rien n'est gardé par Registre.

- Un mot est un GROUPE (une ligne par signataire chez carnet, groupées par date, chambre et message) : identifié par sa
  `cle` stable, avec la liste `cles` de ses lignes. Un geste vaut pour tout le groupe.
- Propositions : seulement les séjours dont carnet a accusé réception (sinon il répondrait 422), jamais un séjour
  annulé ; d'abord ceux où un signataire est invité, puis la même chambre aux dates les plus proches.
"""
from __future__ import annotations

import re
from datetime import date

from .base import Base
from .noms import normaliser

CLE_VALIDE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
LIMITE_PROPOSITIONS = 20
LIMITE_CLES = 50

# Préfixes des lectures à oublier après CHAQUE geste (livre d'or de tous les séjours, tuile, pages des personnes)
CACHES_A_OUBLIER = (("livre-or",), ("mots-sans-sejour",), ("prochain",), ("journaux",))

SEJOURS_ACCUSES = ("id IN (SELECT sejour_id FROM envois WHERE abonne = 'carnet' AND version_recue > 0) "
                   "AND etat != 'annule'")


def mot(m: dict) -> dict:
    """Un mot de carnet sous la forme que voit l'écran (champs inconnus jamais relayés)."""
    cles = [str(c) for c in (m.get("cles") or []) if c]
    cle = str(m.get("cle") or (cles[0] if cles else ""))
    signataires = [{"personne_id": str(x.get("personne_id") or ""), "nom": str(x.get("nom") or ""),
                    "cle": str(x.get("cle") or "")}
                   for x in (m.get("signataires") or []) if isinstance(x, dict)]
    return {"cle": cle, "cles": cles or ([cle] if cle else []), "message": str(m.get("message") or ""),
            "signataires": signataires, "chambre": str(m.get("chambre") or ""), "le": str(m.get("le") or ""),
            "place": "main" if m.get("place") == "main" else "auto",
            "motif": "sejour_annule" if m.get("motif") == "sejour_annule" else ""}


def cle_valide(cle) -> bool:
    return isinstance(cle, str) and bool(CLE_VALIDE.match(cle))


def cles_valides(cles) -> list[str] | None:
    """La liste de clés du groupe vue par l'écran ; None si elle n'a pas la bonne forme."""
    if cles is None:
        return []
    if not isinstance(cles, list) or len(cles) > LIMITE_CLES or not all(cle_valide(c) for c in cles):
        return None
    return list(cles)


def sejour_accuse(base: Base, sejour_id: str) -> bool:
    """Séjour que carnet a reçu (accusé) et qui n'est pas annulé : le seul où un mot peut se ranger."""
    return bool(base.ligne("SELECT 1 FROM sejours s JOIN envois e ON e.sejour_id = s.id AND e.abonne = 'carnet' "
                           "AND e.version_recue > 0 WHERE s.id = ? AND s.etat != 'annule'", (sejour_id,)))


def _jour(valeur: str) -> date | None:
    try:
        return date.fromisoformat((valeur or "")[:10])
    except ValueError:
        return None


def _distance(le: date | None, s: dict) -> int:
    """Jours entre la date du mot et le séjour (0 : pendant le séjour)."""
    if le is None:
        return 100000
    a, d = date.fromisoformat(s["arrivee"]), date.fromisoformat(s["depart"])
    return 0 if a <= le <= d else min(abs((le - a).days), abs((le - d).days))


def _date_cherchee(q: str):
    """Date tapée : « 2026-08-10 », « 10/08/2026 » (un jour), « 08/2026 », « 2026-08 », « 10/08 » (un fragment)."""
    q = q.strip()
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", q)
    if m:
        return "jour", f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", q):
        return "jour", q
    m = re.fullmatch(r"(\d{1,2})/(\d{4})", q)
    if m:
        return "fragment", f"{m[2]}-{int(m[1]):02d}"
    if re.fullmatch(r"\d{4}(-\d{1,2})?", q):
        return "fragment", q
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})", q)
    if m:
        return "fragment", f"-{int(m[2]):02d}-{int(m[1]):02d}"
    return None


def _correspond(s: dict, q: str) -> bool:
    nq = normaliser(q)
    if any(nq in normaliser(i["nom"]) for i in s["invites"]):
        return True
    d = _date_cherchee(q)
    if d is None:
        return False
    genre, valeur = d
    if genre == "jour":
        return s["arrivee"] <= valeur <= s["depart"]
    return valeur in s["arrivee"] or valeur in s["depart"]


def propositions(reg, personnes: list[str], noms: list[str], chambre: str, le: str, q: str = "", sauf: str = "",
                 limite: int = LIMITE_PROPOSITIONS) -> list[dict]:
    """Séjours où ranger un mot. `personnes` : identités actuelles des signataires (personne_id) ; `noms` : leurs noms
    (repli quand l'invité n'est resté qu'en nom libre ou sous une ancienne identité). Sans recherche : les séjours où
    un signataire est invité, puis ceux de la même chambre ; avec recherche (nom ou date) : tous les séjours accusés."""
    ids, nom_norm = {p for p in personnes if p}, {normaliser(n) for n in noms if n}
    jour_mot = _jour(le)
    lignes = []
    for s in reg.lire_lot(SEJOURS_ACCUSES):
        if s["id"] == sauf:
            continue
        invite = any((i.get("personne_id") and i["personne_id"] in ids) or normaliser(i["nom"]) in nom_norm
                     for i in s["invites"])
        meme_chambre = bool(chambre) and s["chambre"] == chambre
        rang = 0 if invite else 1 if meme_chambre else 2
        if q.strip():
            if not _correspond(s, q):
                continue
        elif rang == 2:
            continue
        lignes.append((rang, _distance(jour_mot, s), s["arrivee"], s, "signataire invité" if invite else
                       "même chambre" if meme_chambre else ""))
    lignes.sort(key=lambda x: (x[0], x[1], x[2], x[3]["id"]))
    sortie = []
    for _, _, _, s, raison in lignes[:limite]:
        ch = reg.chambres.get(s["chambre"])
        sortie.append({"id": s["id"], "chambre": s["chambre"], "chambre_nom": ch.nom if ch else s["chambre"],
                       "arrivee": s["arrivee"], "depart": s["depart"], "etat": s["etat"],
                       "invites": [i["nom"] for i in s["invites"]], "raison": raison})
    return sortie
