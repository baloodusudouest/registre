import { api } from './api.js'
import { dateCourte } from './dates.ts'

// Soirées de Douze points, montrées pour information (0.15.0). Une panne de Douze points n'empêche jamais un écran de
// s'afficher : la lecture part à côté, et rend une liste vide avec un mot.
export async function lireSoirees() {
  try {
    return await api.get('/api/soirees')
  } catch (err) {
    return { soirees: [], relie: true, erreur: err.message, a_jour: false }
  }
}

/** Soirées dont le jour tombe du jour a au jour d inclus. */
export const soireesPendant = (soirees, a, d) => (soirees || []).filter((x) => x.date >= a && x.date <= d)

/** « 15 mai 2027, 21:00 » */
export const quandSoiree = (x) => dateCourte(x.date) + (x.heure ? `, ${x.heure}` : '')

/** Lignes de la frise : une seule en général ; deux soirées le même jour passent sur deux lignes. */
export function rangeesDeSoirees(soirees) {
  const rangees = []
  for (const x of soirees) {
    const libre = rangees.find((r) => r.every((y) => y.date !== x.date))
    if (libre) libre.push(x)
    else rangees.push([x])
  }
  return rangees
}
