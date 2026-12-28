"""Réglages lus dans l'environnement du conteneur. Aucune valeur personnelle dans le code.

Variables d'installation seulement (les réglages d'usage vivent dans l'appli, écran Réglages) :
- MAISON_PASSWORD (commun, 12 caractères au moins), MAISON_JETON, ANNEAU_CLE, MAISON_LECTURE_SEULE ;
- REGISTRE_LECTURE_SEULE : forçage pour Registre seul (« oui » / « non ») ;
- REGISTRE_CODE_HOTE : code du compte hôte (≠ MAISON_PASSWORD ; vide = pas de compte hôte) ;
  REGISTRE_HOTE_NOM : nom affiché de l'hôte ; REGISTRE_MAITRE_NOM : nom affiché du maître ;
- REGISTRE_JETON_HA : jeton des adresses /ha/… (Home Assistant appelle Registre ; vide = porte fermée) ;
- REGISTRE_HA_URL, REGISTRE_HA_TOKEN : Registre appelle Home Assistant (vide = aucun appel) ; jeton d'un utilisateur
  NON administrateur (« registre ») : calendriers et création des jetons d'invité ;
- REGISTRE_HA_TOKEN_ADMIN : facultatif, jeton administrateur servant SEULEMENT à supprimer les jetons d'invité
  (vide = jetons « à supprimer » à la main dans l'onglet Guest) ;
- REGISTRE_GAZETTE_URL, REGISTRE_SILLAGE_URL, REGISTRE_CARNET_URL, REGISTRE_DOUZE_POINTS_URL : facultatives
  (défaut : annuaire de l'Anneau) ;
- REGISTRE_WIFI_SSID, REGISTRE_WIFI_MDP, REGISTRE_WIFI_SECURITE (« WPA » par défaut, ou « ouvert ») : le wifi de la
  maison, pour l'invitation et le porte-carte (choix du propriétaire du 11/12/2026) ; jamais écrit ailleurs que dans la stack ;
- REGISTRE_LIEN_INVITE_BASE : début du lien d'accès invité (adresse de Home Assistant sur le wifi de la maison) ;
- REGISTRE_DATA (défaut /data), REGISTRE_PORT (défaut 8090).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from . import maison

APPLI = "registre"


def _env(nom: str) -> str:
    return (os.environ.get(nom) or "").strip()


@dataclass(frozen=True)
class Config:
    password: str
    data: Path
    static: Path
    attente_connexion: bool = True   # délai anti-essais ; coupé dans les tests
    lecture_seule: bool = False
    origine_lecture_seule: str = ""
    code_hote: str = ""
    nom_hote: str = "Hôte"
    nom_maitre: str = "Maître"
    jeton_ha: str = ""
    ha_url: str = ""
    ha_token: str = ""
    ha_token_admin: str = ""
    gazette_url: str = ""
    sillage_url: str = ""
    carnet_url: str = ""
    douze_points_url: str = ""       # 0.15.0 : soirées lues pour information
    wifi_ssid: str = ""
    wifi_mdp: str = ""
    wifi_securite: str = "WPA"
    lien_invite_base: str = ""
    changelog: Path | None = None    # 0.13.0 : CHANGELOG.md lu par /api/changelog ; None = celui de l'image (main.CHANGELOG)


def charger() -> Config:
    mot_de_passe = maison.mot_de_passe()
    if len(mot_de_passe) < 12:
        raise SystemExit("MAISON_PASSWORD est absent ou trop court (12 caractères au moins) : "
                         "Registre ne démarre pas.")
    code = _env("REGISTRE_CODE_HOTE")
    if code and (len(code) < 8 or code == mot_de_passe):
        raise SystemExit("REGISTRE_CODE_HOTE : 8 caractères au moins, et différent de MAISON_PASSWORD.")
    return Config(
        password=mot_de_passe,
        data=Path(_env("REGISTRE_DATA") or "/data"),
        static=Path(__file__).parent / "static",
        lecture_seule=maison.lecture_seule("REGISTRE_LECTURE_SEULE"),
        origine_lecture_seule=maison.origine_lecture_seule("REGISTRE_LECTURE_SEULE"),
        code_hote=code,
        nom_hote=_env("REGISTRE_HOTE_NOM") or "Hôte",
        nom_maitre=_env("REGISTRE_MAITRE_NOM") or "Maître",
        jeton_ha=_env("REGISTRE_JETON_HA"),
        ha_url=_env("REGISTRE_HA_URL"),
        ha_token=_env("REGISTRE_HA_TOKEN"),
        ha_token_admin=_env("REGISTRE_HA_TOKEN_ADMIN"),
        gazette_url=_env("REGISTRE_GAZETTE_URL"),
        sillage_url=_env("REGISTRE_SILLAGE_URL"),
        carnet_url=_env("REGISTRE_CARNET_URL"),
        douze_points_url=_env("REGISTRE_DOUZE_POINTS_URL"),
        wifi_ssid=_env("REGISTRE_WIFI_SSID"),
        wifi_mdp=(os.environ.get("REGISTRE_WIFI_MDP") or ""),           # espaces gardés : c'est un mot de passe
        wifi_securite="ouvert" if _env("REGISTRE_WIFI_SECURITE").lower() in ("ouvert", "nopass", "aucune") else "WPA",
        lien_invite_base=_env("REGISTRE_LIEN_INVITE_BASE").rstrip("/"),
    )
