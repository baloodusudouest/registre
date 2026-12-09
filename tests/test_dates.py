from datetime import date, datetime, timezone

import pytest

from app import dates


def test_fin_exclusive_et_retour():
    assert dates.fin_exclusive(date(2027, 1, 11)) == date(2027, 1, 12)
    assert dates.depart_inclus(date(2027, 1, 12)) == date(2027, 1, 11)
    assert dates.fin_exclusive(date(2027, 12, 31)) == date(2028, 1, 1)


def test_verifier():
    dates.verifier(date(2027, 1, 1), date(2027, 1, 1))     # une nuit : arrivée = départ permis (jour seul)
    with pytest.raises(ValueError):
        dates.verifier(date(2027, 1, 2), date(2027, 1, 1))


def test_chevauchent_departs_inclus():
    assert dates.chevauchent(date(2027, 1, 1), date(2027, 1, 3), date(2027, 1, 3), date(2027, 1, 5))
    assert not dates.chevauchent(date(2027, 1, 1), date(2027, 1, 3), date(2027, 1, 4), date(2027, 1, 5))


def test_aujourdhui_est_le_jour_de_paris():
    # 23:30 UTC le 31/03 (été) = 01:30 le 1er avril à Paris
    h = lambda: datetime(2027, 3, 31, 23, 30, tzinfo=timezone.utc)
    assert dates.aujourdhui(h) == date(2027, 4, 1)
    # 23:30 UTC le 10/01 (hiver) = 00:30 le 11 à Paris
    assert dates.aujourdhui(lambda: datetime(2027, 1, 10, 23, 30, tzinfo=timezone.utc)) == date(2027, 1, 11)


def test_periode_jeton():
    assert dates.periode_jeton(date(2027, 1, 10), date(2027, 1, 11)) == ("2027-01-10 00:00:00", "2027-01-11 23:59:59")


@pytest.mark.parametrize("utc,attendu", [
    ("2027-01-09T23:00:00+00:00", date(2027, 1, 10)),       # hiver : UTC+1
    ("2027-07-09T22:00:00+00:00", date(2027, 7, 10)),       # été : UTC+2
    ("2027-03-27 23:00:00", date(2027, 3, 28)),             # nuit du changement d'heure (sans fuseau = UTC)
    ("2027-10-30T22:00:00Z", date(2027, 10, 31)),            # nuit du retour à l'heure d'hiver
])
def test_utc_vers_paris(utc, attendu):
    assert dates.utc_vers_paris(utc).date() == attendu


def test_jours_du_jeton_aller_retour():
    # un jeton créé du 28/03 00:00 au 29/03 23:59:59 heure de Paris (changement d'heure le 28)
    from zoneinfo import ZoneInfo
    p = ZoneInfo("Europe/Paris")
    d, f = dates.periode_jeton(date(2027, 3, 28), date(2027, 3, 29))
    du = datetime.strptime(d, dates.FORMAT_JETON).replace(tzinfo=p).astimezone(timezone.utc).isoformat()
    au = datetime.strptime(f, dates.FORMAT_JETON).replace(tzinfo=p).astimezone(timezone.utc).isoformat()
    assert dates.jours_du_jeton(du, au) == (date(2027, 3, 28), date(2027, 3, 29))


def test_illisible():
    assert dates.utc_vers_paris("") is None
    assert dates.utc_vers_paris("n'importe quoi") is None


def test_libelle_periode():
    assert dates.libelle_periode(date(2027, 8, 16), date(2027, 8, 23)) == "16-23/08"
    assert dates.libelle_periode(date(2027, 8, 30), date(2027, 9, 2)) == "30/08-02/09"
