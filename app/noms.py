"""Noms d'invités : normalisation (recherches, rapprochements) et découpe des titres d'évènements des anciens
calendriers (« Alice Martin & Bruno Petit (12-15/08) »)."""
from __future__ import annotations

import re
import unicodedata

SEPARATEURS = re.compile(r"\s*(?:&|\+|,|;|\bet\b)\s*", re.IGNORECASE)
SUFFIXE_DATES = re.compile(r"\s*\(([^()]*)\)\s*$")
NOM_MAX = 80


def normaliser(texte: str) -> str:
    """Minuscules, sans accents, espaces simples : « Léa  MOREL » → « lea morel »."""
    t = unicodedata.normalize("NFKD", str(texte or ""))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(t.casefold().split())


def retirer_suffixe_dates(texte: str) -> str:
    """Retire un suffixe « (dates) » : une parenthèse finale qui contient au moins un chiffre. « (Dr) » reste."""
    t = " ".join(str(texte or "").split())
    while True:
        m = SUFFIXE_DATES.search(t)
        if not m or not re.search(r"\d", m.group(1)):
            return t
        t = t[: m.start()].rstrip()


def noms_du_titre(titre: str) -> list[str]:
    """Les noms d'un titre d'évènement : suffixe de dates retiré (sur le titre puis sur chaque nom), coupé sur
    « & », « + », « , », « ; » et « et ». Noms vides écartés, doublons (à la casse près) écartés."""
    brut = retirer_suffixe_dates(titre)
    vus: set[str] = set()
    noms = []
    for morceau in SEPARATEURS.split(brut):
        nom = retirer_suffixe_dates(morceau)[:NOM_MAX].strip()
        cle = normaliser(nom)
        if nom and cle not in vus:
            vus.add(cle)
            noms.append(nom)
    return noms
