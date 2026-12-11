"""Le cœur de Registre : les séjours, leur état, leur historique (dossier § 3.1).

Règles :
- un séjour occupe UN lit d'UNE chambre, du jour d'arrivée au jour de départ INCLUS ;
- états : reserve → en_cours → termine ; annule à tout moment avant la fin, toujours par un geste humain ;
  un séjour annule ou termine ne se rouvre jamais ;
- chaque changement : version + 1, une ligne d'historique (avant, après, auteur) et une annonce à chaque abonné
  (calendrier de HA, jetons, Gazette, Sillage, carnet) dans la même transaction ;
- jamais d'écrasement : deux séjours ne partagent jamais un jour sur le même lit ;
- séjour affiché d'une chambre : celui en cours (arrivée ≤ aujourd'hui ≤ départ), sinon le prochain.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from . import dates
from .base import Base, en_json, id_court, nouvel_id
from .chambres import Chambres

ETATS_VIVANTS = ("reserve", "en_cours")
ETATS_FINIS = ("termine", "annule")
AUTEURS = {"maitre", "hote", "carte_ha", "registre", "reprise"}
NOM_MAX = 80
JOURS_PREPARATION = 2          # « en préparation » : arrivée dans 2 jours au plus (règle de HA reprise)


class Refus(Exception):
    """Geste refusé (chambre pleine, séjour fini, dates impossibles…) : message lisible, renvoyé en 409/400."""

    def __init__(self, message: str, statut: int = 409):
        super().__init__(message)
        self.statut = statut


class Introuvable(Refus):
    def __init__(self, message: str = "Séjour introuvable."):
        super().__init__(message, 404)


def _iso_maintenant() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def nettoyer_invites(invites) -> list[dict]:
    """[{nom, personne_id}] : noms non vides, sans retour à la ligne, 80 caractères au plus ; au moins un invité."""
    propres = []
    for inv in invites or []:
        if not isinstance(inv, dict):
            raise Refus("Invité illisible.", 400)
        nom = " ".join(str(inv.get("nom") or "").split())[:NOM_MAX]
        if not nom:
            raise Refus("Chaque invité a un nom.", 400)
        pid = str(inv.get("personne_id") or "").strip()[:64]
        propres.append({"nom": nom, "personne_id": pid})
    if not propres:
        raise Refus("Un séjour a au moins un invité.", 400)
    if len(propres) > 4:
        raise Refus("Quatre invités au plus par séjour.", 400)
    return propres


class Registre:
    def __init__(self, base: Base, chambres: Chambres, annonces=None, horloge=None):
        self.base = base
        self.chambres = chambres
        self.annonces = annonces          # objet avec signaler(sejour_id, version) ; None dans quelques tests
        self.horloge = horloge

    # ------------------------------------------------------------------ lecture

    def aujourdhui(self) -> date:
        return dates.aujourdhui(self.horloge)

    def _ligne(self, sejour_id: str) -> dict:
        s = self.base.ligne("SELECT * FROM sejours WHERE id = ?", (sejour_id,))
        if not s:
            raise Introuvable()
        return s

    def _invites(self, sejour_id: str) -> list[dict]:
        return self.base.lignes("SELECT nom, personne_id FROM invites WHERE sejour_id = ? ORDER BY rang",
                                (sejour_id,))

    def sejour(self, sejour_id: str, complet: bool = False) -> dict:
        s = self._ligne(sejour_id)
        s["invites"] = self._invites(sejour_id)
        s["id_court"] = id_court(s["id"])
        ch = self.chambres.get(s["chambre"])
        s["chambre_nom"] = ch.nom if ch else s["chambre"]
        if complet:
            s["historique"] = [
                {**h, "avant": _lire_json(h["avant"]), "apres": _lire_json(h["apres"])}
                for h in self.base.lignes("SELECT quand, quoi, avant, apres, auteur FROM historique "
                                          "WHERE sejour_id = ? ORDER BY id", (sejour_id,))
            ]
            s["jetons"] = self.base.lignes("SELECT id, nom_jeton, debut, fin, etat, (uid != '') AS uid_connu "
                                           "FROM jetons WHERE sejour_id = ? ORDER BY id", (sejour_id,))
        return s

    def liste(self, depuis: date | None = None, etats=ETATS_VIVANTS) -> list[dict]:
        """Séjours dont le départ est à partir de `depuis` (défaut : aujourd'hui), dans les états donnés."""
        depuis = depuis or self.aujourdhui()
        marques = ",".join("?" * len(etats))
        ids = self.base.lignes(f"SELECT id FROM sejours WHERE depart >= ? AND etat IN ({marques}) "
                               "ORDER BY arrivee, chambre, lit", (depuis.isoformat(), *etats))
        return [self.sejour(r["id"]) for r in ids]

    def annonce(self, sejour_id: str) -> dict:
        """Ce qui part chez un abonné : la dernière version complète du séjour."""
        s = self.sejour(sejour_id)
        a = {k: s[k] for k in ("id", "version", "chambre", "chambre_nom", "lit", "arrivee", "depart", "etat",
                               "invites", "arrivee_detectee", "album")}
        # 0.4.0 : la personne d'Immich de chaque invité (lue chez carnet), pour Sillage et Gazette ; vide si inconnue
        immich_de = getattr(self, "immich_de", None)
        a["invites"] = [{**i, "immich_id": (immich_de(i["personne_id"]) if immich_de and i["personne_id"] else "")}
                        for i in a["invites"]]
        return a

    # ------------------------------------------------------------------ règles

    def _verifier_chambre_lit(self, chambre: str, lit: int | None):
        ch = self.chambres.get(chambre)
        if not ch:
            raise Refus(f"Chambre inconnue : {chambre}.", 400)
        if lit is not None and not 1 <= int(lit) <= ch.lits:
            raise Refus(f"La chambre {ch.nom} a {ch.lits} lit(s).", 400)
        return ch

    def _occupe(self, chambre: str, lit: int, arrivee: date, depart: date, sauf: str = "") -> dict | None:
        for s in self.base.lignes("SELECT id, arrivee, depart FROM sejours WHERE chambre = ? AND lit = ? "
                                  "AND etat IN ('reserve', 'en_cours') AND id != ?", (chambre, lit, sauf)):
            if dates.chevauchent(arrivee, depart, dates.jour(s["arrivee"]), dates.jour(s["depart"])):
                return s
        return None

    def lit_libre(self, chambre: str, arrivee: date, depart: date) -> int | None:
        ch = self._verifier_chambre_lit(chambre, None)
        for lit in range(1, ch.lits + 1):
            if not self._occupe(chambre, lit, arrivee, depart):
                return lit
        return None

    def _etat_du_jour(self, arrivee: date, depart: date) -> str:
        auj = self.aujourdhui()
        if depart < auj:
            return "termine"
        return "en_cours" if arrivee <= auj else "reserve"

    def _changer(self, cx, s: dict, quoi: str, champs: dict, auteur: str) -> dict:
        """Applique `champs` au séjour, version + 1, historique, annonces : tout dans la transaction `cx`."""
        if auteur not in AUTEURS:
            raise ValueError(f"auteur inconnu : {auteur}")
        avant = {k: s[k] for k in champs}
        version = s["version"] + 1
        sets = ", ".join(f"{k} = ?" for k in champs)
        cx.execute(f"UPDATE sejours SET {sets}, version = ?, maj_le = ? WHERE id = ?",
                   (*champs.values(), version, _iso_maintenant(), s["id"]))
        cx.execute("INSERT INTO historique (sejour_id, quand, quoi, avant, apres, auteur) VALUES (?, ?, ?, ?, ?, ?)",
                   (s["id"], _iso_maintenant(), quoi, en_json(avant), en_json(champs), auteur))
        if self.annonces:
            self.annonces.signaler(s["id"], version)
        return self.sejour(s["id"])

    # ------------------------------------------------------------------ gestes

    def creer(self, chambre: str, arrivee, depart, invites, auteur: str, lit: int | None = None,
              album: str = "", etat_force: str | None = None) -> dict:
        try:
            a, d = dates.jour(arrivee), dates.jour(depart)
            dates.verifier(a, d)
        except ValueError as exc:
            raise Refus(f"Dates impossibles : {exc}.", 400) from exc
        propres = nettoyer_invites(invites)
        ch = self._verifier_chambre_lit(chambre, lit)
        etat = etat_force or self._etat_du_jour(a, d)
        if etat == "termine" and not etat_force:
            raise Refus("Ce séjour est déjà fini : Registre ne garde pas encore les séjours passés (V2).", 400)
        with self.base.transaction() as cx:
            if lit is None:
                lit = self.lit_libre(chambre, a, d)
                if lit is None:
                    raise Refus(f"La chambre {ch.nom} n'a pas de lit libre du {dates.court(a)} au {dates.court(d)}.")
            elif self._occupe(chambre, int(lit), a, d):
                raise Refus(f"Le lit {lit} de la chambre {ch.nom} est déjà pris sur ces dates.")
            sid = nouvel_id()
            maintenant = _iso_maintenant()
            cx.execute("INSERT INTO sejours (id, chambre, lit, arrivee, depart, etat, version, album, cree_par, "
                       "cree_le, maj_le) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)",
                       (sid, chambre, int(lit), a.isoformat(), d.isoformat(), etat, str(album or "")[:500],
                        auteur, maintenant, maintenant))
            for rang, inv in enumerate(propres, 1):
                cx.execute("INSERT INTO invites (sejour_id, rang, personne_id, nom) VALUES (?, ?, ?, ?)",
                           (sid, rang, inv["personne_id"], inv["nom"]))
            cx.execute("INSERT INTO historique (sejour_id, quand, quoi, avant, apres, auteur) "
                       "VALUES (?, ?, 'cree', '{}', ?, ?)",
                       (sid, maintenant, en_json({"chambre": chambre, "lit": int(lit), "arrivee": a.isoformat(),
                                                  "depart": d.isoformat(), "invites": propres}), auteur))
            if self.annonces and auteur != "reprise":
                self.annonces.signaler(sid, 1)
            return self.sejour(sid)

    def modifier_dates(self, sejour_id: str, auteur: str, arrivee=None, depart=None,
                       version_attendue: int | None = None) -> dict:
        """Déplacer ou allonger (quoi = dates_modifiees), ou raccourcir (quoi = raccourci : même arrivée,
        départ plus tôt). L'identifiant ne change jamais."""
        with self.base.transaction() as cx:
            s = self._ligne(sejour_id)
            if s["etat"] in ETATS_FINIS:
                raise Refus("Ce séjour est fini : il ne se modifie plus.")
            if version_attendue is not None and int(version_attendue) != s["version"]:
                raise Refus("Le séjour a changé entre-temps : recharge la fiche.", 409)
            ancienne_a, ancienne_d = dates.jour(s["arrivee"]), dates.jour(s["depart"])
            try:
                a = dates.jour(arrivee) if arrivee else ancienne_a
                d = dates.jour(depart) if depart else ancienne_d
                dates.verifier(a, d)
            except ValueError as exc:
                raise Refus(f"Dates impossibles : {exc}.", 400) from exc
            if (a, d) == (ancienne_a, ancienne_d):
                return self.sejour(sejour_id)
            if s["etat"] == "en_cours" and a != ancienne_a:
                raise Refus("Le séjour a commencé : son arrivée ne bouge plus (raccourcir ou allonger le départ).")
            if d < self.aujourdhui() and s["etat"] == "en_cours":
                raise Refus("Départ dans le passé : utiliser « Séjour terminé ».")
            if self._occupe(s["chambre"], s["lit"], a, d, sauf=sejour_id):
                raise Refus("Ces dates prennent celles d'un autre séjour sur le même lit.")
            quoi = "raccourci" if a == ancienne_a and d < ancienne_d else "dates_modifiees"
            champs = {"arrivee": a.isoformat(), "depart": d.isoformat()}
            nouvel_etat = self._etat_du_jour(a, d)
            if nouvel_etat != s["etat"]:
                champs["etat"] = nouvel_etat
            return self._changer(cx, s, quoi, champs, auteur)

    def modifier_invites(self, sejour_id: str, auteur: str, invites) -> dict:
        propres = nettoyer_invites(invites)
        with self.base.transaction() as cx:
            s = self._ligne(sejour_id)
            if s["etat"] in ETATS_FINIS:
                raise Refus("Ce séjour est fini : il ne se modifie plus.")
            avant = self._invites(sejour_id)
            if avant == propres:
                return self.sejour(sejour_id)
            cx.execute("DELETE FROM invites WHERE sejour_id = ?", (sejour_id,))
            for rang, inv in enumerate(propres, 1):
                cx.execute("INSERT INTO invites (sejour_id, rang, personne_id, nom) VALUES (?, ?, ?, ?)",
                           (sejour_id, rang, inv["personne_id"], inv["nom"]))
            version = s["version"] + 1
            cx.execute("UPDATE sejours SET version = ?, maj_le = ? WHERE id = ?", (version, _iso_maintenant(),
                                                                                    sejour_id))
            cx.execute("INSERT INTO historique (sejour_id, quand, quoi, avant, apres, auteur) "
                       "VALUES (?, ?, 'invites_modifies', ?, ?, ?)",
                       (sejour_id, _iso_maintenant(), en_json({"invites": avant}), en_json({"invites": propres}),
                        auteur))
            if self.annonces:
                self.annonces.signaler(sejour_id, version)
            return self.sejour(sejour_id)

    def annuler(self, sejour_id: str, auteur: str) -> dict:
        if auteur in ("registre",):
            raise ValueError("une annulation est toujours un geste humain")
        with self.base.transaction() as cx:
            s = self._ligne(sejour_id)
            if s["etat"] in ETATS_FINIS:
                raise Refus("Ce séjour est déjà fini.")
            return self._changer(cx, s, "annule", {"etat": "annule"}, auteur)

    def terminer(self, sejour_id: str, auteur: str) -> dict:
        with self.base.transaction() as cx:
            s = self._ligne(sejour_id)
            if s["etat"] in ETATS_FINIS:
                raise Refus("Ce séjour est déjà fini.")
            if s["etat"] == "reserve":
                raise Refus("Le séjour n'a pas commencé : l'annuler plutôt.")
            return self._changer(cx, s, "termine", {"etat": "termine"}, auteur)

    def noter_arrivee(self, sejour_id: str, auteur: str, quand: str | None = None) -> dict:
        """1er scan dans la chambre (carte HA) ou geste dans Registre. Une seule fois."""
        with self.base.transaction() as cx:
            s = self._ligne(sejour_id)
            if s["etat"] != "en_cours":
                raise Refus("L'arrivée se note pendant le séjour seulement.")
            if s["arrivee_detectee"]:
                return self.sejour(sejour_id)
            return self._changer(cx, s, "arrivee", {"arrivee_detectee": quand or _iso_maintenant()}, auteur)

    def changer_album(self, sejour_id: str, auteur: str, album: str) -> dict:
        album = str(album or "").strip()[:500]
        if album and not album.startswith(("http://", "https://")):
            raise Refus("Lien d'album : adresse http(s) attendue.", 400)
        with self.base.transaction() as cx:
            s = self._ligne(sejour_id)
            if s["album"] == album:
                return self.sejour(sejour_id)
            return self._changer(cx, s, "album", {"album": album}, auteur)

    def passage_de_nuit(self) -> list[str]:
        """Après minuit (heure de Paris) : réservés dont l'arrivée est venue → en_cours ; en cours dont le départ
        est passé → termine. Rend les identifiants changés. Ne passe jamais rien à « annule »."""
        auj = self.aujourdhui().isoformat()
        changes = []
        for s in self.base.lignes("SELECT * FROM sejours WHERE etat IN ('reserve', 'en_cours') ORDER BY arrivee"):
            nouvel = "termine" if s["depart"] < auj else ("en_cours" if s["arrivee"] <= auj else "reserve")
            if nouvel != s["etat"]:
                with self.base.transaction() as cx:
                    actuel = self._ligne(s["id"])
                    if actuel["etat"] == s["etat"]:
                        self._changer(cx, actuel, nouvel, {"etat": nouvel}, "registre")
                        changes.append(s["id"])
        return changes

    def terminer_tous(self, auteur: str) -> list[str]:
        """Réglages (maître) : « Terminer tous les séjours en cours » (remplace le bouton de réinitialisation de HA)."""
        ids = [r["id"] for r in self.base.lignes("SELECT id FROM sejours WHERE etat = 'en_cours'")]
        for sid in ids:
            self.terminer(sid, auteur)
        return ids

    # ------------------------------------------------------------------ vue par chambre (capteurs de HA)

    def _affiche(self, sejours: list[dict]) -> dict | None:
        auj = self.aujourdhui().isoformat()
        en_cours = [s for s in sejours if s["arrivee"] <= auj <= s["depart"]]
        if en_cours:
            return sorted(en_cours, key=lambda s: (s["arrivee"], s["lit"]))[0]
        futurs = sorted((s for s in sejours if s["arrivee"] > auj), key=lambda s: (s["arrivee"], s["lit"]))
        return futurs[0] if futurs else None

    def habitue(self, personne_id: str, sauf: str = "") -> bool:
        """Un habitué : une personne (personne_id de carnet) qui a déjà au moins un séjour terminé."""
        if not personne_id:
            return False
        return bool(self.base.ligne("SELECT 1 FROM invites i JOIN sejours s ON s.id = i.sejour_id "
                                    "WHERE i.personne_id = ? AND s.etat = 'termine' AND s.id != ? LIMIT 1",
                                    (personne_id, sauf)))

    def etat_maison(self) -> dict:
        """Ce que lit Home Assistant (GET /ha/etat) : un bloc par chambre, le mode maison d'hôte."""
        auj = self.aujourdhui()
        vivants = self.liste(depuis=auj)
        chambres = {}
        maison_hote = False
        for ch in self.chambres.toutes():
            siens = [s for s in vivants if s["chambre"] == ch.cle]
            affiche = self._affiche(siens)
            lits = {}
            for lit in range(1, ch.lits + 1):
                s_lit = self._affiche([s for s in siens if s["lit"] == lit])
                lits[str(lit)] = _resume(s_lit, self) if s_lit else None
            if affiche is None:
                etat = "libre"
            elif affiche["arrivee"] <= auj.isoformat():
                etat = "occupee" if any(s["arrivee_detectee"] for s in siens
                                        if s["arrivee"] <= auj.isoformat() <= s["depart"]) else "en_preparation"
            elif dates.jour(affiche["arrivee"]) - auj <= timedelta(days=JOURS_PREPARATION):
                etat = "en_preparation"
            else:
                etat = "reservee"
            occupee_aujourdhui = any(s["arrivee"] <= auj.isoformat() <= s["depart"] for s in siens)
            maison_hote = maison_hote or occupee_aujourdhui
            affiches = [s for s in siens if affiche and s["arrivee"] <= affiche["depart"]
                        and affiche["arrivee"] <= s["depart"]]
            chambres[ch.cle] = {
                "nom": ch.nom,
                "etat": etat,
                "occupee_aujourdhui": occupee_aujourdhui,
                "sejour": _resume(affiche, self) if affiche else None,
                "invites": [{**inv, "lit": s["lit"], "sejour_id": s["id"],
                             "habitue": self.habitue(inv["personne_id"], s["id"])}
                            for s in sorted(affiches, key=lambda x: x["lit"]) for inv in s["invites"]],
                "lits": lits,
                "prochain": next((_resume(s, self) for s in sorted(siens, key=lambda x: x["arrivee"])
                                  if affiche and s["arrivee"] > affiche["depart"]), None),
                "depart_aujourdhui": any(s["depart"] == auj.isoformat() for s in siens),
            }
        return {"aujourdhui": auj.isoformat(), "maison_hote": maison_hote, "chambres": chambres}


def _resume(s: dict, registre: Registre) -> dict:
    return {"id": s["id"], "id_court": s["id_court"], "lit": s["lit"], "arrivee": s["arrivee"], "depart": s["depart"],
            "etat": s["etat"], "version": s["version"], "arrivee_detectee": s["arrivee_detectee"],
            "album": s["album"], "invites": s["invites"],
            "noms": " & ".join(i["nom"] for i in s["invites"])}


def _lire_json(texte: str):
    import json
    try:
        return json.loads(texte)
    except (TypeError, ValueError):
        return {}
