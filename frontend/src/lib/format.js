// Dates à la française pour l'affichage. Les dates de l'API sont « AAAA-MM-JJ » (jour seul, départ inclus).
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
export function ecart(a, b) {
  return Math.round((jour(b) - jour(a)) / 86400000)
}
export function court(isoJour) {
  const d = jour(isoJour)
  return `${JOURS[d.getUTCDay()]} ${d.getUTCDate()} ${MOIS[d.getUTCMonth()]}`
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
export function periode(a, d) {
  const nuits = ecart(a, d) + 1
  return `${court(a)} → ${court(d)} (${nuits} jour${nuits > 1 ? 's' : ''})`
}
export function quand(horodatage) {
  if (!horodatage) return ''
  const d = new Date(horodatage)
  return d.toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}
export const ETATS = { reserve: 'Réservé', en_cours: 'En cours', termine: 'Terminé', annule: 'Annulé' }
export const QUOI = {
  cree: 'Séjour créé', dates_modifiees: 'Dates modifiées', raccourci: 'Séjour raccourci', annule: 'Séjour annulé',
  termine: 'Séjour terminé', en_cours: 'Arrivée du jour', arrivee: 'Arrivée notée', album: "Lien d'album",
  invites_modifies: 'Invités modifiés',
}
export const noms = (s) => s.invites.map((i) => i.nom).join(' & ')
