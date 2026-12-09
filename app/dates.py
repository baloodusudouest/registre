"""Dates de Registre : une seule conversion, testée (dossier § 3.1).

Conventions :
- Registre : arrivée et départ sont des dates (jour seul), départ INCLUS ;
- calendrier de Home Assistant (évènement journée entière) : fin EXCLUSIVE = départ + 1 jour ;
- jeton d'invité (ha_guest_mode) : du 1er jour 00:00:00 au dernier 23:59:59, heure de Paris, écrit
  « AAAA-MM-JJ HH:MM:SS » ; HA les range en UTC (un jeton du 19 à 00:00 apparaît « 18 … 23:00 » dans
  l'attribut tokens en hiver) : `utc_vers_paris` relit ;
- « aujourd'hui » est toujours le jour de Paris, quel que soit le fuseau du conteneur.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
FORMAT_JETON = "%Y-%m-%d %H:%M:%S"


def jour(texte: str | date) -> date:
    """« AAAA-MM-JJ » (ou une date) → date ; lève ValueError sinon."""
    if isinstance(texte, date) and not isinstance(texte, datetime):
        return texte
    return date.fromisoformat(str(texte)[:10])


def maintenant_paris(horloge=None) -> datetime:
    """Instant présent à Paris. `horloge` : fonction rendant un datetime avec fuseau (tests)."""
    t = horloge() if horloge else datetime.now(timezone.utc)
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(PARIS)


def aujourdhui(horloge=None) -> date:
    return maintenant_paris(horloge).date()


def verifier(arrivee: date, depart: date) -> None:
    if depart < arrivee:
        raise ValueError("le départ est avant l'arrivée")


def fin_exclusive(depart: date) -> date:
    """Départ inclus (Registre) → fin exclusive (calendrier, journée entière)."""
    return depart + timedelta(days=1)


def depart_inclus(fin: date) -> date:
    """Fin exclusive (calendrier) → départ inclus (Registre)."""
    return fin - timedelta(days=1)


def chevauchent(a1: date, d1: date, a2: date, d2: date) -> bool:
    """Deux séjours (départs inclus) partagent-ils au moins un jour ?"""
    return a1 <= d2 and a2 <= d1


def periode_jeton(arrivee: date, depart: date) -> tuple[str, str]:
    """Début et fin d'un jeton, heure de Paris, au format attendu par ha_guest_mode.create_token."""
    debut = datetime(arrivee.year, arrivee.month, arrivee.day, 0, 0, 0)
    fin = datetime(depart.year, depart.month, depart.day, 23, 59, 59)
    return debut.strftime(FORMAT_JETON), fin.strftime(FORMAT_JETON)


def utc_vers_paris(texte: str) -> datetime | None:
    """Date lue dans l'attribut tokens (UTC, ISO ou « AAAA-MM-JJ HH:MM:SS ») → heure de Paris.
    Rend None si illisible."""
    if not texte:
        return None
    brut = str(texte).strip().replace("Z", "+00:00")
    try:
        t = datetime.fromisoformat(brut)
    except ValueError:
        try:
            t = datetime.strptime(brut[:19], FORMAT_JETON)
        except ValueError:
            return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(PARIS)


def jours_du_jeton(debut_utc: str, fin_utc: str) -> tuple[date, date] | None:
    """Période (jours de Paris) couverte par un jeton relu dans l'attribut tokens."""
    d, f = utc_vers_paris(debut_utc), utc_vers_paris(fin_utc)
    if not d or not f:
        return None
    return d.date(), f.date()


def court(d: date) -> str:
    """16/08"""
    return d.strftime("%d/%m")


def libelle_periode(arrivee: date, depart: date) -> str:
    """« 16-23/08 », « 30/08-02/09 » (nom des jetons, comme aujourd'hui dans HA)."""
    if arrivee.month == depart.month and arrivee.year == depart.year:
        return f"{arrivee.day:02d}-{depart.day:02d}/{depart.month:02d}"
    return f"{court(arrivee)}-{court(depart)}"
