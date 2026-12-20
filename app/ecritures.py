"""Les écritures chez les services, au Journal commun (0.13.0, charte § 11).

Avant la 0.13.0, Registre gardait sa propre table `journal_ecritures` (service, quoi, séjour, détail, ok), affichée dans
Réglages sous « Écritures chez les services ». Depuis la 0.13.0 il n'y a plus qu'un historique, le « Journal » commun
(`app/journal.py`, base `journal.db`) : chaque écriture y est une phrase du quotidien, avec son origine (un geste à
l'écran, une tâche automatique) ; le texte technique (numéro court du séjour, repère d'un mot) va dans le « Détail » replié.

Règles gardées de l'ancien journal : jamais le contenu d'une alimentation ni le nom d'un invité ; le séjour se reconnaît
par sa chambre et ses dates. Les anciennes lignes sont reprises sans perte (`reprendre_anciennes`) : une clé par ligne
(son numéro et une empreinte de son contenu), jamais une marque globale.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import sqlite3
from datetime import date

from . import journal as historique, maison
from .base import Base, id_court

log = logging.getLogger("registre.ecritures")

# Où se passe l'écriture, en mots du quotidien (jamais le nom technique du service)
OU = {
    "calendrier": "calendrier de Home Assistant",
    "jetons": "jetons d'invité de Home Assistant",
    "carnet": "carnet",
    "gazette": "Gazette",
    "sillage": "Sillage",
    "reprise": "reprise des séjours",
}
TAILLE_LOT_REPRISE = 200
_AUTEUR_ANCIEN = re.compile(r"(?:\s*\((maitre|hote)\)|\s+par\s+(maitre|hote))\s*$")


def _jour(texte: str) -> date | None:
    try:
        return date.fromisoformat(str(texte)[:10])
    except ValueError:
        return None


def periode_texte(arrivee: str, depart: str) -> str:
    """« du 10 au 11 déc. 2026 », « le 10 déc. 2026 », « du 30 nov. au 2 déc. 2026 » ; vide si illisible."""
    a, d = _jour(arrivee), _jour(depart)
    if a is None or d is None:
        return ""
    ca, cd = historique.date_courte(a.isoformat()), historique.date_courte(d.isoformat())
    if a == d:
        return f"le {ca}"
    if (a.year, a.month) == (d.year, d.month):
        return f"du {a.day} au {cd}"
    if a.year == d.year:
        return f"du {ca[:-5]} au {cd}"            # « 30 nov. » (l'année est dite une fois)
    return f"du {ca} au {cd}"


def _majuscule(texte: str) -> str:
    return texte[:1].upper() + texte[1:]


class Ecritures:
    """Écrit au Journal commun. `journal()` rend le Journal courant (ou None : l'écriture n'empêche jamais le geste)."""

    def __init__(self, base: Base, chambres, journal, nom_auteur=lambda code: code):
        self.base = base
        self.chambres = chambres
        self.journal = journal
        self.nom_auteur = nom_auteur

    def contexte(self, sejour_id: str) -> str:
        """« Chambre bleue, du 10 au 11 déc. 2026 » : le séjour sans nom d'invité. Vide si le séjour n'existe plus."""
        if not sejour_id:
            return ""
        s = self.base.ligne("SELECT chambre, arrivee, depart FROM sejours WHERE id = ?", (sejour_id,))
        if not s:
            return ""
        ch = self.chambres.get(s["chambre"])
        return ", ".join(x for x in (ch.nom if ch else "", periode_texte(s["arrivee"], s["depart"])) if x)

    def phrase(self, service: str, quoi: str, sejour_id: str = "", par: str = "") -> str:
        ou = OU.get(service, "")
        texte = _majuscule(str(quoi).strip().rstrip("."))
        if par:
            texte += f" par {self.nom_auteur(par)}"
        if ou:
            texte += f" ({ou})"
        ctx = self.contexte(sejour_id)
        if ctx:
            texte += f", {ctx}"
        return texte + "."

    def noter(self, service: str, quoi: str, sejour_id: str = "", detail: str = "", ok: bool = True,
              origine: str | None = None, par: str = "") -> int | None:
        """Une ligne au Journal ; rend son numéro, ou None si le Journal manque ou échoue (jamais d'exception : le geste est fait)."""
        j = self.journal()
        if j is None:
            return None
        origine = origine or ("ecran" if service == "reprise" else "automatique")
        morceaux = [str(detail).strip()] if str(detail or "").strip() else []
        if sejour_id:
            morceaux.append(f"Séjour n° {id_court(sejour_id)}")
        if not ok:
            morceaux.append("L'écriture n'a pas abouti")
        try:
            return j.ecrire("ecriture", self.phrase(service, quoi, sejour_id, par), origine, service,
                            detail=" ; ".join(morceaux) or None)
        except Exception as exc:                                       # noqa: BLE001
            log.warning("écriture faite, mais non notée au Journal (%s)", maison.message_erreur(exc))
            return None


# ---------------------------------------------------------------- reprise de l'ancienne table `journal_ecritures`

def _cle_ancienne(r: dict) -> str:
    """Clé stable d'une ancienne ligne : son numéro et une empreinte de son contenu. Une base restaurée en arrière
    réutilise des numéros pour d'autres lignes : sans l'empreinte, celles-ci seraient prises pour déjà reprises."""
    graine = "\x1f".join(str(r.get(k) or "") for k in ("id", "quand", "service", "quoi", "sejour_id", "detail", "ok"))
    return f"ecriture-{r['id']}-{hashlib.sha1(graine.encode()).hexdigest()[:12]}"


def _ligne_ancienne(r: dict, ecr: Ecritures) -> dict:
    """Une ligne de l'ancienne table → une ligne du Journal commun : phrase du quotidien (service lisible, « (maitre) »
    devenu le nom affiché, numéro de séjour devenu chambre et dates), le texte technique d'avant dans le détail."""
    quoi, par = str(r["quoi"] or "").strip(), ""
    m = _AUTEUR_ANCIEN.search(quoi)
    if m:
        quoi, par = quoi[:m.start()].strip(), m.group(1) or m.group(2)
    detail = [x for x in (str(r.get("detail") or "").strip(),
                          f"Séjour n° {id_court(r['sejour_id'])}" if r.get("sejour_id") else "",
                          f"Ancien journal des écritures, service « {r['service']} »",
                          "" if r.get("ok") else "L'écriture n'a pas abouti") if x]
    return {"phrase": ecr.phrase(r["service"], quoi, r.get("sejour_id") or "", par), "le": r["quand"],
            "origine": "ecran" if r["service"] == "reprise" else "automatique", "service": r["service"],
            "detail": " ; ".join(detail)}


def _cles_migrees(j) -> set[str]:
    """Les clés de reprise déjà posées dans journal.db (table `migrations` du module commun)."""
    try:
        c = sqlite3.connect(f"file:{j.chemin}?mode=ro", uri=True, timeout=5)
        try:
            return {r[0] for r in c.execute("SELECT cle FROM migrations")}
        finally:
            c.close()
    except sqlite3.Error:
        return set()


def _anciennes(base: Base, j) -> list[dict]:
    deja = _cles_migrees(j)
    lignes = base.lignes("SELECT * FROM journal_ecritures ORDER BY id")
    return [r for r in lignes if _cle_ancienne(r) not in deja]


def _reprendre_lot(j, ecr: Ecritures, lot: list[dict]) -> int:
    return sum(j.migrer([_ligne_ancienne(r, ecr)], _cle_ancienne(r)) for r in lot)


def reprendre_anciennes(base: Base, j, ecr: Ecritures) -> int:
    """Reprise sans perte, d'un seul tenant (tests, petites bases). Rend le nombre de lignes reprises."""
    try:
        return _reprendre_lot(j, ecr, _anciennes(base, j))
    except Exception as exc:                                       # noqa: BLE001
        log.warning("reprise de l'ancien journal des écritures ratée (%s)", maison.message_erreur(exc))
        return 0


async def reprendre_en_fond(base: Base, j, ecr: Ecritures, lot: int = TAILLE_LOT_REPRISE) -> int:
    """La même reprise hors du démarrage : par lots, dans un fil ; l'appli répond (/health) pendant ce temps."""
    repris = 0
    try:
        restantes = await asyncio.to_thread(_anciennes, base, j)
        for i in range(0, len(restantes), lot):
            repris += await asyncio.to_thread(_reprendre_lot, j, ecr, restantes[i:i + lot])
            await asyncio.sleep(0)
    except asyncio.CancelledError:
        raise
    except Exception as exc:                                       # noqa: BLE001
        log.warning("reprise de l'ancien journal des écritures ratée (%s)", maison.message_erreur(exc))
    return repris
