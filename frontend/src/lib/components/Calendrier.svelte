<script>
  // Dates d'un séjour en deux clics : on ouvre le calendrier (champ Arrivée ou Départ), on clique le jour
  // d'arrivée, puis le dernier jour ; le calendrier se referme. Un clic avant l'arrivée recommence l'arrivée.
  // Jours barrés : tous les lits de la chambre sont pris ce jour-là. Après l'arrivée, les jours de départ
  // impossibles (aucun lit libre sur toute la période) sont grisés. Deux mois sur un cadre large, un sur iPhone.
  // Le serveur revérifie à l'enregistrement : le calendrier n'est qu'une aide.
  import ChevronLeft from '@lucide/svelte/icons/chevron-left'
  import ChevronRight from '@lucide/svelte/icons/chevron-right'
  import { libreSur } from '$lib/occupation.js'
  import { periode } from '$lib/format.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import { dateCourte } from '$lib/dates.ts'
  import { quandSoiree, soireesPendant } from '$lib/soirees.js'

  let {
    arrivee = $bindable(''),
    depart = $bindable(''),
    lits = [[]],                       // occupations par lit (litsOccupes)
    min = '',                          // premier jour possible (aujourd'hui)
    arriveeFixe = false,               // séjour commencé : seul le départ bouge
    libelleArrivee = 'Arrivée',
    libelleDepart = 'Départ (dernier jour)',
    id = 'dates',
    soirees = [],                      // 0.15.0 : soirées de Douze points (un point sous le jour, pour information)
  } = $props()

  let ouvert = $state(false)
  let phase = $state('arrivee')        // 'arrivee' | 'depart'
  let survol = $state('')
  let vue = $state('')                 // premier jour du premier mois affiché

  const champ = 'w-full justify-start tabular-nums'
  const JOURS = ['lu', 'ma', 'me', 'je', 've', 'sa', 'di']

  const debutMois = (j) => j.slice(0, 8) + '01'
  function moisPlus(j, n) {
    const [a, m] = j.split('-').map(Number)
    const d = new Date(Date.UTC(a, m - 1 + n, 1))
    return d.toISOString().slice(0, 10)
  }
  const date = (j) => { const [a, m, d] = j.split('-').map(Number); return new Date(Date.UTC(a, m - 1, d)) }
  const titre = (j) => date(j).toLocaleDateString('fr-FR', { month: 'long', year: 'numeric', timeZone: 'UTC' })
  const long = (j) => date(j).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })
  const affiche = (j) => (j ? dateCourte(j) : 'Choisir')

  /** Semaines (lundi d'abord) du mois commençant à `premier` ; '' pour les cases hors du mois. */
  function semaines(premier) {
    const d = date(premier)
    const decalage = (d.getUTCDay() + 6) % 7
    const cases = Array(decalage).fill('')
    const mois = d.getUTCMonth()
    while (d.getUTCMonth() === mois) {
      cases.push(d.toISOString().slice(0, 10))
      d.setUTCDate(d.getUTCDate() + 1)
    }
    while (cases.length % 7) cases.push('')
    return Array.from({ length: cases.length / 7 }, (_, i) => cases.slice(i * 7, i * 7 + 7))
  }

  const soireesDu = (j) => soirees.filter((x) => x.date === j)
  const pendant = $derived(arrivee && depart ? soireesPendant(soirees, arrivee, depart) : [])

  const complet = (j) => !lits.some((l) => libreSur(l, j, j))
  const arrivable = (j) => !arriveeFixe && (!min || j >= min) && !complet(j)
  const departOk = (j) => !!arrivee && j >= arrivee && (!min || j >= min) && lits.some((l) => libreSur(l, arrivee, j))

  function possible(j) {
    if (phase === 'arrivee') return arrivable(j)
    return departOk(j) || (j < arrivee && arrivable(j))
  }

  const finTrace = $derived(phase === 'depart' && survol && departOk(survol) ? survol : depart)
  const dans = (j) => !!arrivee && !!finTrace && j >= arrivee && j <= finTrace

  function ouvrir(p) {
    phase = arriveeFixe || (p === 'depart' && arrivee) ? 'depart' : 'arrivee'
    if (ouvert && p === phase) { ouvert = false; return }
    vue = debutMois((phase === 'depart' ? depart || arrivee : arrivee) || min || new Date().toISOString().slice(0, 10))
    survol = ''
    ouvert = true
  }

  function choisir(j) {
    if (!possible(j)) return
    if (phase === 'arrivee' || j < arrivee) {
      arrivee = j
      depart = ''
      phase = 'depart'
      return
    }
    depart = j
    ouvert = false
  }

  const avantMin = $derived(!!min && vue <= debutMois(min) && (!arrivee || vue <= debutMois(arrivee)))

  function touche(e) {
    if (e.key === 'Escape' && ouvert) { e.stopPropagation(); ouvert = false }
  }
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="flex flex-col gap-2 @container" onkeydown={touche}>
  <div class="grid gap-3 sm:grid-cols-2">
    <div class="flex flex-col gap-1 text-secondaire">
      <label for={`${id}-arrivee`}>{libelleArrivee}</label>
      <Button id={`${id}-arrivee`} variant="outline" class={champ} disabled={arriveeFixe}
        aria-expanded={ouvert && phase === 'arrivee'} data-valeur={arrivee} onclick={() => ouvrir('arrivee')}>
        {affiche(arrivee)}</Button>
    </div>
    <div class="flex flex-col gap-1 text-secondaire">
      <label for={`${id}-depart`}>{libelleDepart}</label>
      <Button id={`${id}-depart`} variant="outline" class={champ}
        aria-expanded={ouvert && phase === 'depart'} data-valeur={depart} onclick={() => ouvrir('depart')}>
        {affiche(depart)}</Button>
    </div>
  </div>

  {#if ouvert}
    <div class="rounded-xl border bg-background/40 p-3" data-calendrier={id}>
      <p class="mb-2 text-secondaire" aria-live="polite">
        {#if phase === 'arrivee'}Clique le jour d'arrivée.
        {:else}Clique le dernier jour{arrivee ? ` (arrivée ${affiche(arrivee)})` : ''}.{/if}
      </p>
      <div class="flex items-start gap-6">
        {#each [0, 1] as n}
          {@const premier = moisPlus(vue, n)}
          <div class={n === 1 ? 'hidden @[34rem]:block' : ''} data-mois={premier.slice(0, 7)}>
            <div class="mb-2 flex h-8 items-center justify-between">
              {#if n === 0}
                <Button variant="ghost" size="icon-sm" class="border-transparent"
                  aria-label="Mois précédent" disabled={avantMin} onclick={() => (vue = moisPlus(vue, -1))}>
                  <ChevronLeft class="size-4" aria-hidden="true" /></Button>
              {:else}<span class="size-8"></span>{/if}
              <span class="text-secondaire font-medium first-letter:uppercase">{titre(premier)}</span>
              <Button variant="ghost" size="icon-sm" class={`border-transparent ${n === 0 ? '@[34rem]:invisible' : ''}`}
                aria-label="Mois suivant" onclick={() => (vue = moisPlus(vue, 1))}>
                <ChevronRight class="size-4" aria-hidden="true" /></Button>
            </div>
            <table class="border-collapse" role="grid">
              <thead><tr>{#each JOURS as j}<th class="size-9 text-petit font-normal text-muted-foreground" scope="col">{j}</th>{/each}</tr></thead>
              <tbody>
                {#each semaines(premier) as semaine}
                  <tr>
                    {#each semaine as j}
                      <td class="p-0">
                        {#if j}
                          {@const plein = complet(j)}
                          {@const bord = j === arrivee || j === finTrace}
                          {@const soir = soireesDu(j)}
                          <Button variant="ghost" data-jour={j} data-complet={plein ? 'oui' : null}
                            aria-label={long(j) + (plein ? ', complet' : '') + soir.map((x) => `, soirée : ${x.nom}`).join('')}
                            data-soiree={soir.length ? 'oui' : null} title={soir.map((x) => x.nom).join(', ') || null} aria-pressed={bord} data-selection="propre"
                            disabled={!possible(j) && !bord}
                            onmouseenter={() => (survol = j)} onmouseleave={() => (survol = '')}
                            onclick={() => choisir(j)}
                            class={['relative size-9 border-transparent px-0 tabular-nums',
                              bord ? 'bg-primary font-medium text-primary-foreground hover:bg-primary'
                                : dans(j) ? 'bg-primary/25 rounded-md' : '',
                              plein && !bord ? 'text-muted-foreground line-through' : '',
                              !possible(j) && !bord ? 'cursor-not-allowed opacity-35' : ''].join(' ')}>
                            {Number(j.slice(8))}{#if soir.length}<span class="absolute bottom-0.5 left-1/2 size-1.5 -translate-x-1/2 rounded-full bg-current" aria-hidden="true"></span>{/if}</Button>
                        {/if}
                      </td>
                    {/each}
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
        {/each}
      </div>
      <p class="mt-2 text-petit text-muted-foreground">Jours barrés : chambre complète.{#if soirees.length}{' '}Un point : une soirée Douze points.{/if} Échap pour fermer.</p>
    </div>
  {/if}

  {#if arrivee && depart && !ouvert}
    <p class="text-petit text-muted-foreground">{periode(arrivee, depart)}</p>
    {#each pendant as x (x.id)}
      <p class="text-petit text-app-texte" data-soiree-pendant>Soirée pendant ces dates : {x.nom}, {quandSoiree(x)}.</p>
    {/each}
  {/if}
</div>
