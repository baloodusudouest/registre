"""Client de Home Assistant : la seule partie de Registre qui dépend de la sonde.

⚠️ Écrit le 09/12/2026 AVANT la sonde contre le vrai HA (note du coffre « Registre — sonde de Home Assistant ») :
chaque appel ci-dessous suit la documentation et le comportement attendu, et le faux HA des tests
(`tests/faux_ha.py`) l'imite. Le rapport de la sonde dira s'il faut retoucher (uid gardé après modification ?
custom_token gardé tel quel ? utilisateur non administrateur suffisant ?). Rien d'autre dans Registre n'en dépend.

- calendrier : création par l'API REST (calendar.create_event, journée entière, fin exclusive) ; recherche par le
  marqueur « registre:<id> » dans la description (GET /api/calendars/<entité>), jamais par le titre ;
  modification et suppression par le websocket (calendar/event/update, calendar/event/delete) ;
- jetons d'invité : ha_guest_mode.create_token (REST) puis relecture de l'attribut tokens de l'image du QR code ;
  aucun service de suppression (onglet Guest de HA, à la main) ;
- REGISTRE_HA_URL vide : aucun appel (relie() faux).
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from . import dates

IMAGES_QR = ("image.ha_guest_mode_guest_qr_code", "image.guest_qr_code")
DUREE_S = 15


class ErreurHA(Exception):
    pass


class HomeAssistant:
    """Le vrai client (REST + websocket). Les tests passent un faux qui a les mêmes méthodes."""

    def __init__(self, url: str, jeton: str):
        self.url = (url or "").rstrip("/")
        self.jeton = jeton or ""

    def relie(self) -> bool:
        return bool(self.url and self.jeton)

    # ------------------------------------------------------------------ REST
    def _rest(self, methode: str, chemin: str, corps=None, params: dict | None = None):
        url = self.url + chemin + (("?" + urllib.parse.urlencode(params)) if params else "")
        donnees = json.dumps(corps).encode() if corps is not None else None
        req = urllib.request.Request(url, data=donnees, method=methode,
                                     headers={"Authorization": f"Bearer {self.jeton}",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=DUREE_S) as r:     # noqa: S310 — adresse de la stack
                brut = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            raise ErreurHA(f"HTTP {exc.code} sur {chemin.split('?')[0]}") from exc
        except OSError as exc:
            raise ErreurHA(f"Home Assistant injoignable ({exc.__class__.__name__})") from exc
        return json.loads(brut) if brut else None

    def _ws(self, message: dict) -> dict:
        from websockets.sync.client import connect          # importé ici : inutile si HA n'est pas relié
        url = self.url.replace("http://", "ws://").replace("https://", "wss://") + "/api/websocket"
        try:
            with connect(url, open_timeout=DUREE_S, close_timeout=2) as ws:
                if json.loads(ws.recv(timeout=DUREE_S)).get("type") != "auth_required":
                    raise ErreurHA("websocket : accueil inattendu")
                ws.send(json.dumps({"type": "auth", "access_token": self.jeton}))
                if json.loads(ws.recv(timeout=DUREE_S)).get("type") != "auth_ok":
                    raise ErreurHA("websocket : jeton refusé")
                ws.send(json.dumps({"id": 1, **message}))
                while True:
                    rep = json.loads(ws.recv(timeout=DUREE_S))
                    if rep.get("id") == 1 and rep.get("type") == "result":
                        if not rep.get("success"):
                            err = rep.get("error") or {}
                            raise ErreurHA(f"websocket {message['type']} : {err.get('code', '')} "
                                           f"{err.get('message', '')}".strip())
                        return rep
        except ErreurHA:
            raise
        except Exception as exc:       # noqa: BLE001 — réseau, délai
            raise ErreurHA(f"websocket injoignable ({exc.__class__.__name__})") from exc

    # ------------------------------------------------------------------ calendrier
    def creer_evenement(self, calendrier: str, titre: str, description: str, arrivee: date, depart: date) -> None:
        self._rest("POST", "/api/services/calendar/create_event", {
            "entity_id": calendrier, "summary": titre, "description": description,
            "start_date": arrivee.isoformat(), "end_date": dates.fin_exclusive(depart).isoformat(),
        })

    def evenements(self, calendrier: str, debut: date, fin: date) -> list[dict]:
        rep = self._rest("GET", f"/api/calendars/{calendrier}",
                         params={"start": f"{debut.isoformat()}T00:00:00", "end": f"{fin.isoformat()}T00:00:00"})
        return rep if isinstance(rep, list) else []

    def modifier_evenement(self, calendrier: str, uid: str, titre: str, description: str, arrivee: date,
                           depart: date) -> None:
        self._ws({"type": "calendar/event/update", "entity_id": calendrier, "uid": uid, "event": {
            "summary": titre, "description": description,
            "dtstart": arrivee.isoformat(), "dtend": dates.fin_exclusive(depart).isoformat(),
        }})

    def supprimer_evenement(self, calendrier: str, uid: str) -> None:
        self._ws({"type": "calendar/event/delete", "entity_id": calendrier, "uid": uid})

    # ------------------------------------------------------------------ jetons d'invité
    def creer_jeton(self, utilisateur: str, nom: str, debut: str, fin: str, tableau: str) -> None:
        corps = {"username": utilisateur, "token_name": nom, "start_date": debut, "expiration_date": fin}
        if tableau:
            corps["dashboard"] = tableau
        self._rest("POST", "/api/services/ha_guest_mode/create_token", corps)

    def jetons(self) -> list[dict]:
        for ent in IMAGES_QR:
            try:
                etat = self._rest("GET", f"/api/states/{ent}")
            except ErreurHA:
                continue
            if isinstance(etat, dict):
                return list((etat.get("attributes") or {}).get("tokens") or [])
        raise ErreurHA("attribut tokens introuvable (ha_guest_mode installé ?)")

    # ------------------------------------------------------------------ essai léger (écran Connexion)
    def essai(self) -> tuple[bool, str]:
        try:
            self._rest("GET", "/api/")
            return True, "Home Assistant répond."
        except ErreurHA as exc:
            return False, str(exc)


def evenement_du_marqueur(evenements: list[dict], marqueur: str) -> dict | None:
    """L'évènement dont la description porte exactement le marqueur (ligne entière)."""
    for e in evenements:
        lignes = str(e.get("description") or "").splitlines()
        if marqueur in (l.strip() for l in lignes):
            return e
    return None


def jour_evenement(valeur) -> date | None:
    """start/end d'un évènement : {"date": …} ou {"dateTime": …} ou chaîne."""
    if isinstance(valeur, dict):
        valeur = valeur.get("date") or valeur.get("dateTime")
    try:
        return dates.jour(str(valeur)) if valeur else None
    except ValueError:
        return None
