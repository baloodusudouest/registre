"""Listes repliables (socle 0.15.0, revues en 0.17.0 ; Registre 0.12.0, 0.13.0) : une liste de plus de 5 éléments est repliée au départ, ouverte jusqu'à 5,
s'ouvre au clic, et l'appli n'en garde aucune mémoire. Maison de démonstration, aucun réseau, PC et iPhone."""
from __future__ import annotations

import pytest

from tests.test_ecran import TAILLES, _controler, _ouvrir, adresse, navigateur  # noqa: F401 (fixtures du module d'écran)


def _creer(ctx, adresse, n, annee, nom):
    """n séjours d'une nuit dans la chambre jaune (un lit), espacés de trois jours : tous « à venir »."""
    for i in range(n):
        r = ctx.request.post(f"{adresse}/api/sejours", data={
            "chambre": "jaune", "arrivee": f"{annee}-06-{1 + 3 * i:02d}", "depart": f"{annee}-06-{2 + 3 * i:02d}",
            "invites": [{"nom": f"{nom} {i + 1}", "personne_id": f"p-{annee}-{i + 1}"}]})
        assert r.ok, r.text()


@pytest.mark.parametrize("taille", ["pc", "iphone"])
def test_liste_de_plus_de_5_sejours_repliee_au_depart(navigateur, adresse, taille):  # noqa: F811
    ctx, page, erreurs = _ouvrir(navigateur, adresse, taille, None)
    try:
        _creer(ctx, adresse, 6, 2031 if taille == "pc" else 2032, f"Liste {taille}")
        page.goto(adresse + "/#/sejours")
        page.reload()
        page.get_by_role("heading", name="Séjours", exact=True).wait_for()

        def liste():
            return page.locator("details[data-repliable]", has=page.locator("summary span.truncate", has_text="En cours et à venir")).first

        liste().wait_for()
        assert int(liste().locator("summary [aria-label$='éléments']").inner_text()) > 5
        assert not liste().evaluate("(d) => d.open")                              # plus de 5 : repliée au départ
        assert not liste().get_by_role("link", name=f"Liste {taille} 1", exact=False).is_visible()
        liste().locator("summary").click()
        assert liste().evaluate("(d) => d.open")
        liste().get_by_role("link", name=f"Liste {taille} 1", exact=False).wait_for(state="visible")
        _controler(page, erreurs, f"{taille}-liste-depliee")
        liste().locator("summary").click()
        assert not liste().evaluate("(d) => d.open")
        liste().locator("summary").click()                                         # rouverte, puis rechargement : aucune mémoire
        page.reload()
        liste().wait_for()
        assert not liste().evaluate("(d) => d.open")
        # ouverte jusqu'à 5 : la frise et les autres listes courtes restent ouvertes
        for d in page.locator("details[data-repliable]").all():
            n = int(d.locator("summary [aria-label$='élément'], summary [aria-label$='éléments']").first.inner_text())
            assert d.evaluate("(e) => e.open") == (n <= 5)
    finally:
        ctx.close()
