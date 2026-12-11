"""Le VRAI client (app/ha.py) contre un petit serveur local qui répond comme le vrai HA de la sonde du 11/12/2026.

Vérifie ce qui part sur le fil : custom_token dans create_token, jeton administrateur seulement pour
list_users / delete_token, id entier retrouvé par l'uid, refus « unauthorized » au jeton non administrateur.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from websockets.sync.server import serve

from app.ha import ErreurHA, HomeAssistant

NON_ADMIN, ADMIN = "jeton-registre", "jeton-admin"


class Etat:
    def __init__(self):
        self.tokens = [{"id": 7, "uid": "manuel-1", "name": "Ami 07-08/12"}]
        self.corps_rest: list[dict] = []
        self.ws: list[tuple[str, str]] = []


@pytest.fixture
def faux_serveur():
    etat = Etat()

    class Rest(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _jeton(self):
            return self.headers.get("Authorization", "").removeprefix("Bearer ")

        def do_GET(self):
            code = 200 if self._jeton() in (NON_ADMIN, ADMIN) else 401
            self.send_response(code)
            self.end_headers()
            self.wfile.write(b'{"message": "API running."}')

        def do_POST(self):
            corps = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            etat.corps_rest.append(corps)
            uid = corps.get("custom_token")
            if corps.get("username") != "Invités Bleue" or any(t["uid"] == uid for t in etat.tokens):
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"400: Bad Request")
                return
            etat.tokens.append({"id": 100 + len(etat.tokens), "uid": uid, "name": corps["token_name"]})
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"[]")

    def ws(conn):
        conn.send(json.dumps({"type": "auth_required"}))
        jeton = json.loads(conn.recv())["access_token"]
        conn.send(json.dumps({"type": "auth_ok"}))
        msg = json.loads(conn.recv())
        etat.ws.append((msg["type"], jeton))
        if jeton != ADMIN:
            conn.send(json.dumps({"id": msg["id"], "type": "result", "success": False,
                                  "error": {"code": "unauthorized", "message": "Unauthorized"}}))
            return
        if msg["type"] == "ha_guest_mode/list_users":
            res = [{"name": "registre", "tokens": [dict(t) for t in etat.tokens]}]
        else:
            avant = len(etat.tokens)
            etat.tokens = [t for t in etat.tokens if t["id"] != msg["token_id"]]
            res = len(etat.tokens) < avant
        conn.send(json.dumps({"id": msg["id"], "type": "result", "success": True, "result": res}))

    http = ThreadingHTTPServer(("127.0.0.1", 0), Rest)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    wss = serve(ws, "127.0.0.1", 0)
    threading.Thread(target=wss.serve_forever, daemon=True).start()
    port_ws = wss.socket.getsockname()[1]
    # le client dérive l'adresse du websocket de l'adresse REST : on aiguille /api/websocket vers le serveur ws
    yield etat, f"http://127.0.0.1:{http.server_address[1]}", f"http://127.0.0.1:{port_ws}"
    http.shutdown()
    wss.shutdown()


def test_creation_avec_custom_token_et_refus(faux_serveur):
    etat, url, _ = faux_serveur
    ha = HomeAssistant(url, NON_ADMIN)
    ha.creer_jeton("Invités Bleue", "Chambre bleue 12-16/03 ABCDEF", "2027-03-12 00:00:00", "2027-03-16 23:59:59",
                   "invites/bleue", "registre-X-20270312-20270316")
    assert etat.corps_rest[-1] == {"username": "Invités Bleue", "token_name": "Chambre bleue 12-16/03 ABCDEF",
                                   "start_date": "2027-03-12 00:00:00", "expiration_date": "2027-03-16 23:59:59",
                                   "custom_token": "registre-X-20270312-20270316", "dashboard": "invites/bleue"}
    with pytest.raises(ErreurHA) as e:                 # custom_token déjà pris
        ha.creer_jeton("Invités Bleue", "x", "2027-03-12 00:00:00", "2027-03-16 23:59:59", "",
                       "registre-X-20270312-20270316")
    assert e.value.statut == 400
    with pytest.raises(ErreurHA) as e:                 # utilisateur inconnu
        ha.creer_jeton("Registre sonde", "x", "2027-03-12 00:00:00", "2027-03-16 23:59:59", "", "autre")
    assert e.value.statut == 400


def test_suppression_par_le_jeton_administrateur(faux_serveur):
    etat, url, url_ws = faux_serveur
    ha = HomeAssistant(url_ws, NON_ADMIN, ADMIN)
    etat.tokens.append({"id": 42, "uid": "registre-Y", "name": "Chambre bleue"})
    assert ha.peut_supprimer_jetons()
    assert ha.jeton_existe("registre-Y") is True
    assert ha.supprimer_jeton("registre-Y") is True
    assert ha.supprimer_jeton("registre-Y") is False   # déjà absent
    assert [t["uid"] for t in etat.tokens] == ["manuel-1"]      # jamais un jeton qui n'est pas de Registre
    assert {j for _, j in etat.ws} == {ADMIN}


def test_sans_jeton_administrateur(faux_serveur):
    _, _, url_ws = faux_serveur
    ha = HomeAssistant(url_ws, NON_ADMIN)
    assert not ha.peut_supprimer_jetons() and ha.jeton_existe("registre-Y") is None
    with pytest.raises(ErreurHA):
        ha.supprimer_jeton("registre-Y")


def test_jeton_administrateur_refuse(faux_serveur):
    _, _, url_ws = faux_serveur
    ha = HomeAssistant(url_ws, NON_ADMIN, NON_ADMIN)   # jeton « administrateur » qui n'en est pas un
    with pytest.raises(ErreurHA, match="unauthorized"):
        ha.supprimer_jeton("registre-Y")


def test_injoignable_sans_statut():
    ha = HomeAssistant("http://127.0.0.1:9", NON_ADMIN)
    with pytest.raises(ErreurHA) as e:
        ha.creer_jeton("Invités Bleue", "x", "a", "b", "", "u")
    assert e.value.statut is None
