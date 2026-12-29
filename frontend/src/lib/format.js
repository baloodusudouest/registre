import { dateCourte, nuits, libelleNuits } from './dates.ts'

// Dates à la française pour l'affichage (les formats d'écran viennent de dates.ts, commun aux applis). Les dates de l'API sont « AAAA-MM-JJ » (jour seul, départ inclus).
const JOURS = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.']
const MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.']

export function jour(iso) {
  const [a, m, j] = iso.split('-').map(Number)
  return new Date(Date.UTC(a, m - 1, j))
}
export function iso(d) {
  return d.toISOString().slice(0, 10)
}
export function ajouter(isoJour, n) {
  const d = jour(isoJour)
  d.setUTCDate(d.getUTCDate() + n)
  return iso(d)
}
// 0.10.0 : lundi de la semaine du jour donné (la frise est calée du lundi au dimanche)
export function lundi(isoJour) {
  const n = jour(isoJour).getUTCDay()
  return ajouter(isoJour, -((n + 6) % 7))
}
export function ecart(a, b) {
  return Math.round((jour(b) - jour(a)) / 86400000)
}
export function nomJour(isoJour) {
  return JOURS[jour(isoJour).getUTCDay()].slice(0, 2)
}
export function numero(isoJour) {
  return jour(isoJour).getUTCDate()
}
export function mois(isoJour) {
  return MOIS[jour(isoJour).getUTCMonth()]
}
// Durée d'un séjour en NUITS (le départ est le dernier jour, inclus : du 10 au 11, c'est 1 nuit). Une arrivée et un départ le
// même jour : « dans la journée ». Jamais « 2 j » : l'ancien affichage comptait les jours et non les nuits.
export function duree(a, d) {
  const n = nuits(a, d)
  return n === 0 ? 'dans la journée' : libelleNuits(n)
}
// « 10 déc. 2026 → 11 déc. 2026 · 1 nuit » : le même format partout (format.md § 11), jamais « 10/12/26 » ni « 2026-12-10 »
export function periode(a, d) {
  return `${dateCourte(a)} → ${dateCourte(d)} · ${duree(a, d)}`
}
export function annee(isoJour) {
  return Number(isoJour.slice(0, 4))
}
export const ETATS = { reserve: 'Réservé', en_cours: 'En cours', termine: 'Terminé', annule: 'Annulé' }
export const QUOI = {
  cree: 'Séjour créé', dates_modifiees: 'Dates modifiées', raccourci: 'Séjour raccourci', annule: 'Séjour annulé',
  termine: 'Séjour terminé', en_cours: 'Arrivée du jour', arrivee: 'Arrivée notée', album: "Lien d'album",
  invites_modifies: 'Invités modifiés', chambre_changee: 'Chambre changée', modifie: 'Séjour modifié', test: 'Marqué comme test', test_retire: 'Marque « test » retirée',
  invite_rattache: 'Invité relié à carnet', dates_corrigees: 'Dates corrigées', n_a_pas_eu_lieu: "N'a pas eu lieu",
}
export const noms = (s) => s.invites.map((i) => i.nom).join(' & ')
// Le nom d'un jeton d'accès se termine par le repère court du séjour (« … déc. 7PZKER ») : un identifiant brut, jamais montré
export const sansRepere = (nom) => String(nom || '').replace(/\s+[0-9A-Z]{6}$/, '')
