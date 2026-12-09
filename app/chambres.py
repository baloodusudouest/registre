"""Chambres de la maison, lues dans `/data/chambres.json` (posé à la main : jamais dans le dépôt public).

Format (liste) :
[
  {"cle": "bleue", "nom": "Chambre bleue", "lits": 2,
   "calendrier": "calendar.chambre_bleue", "tableau": "maison-hotes/bleue",
   "utilisateur_jeton": "Invités Bleue"}
]
- `cle` : minuscules, chiffres, tirets bas (sert dans les capteurs HA : sensor.registre_chambre_<cle>) ;
- `lits` : nombre de places (1 à 4, défaut 2) ;
- `calendrier` : calendrier local de HA recopié par Registre (vide : pas de recopie) ;
- `tableau` : tableau de bord ouvert par le jeton d'invité ; `utilisateur_jeton` : nom affiché du jeton.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

CLE = re.compile(r"^[a-z0-9_]{1,30}$")


@dataclass(frozen=True)
class Chambre:
    cle: str
    nom: str
    lits: int = 2
    calendrier: str = ""
    tableau: str = ""
    utilisateur_jeton: str = ""

    def public(self) -> dict:
        return asdict(self)


class Chambres:
    def __init__(self, chemin: str | Path):
        self.chemin = Path(chemin)
        self.erreur = ""
        self._liste: list[Chambre] = []
        self.recharger()

    def recharger(self) -> None:
        self.erreur = ""
        self._liste = []
        if not self.chemin.is_file():
            self.erreur = f"Fichier {self.chemin.name} absent du dossier de données : aucune chambre."
            return
        try:
            brut = json.loads(self.chemin.read_text(encoding="utf-8"))
            vues: set[str] = set()
            for c in brut:
                ch = Chambre(cle=str(c["cle"]), nom=str(c.get("nom") or c["cle"]), lits=int(c.get("lits", 2)),
                             calendrier=str(c.get("calendrier") or ""), tableau=str(c.get("tableau") or ""),
                             utilisateur_jeton=str(c.get("utilisateur_jeton") or ""))
                if not CLE.match(ch.cle) or ch.cle in vues or not 1 <= ch.lits <= 4:
                    raise ValueError(f"chambre « {ch.cle} » invalide ou en double")
                if ch.calendrier and not ch.calendrier.startswith("calendar."):
                    raise ValueError(f"calendrier de « {ch.cle} » : calendar.… attendu")
                vues.add(ch.cle)
                self._liste.append(ch)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self._liste = []
            self.erreur = f"{self.chemin.name} illisible : {exc}"

    def toutes(self) -> list[Chambre]:
        return list(self._liste)

    def get(self, cle: str) -> Chambre | None:
        return next((c for c in self._liste if c.cle == cle), None)
