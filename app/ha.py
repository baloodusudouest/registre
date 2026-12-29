"""Client de Home Assistant : la seule partie de Registre qui dépend du comportement réel de HA.

Recalé le 11/12/2026 sur la sonde lancée contre le vrai Home Assistant (2026.12.2, ha_guest_mode 1.28 ;
note du coffre « Registre — sonde de Home Assistant ») :

- calendrier (jeton REGISTRE_HA_TOKEN, utilisateur NON administrateur : suffisant) :
  création par l'API REST (calendar.create_event, journée entière, fin exclusive) ; recherche par le marqueur
  « registre:<id> » dans la description (GET /api/calendars/<entité>), jamais par le titre ; modification et
  suppression par le websocket (calendar/event/update garde l'uid ; calendar/event/delete d'un uid inconnu
  répond « failed ») ;
- jetons d'invité, création (même jeton non administrateur : suffisant) : ha_guest_mode.create_token (REST)
  avec custom_token = identifiant choisi par Registre, gardé tel quel comme uid ; « username » est le NOM
  AFFICHÉ d'un utilisateur existant de HA (sinon HTTP 400) ; un custom_token déjà pris répond aussi HTTP 400 ;
- jetons d'invité, suppression (jeton REGISTRE_HA_TOKEN_ADMIN, administrateur, choix du propriétaire du 11/12/2026) :
  ha_guest_mode/list_users (websocket) donne l'« id » entier de chaque jeton, ha_guest_mode/delete_token le
  supprime (id inconnu : result false). Les deux sont refusés à un utilisateur non administrateur. Sans jeton
  administrateur, les jetons restent « à supprimer » à la main dans l'onglet Guest ;
- l'attribut « tokens » de l'image du QR code n'est pas complet pour un utilisateur non administrateur
  (5 jetons vus sur 21) : Registre ne s'en sert plus pour retrouver ses jetons ;
- REGISTRE_HA_URL vide : aucun appel (relie() faux).
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from . import dates

DUREE_S = 15


class ErreurHA(Exception):
    """Échec d'un appel. `statut` : code HTTP quand HA a répondu (400 = refus net), None sinon (réseau, délai)."""

    def __init__(self, message: str, statut: int | None = None):
        super().__init__(message)
        self.statut = statut


class HomeAssistant:
    """Le vrai client (REST + websocket). Les tests passent un faux qui a les mêmes méthodes."""

    def __init__(self, url: str, jeton: str, jeton_admin: str = ""):
        self.url = (url or "").rstrip("/")
        self.jeton = jeton or ""
        self.jeton_admin = jeton_admin or ""

    def relie(self) -> bool:
        return bool(self.url and self.jeton)

    def peut_supprimer_jetons(self) -> bool:
        return bool(self.url and self.jeton_admin)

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
            raise ErreurHA(f"HTTP {exc.code} sur {chemin.split('?')[0]}", statut=exc.code) from exc
        except OSError as exc:
            raise ErreurHA(f"Home Assistant injoignable ({exc.__class__.__name__})") from exc
        return json.loads(brut) if brut else None

    def _ws(self, message: dict, jeton: str | None = None) -> dict:
        from websockets.sync.client import connect          # importé ici : inutile si HA n'est pas relié
        url = self.url.replace("http://", "ws://").replace("https://", "wss://") + "/api/websocket"
        try:
            with connect(url, open_timeout=DUREE_S, close_timeout=2) as ws:
                if json.loads(ws.recv(timeout=DUREE_S)).get("type") != "auth_required":
                    raise ErreurHA("websocket : accueil inattendu")
                ws.send(json.dumps({"type": "auth", "access_token": jeton or self.jeton}))
                if json.loads(ws.recv(timeout=DUREE_S)).get("type") != "auth_ok":
                    raise ErreurHA("websocket : jeton refusé")
                ws.send(json.dumps({"id": 1, **message}))
                while True:
                    rep = json.loads(ws.recv(timeout=DUREE_S))
                    if rep.get("id") == 1 and rep.get("type") == "result":
                        if not rep.get("success"):
                            err = rep.get("error") or {}
                            raise ErreurHA(f"websocket {message['type']} : {err.get('code', '')} "
                                           f"{err.get('message', '')}".strip(), statut=400)
                        return rep
        except ErreurHA:
            raise
        except Exception as exc:       # noqa: BLE001 — réseau, délai
            raise ErreurHA(f"websocket injoignable ({exc.__class__.__name__})") from exc

    # ------------------------------------------------------------------ calendrier
    def creer_evenement(self, calendrier: str, titre: str, description: str, arrivee: date, depart: date,
                        location: str = "") -> None:
        corps = {"entity_id": calendrier, "summary": titre, "description": description,
                 "start_date": arrivee.isoformat(), "end_date": dates.fin_exclusive(depart).isoformat()}
        if location:
            corps["location"] = location
        self._rest("POST", "/api/services/calendar/create_event", corps)

    def evenements(self, calendrier: str, debut: date, fin: date) -> list[dict]:
        rep = self._rest("GET", f"/api/calendars/{calendrier}",
                         params={"start": f"{debut.isoformat()}T00:00:00", "end": f"{fin.isoformat()}T00:00:00"})
        return rep if isinstance(rep, list) else []

    def modifier_evenement(self, calendrier: str, uid: str, titre: str, description: str, arrivee: date,
                           depart: date, location: str = "") -> None:
        """Met à jour un évènement en journée entière. `location` : recopié tel que lu (0.7.0) pour que la mise à
        jour ne l'efface pas ; omis s'il est vide."""
        evenement = {"summary": titre, "description": description,
                     "dtstart": arrivee.isoformat(), "dtend": dates.fin_exclusive(depart).isoformat()}
        if location:
            evenement["location"] = location
        self._ws({"type": "calendar/event/update", "entity_id": calendrier, "uid": uid, "event": evenement})

    def supprimer_evenement(self, calendrier: str, uid: str) -> None:
        self._ws({"type": "calendar/event/delete", "entity_id": calendrier, "uid": uid})

    # ------------------------------------------------------------------ jetons d'invité
    def creer_jeton(self, utilisateur: str, nom: str, debut: str, fin: str, tableau: str, uid: str) -> None:
        """uid : custom_token choisi par Registre (1 à 128 caractères [A-Za-z0-9_-]), gardé tel quel par HA."""
        corps = {"username": utilisateur, "token_name": nom, "start_date": debut, "expiration_date": fin,
                 "custom_token": uid}
        if tableau:
            corps["dashboard"] = tableau
        self._rest("POST", "/api/services/ha_guest_mode/create_token", corps)

    def _jetons_admin(self) -> list[dict]:
        """Tous les jetons de ha_guest_mode, avec leur « id » entier (websocket, administrateur)."""
        rep = self._ws({"type": "ha_guest_mode/list_users"}, jeton=self.jeton_admin)
        sortie = []
        for u in rep.get("result") or []:
            for t in (u.get("tokens") or []) if isinstance(u, dict) else []:
                if isinstance(t, dict):
                    sortie.append(t)
        return sortie

    def jeton_de_chambre(self, utilisateur: str, nom_chambre: str, arrivee: date, depart: date,
                         exclus=()) -> dict | None:
        """0.7.0 (reprise) : un jeton d'invité déjà présent dans HA pour cet utilisateur et exactement ces jours
        (jeton administrateur, `list_users`). Rend {"uid", "nom"} ou None. Jamais essayé sur le vrai HA : les champs
        lus sont ceux de l'attribut « tokens » (name, user, start_date, end_date, uid)."""
        if not self.peut_supprimer_jetons():
            return None
        for t in self._jetons_admin():
            uid = str(t.get("uid") or "")
            if not uid or uid in exclus:
                continue
            proprietaire = str(t.get("user") or t.get("username") or "")
            if proprietaire and proprietaire != utilisateur:
                continue
            if not proprietaire and nom_chambre not in str(t.get("name") or ""):
                continue
            if dates.jours_du_jeton(str(t.get("start_date") or ""), str(t.get("end_date") or "")) == (arrivee, depart):
                return {"uid": uid, "nom": str(t.get("name") or "")}
        return None

    def jeton_existe(self, uid: str) -> bool | None:
        """Vrai / faux si on peut le savoir (jeton administrateur), None sinon."""
        if not self.peut_supprimer_jetons():
            return None
        return any(str(t.get("uid")) == uid for t in self._jetons_admin())

    def supprimer_jeton(self, uid: str) -> bool:
        """Supprime le jeton d'invité d'uid donné. Faux s'il n'existait déjà plus."""
        if not self.peut_supprimer_jetons():
            raise ErreurHA("aucun jeton administrateur n'est réglé dans la stack : suppression à la main")
        cible = next((t for t in self._jetons_admin() if str(t.get("uid")) == uid), None)
        if cible is None or not isinstance(cible.get("id"), int):
            return False
        rep = self._ws({"type": "ha_guest_mode/delete_token", "token_id": cible["id"]}, jeton=self.jeton_admin)
        return rep.get("result") is True

    # ------------------------------------------------------------------ essai léger (écran Connexion)
    def essai(self) -> tuple[bool, str]:
        try:
            self._rest("GET", "/api/")
        except ErreurHA as exc:
            return False, str(exc)
        if not self.jeton_admin:
            return True, "Home Assistant répond. Pas de jeton administrateur : jetons d'invité à supprimer à la main."
        try:
            self._jetons_admin()
        except ErreurHA as exc:
            return False, f"Home Assistant répond, mais le jeton administrateur est refusé ({exc})."
        return True, "Home Assistant répond ; le jeton administrateur peut supprimer les jetons d'invité."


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


def poser_marqueur(ha, calendrier: str, ev: dict, sejour_id: str) -> str:
    """Fonction DÉDIÉE au marqueur « registre:<id> » sur un ancien évènement (reprise, 0.7.0). Rend :
    « pose » (écrit), « deja » (déjà là), « repete » (série répétée : jamais touchée), « heure » (évènement à
    heure donnée : le type de date ne change jamais, rien n'est écrit).
    Garde le titre tel quel, ajoute UNE ligne à la description (celle d'origine reste), repasse les mêmes dates en
    journée entière. Peut lever ErreurHA (l'appelant le note et continue : le marqueur n'est qu'un second contrôle)."""
    if ev.get("rrule") or ev.get("recurrence_id"):
        return "repete"
    marq = f"registre:{sejour_id}"
    description = str(ev.get("description") or "")
    if marq in (l.strip() for l in description.splitlines()):
        return "deja"
    debut, fin = ev.get("start"), ev.get("end")
    if not (isinstance(debut, dict) and "date" in debut and isinstance(fin, dict) and "date" in fin):
        return "heure"
    a, f = jour_evenement(debut), jour_evenement(fin)
    if a is None or f is None or not ev.get("uid"):
        return "heure"
    nouvelle = (description.rstrip("\n") + "\n" if description.strip() else "") + marq
    ha.modifier_evenement(calendrier, ev["uid"], str(ev.get("summary") or ""), nouvelle, a, dates.depart_inclus(f),
                          location=str(ev.get("location") or ""))
    return "pose"
