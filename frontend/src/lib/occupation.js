// Occupation des lits d'une chambre, pour le calendrier des dates (jours « AAAA-MM-JJ », départ inclus).
// Même règle que le serveur (sejours.lit_libre) : un séjour prend UN lit, du premier au dernier jour, et
// des dates ne sont possibles que si un même lit est libre sur toute la période. Le serveur vérifie toujours
// à l'enregistrement : le calendrier n'est qu'une aide (barrer, empêcher les clics impossibles).

/** Un lit (liste de {arrivee, depart}) est-il libre du jour a au jour d inclus ? */
export const libreSur = (occupations, a, d) => occupations.every((o) => d < o.arrivee || a > o.depart)

/**
 * Lits de la chambre, chacun avec ses occupations.
 * - sauf : séjour à ignorer (celui qu'on modifie) ;
 * - lit : ne garder que ce lit (un séjour existant ne change pas de lit) ;
 * - ajout : séjour pas encore créé (premier invité), posé sur le premier lit libre comme le fera le serveur.
 */
export function litsOccupes(sejours, chambre, nbLits, { sauf = '', lit = 0, ajout = null } = {}) {
  const lits = Array.from({ length: Math.max(1, nbLits || 1) }, () => [])
  for (const s of sejours || []) {
    if (s.chambre !== chambre || s.id === sauf) continue
    if (s.etat && s.etat !== 'reserve' && s.etat !== 'en_cours') continue
    const i = s.lit - 1
    if (i >= 0 && i < lits.length) lits[i].push({ arrivee: s.arrivee, depart: s.depart })
  }
  if (ajout?.arrivee && ajout?.depart) {
    const i = lits.findIndex((l) => libreSur(l, ajout.arrivee, ajout.depart))
    if (i >= 0) lits[i].push({ arrivee: ajout.arrivee, depart: ajout.depart })
  }
  return lit ? [lits[lit - 1] ?? []] : lits
}
