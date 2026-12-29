<script>
  // Nouveau séjour, sur une seule page (0.6.0, choix du propriétaire) : chambre, dates en deux clics dans le calendrier,
  // premier invité, puis « + Ajouter un invité » (chambre de 2 lits ou plus) : mêmes dates par défaut, ou
  // « À d'autres dates » avec son propre calendrier → un séjour sur l'autre lit.
  // Refus si la chambre n'a pas de lit libre (jamais d'écrasement) : le message de Registre s'affiche tel quel.
  // Invités choisis dans carnet (personne_id) ou nom libre (allergies alors « non vérifiées »).
  import { onMount } from 'svelte'
  import ArrowLeft from '@lucide/svelte/icons/arrow-left'
  import Plus from '@lucide/svelte/icons/plus'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import ChoixPersonne from '$lib/components/ChoixPersonne.svelte'
  import Calendrier from '$lib/components/Calendrier.svelte'
  import { litsOccupes } from '$lib/occupation.js'
  import { lireSoirees } from '$lib/soirees.js'

  let chambres = $state([])
  let sejours = $state([])
  let soirees = $state([])         // soirées de Douze points, signalées dans le calendrier (0.15.0)
  let aujourdhui = $state('')
  let chambre = $state('')
  let arrivee = $state('')
  let depart = $state('')
  let inv1 = $state({ nom: '', personne_id: '' })
  let personnes = $state([])
  let avisCarnet = $state('')
  let avec2 = $state(false)
  let autresDates = $state(false)
  let inv2 = $state({ nom: '', personne_id: '' })
  let arrivee2 = $state('')
  let depart2 = $state('')
  let erreur = $state('')
  let attente = $state(false)
  let cree = $state('')            // premier séjour créé quand le second est refusé

  const ch = $derived(chambres.find((c) => c.cle === chambre))
  const lits = $derived(litsOccupes(sejours, chambre, ch?.lits))
  const lits2 = $derived(litsOccupes(sejours, chambre, ch?.lits, { ajout: { arrivee, depart } }))
  const champ = 'h-10 rounded-lg border border-input bg-transparent px-3 text-courant'

  onMount(async () => {
    lireSoirees().then((r) => (soirees = r.soirees))
    try {
      const r = await api.get('/api/sejours')
      chambres = r.chambres
      sejours = r.sejours
      aujourdhui = r.aujourdhui
      chambre = chambres[0]?.cle ?? ''
    } catch (err) {
      erreur = err.message
    }
    try {
      const r = await api.get('/api/personnes')
      personnes = r.personnes
      avisCarnet = r.erreur
    } catch (err) {
      avisCarnet = err.message
    }
  })

  function changerChambre() {
    cree = ''
    if (!ch || ch.lits < 2) avec2 = false
  }

  function ajouter2() {
    avec2 = true
    autresDates = false
    inv2 = { nom: '', personne_id: '' }
  }

  function autres() {
    if (autresDates) { arrivee2 = arrivee; depart2 = depart }
  }

  const propre = (inv) => ({ nom: inv.nom.trim(), personne_id: inv.personne_id })

  async function creer(e) {
    e.preventDefault()
    erreur = ''
    if (!arrivee || !depart) { erreur = "Choisis l'arrivée puis le dernier jour dans le calendrier."; return }
    const second = avec2 && inv2.nom.trim()
    if (second && autresDates && (!arrivee2 || !depart2)) { erreur = 'Choisis les dates du deuxième invité.'; return }
    attente = true
    try {
      const premier = cree ? { id: cree } : await api.post('/api/sejours', { chambre, arrivee, depart, invites: [propre(inv1)] })
      if (second) {
        const [a2, d2] = autresDates ? [arrivee2, depart2] : [arrivee, depart]
        try {
          await api.post('/api/sejours', { chambre, arrivee: a2, depart: d2, invites: [propre(inv2)] })
        } catch (err) {
          cree = premier.id
          erreur = `Le séjour de ${inv1.nom} est créé, pas celui de ${inv2.nom} : ${err.message}`
          attente = false
          return
        }
      }
      location.hash = '#/sejour/' + premier.id
    } catch (err) {
      erreur = err.message
    }
    attente = false
  }
</script>

<a href="#/sejours" class="mb-4 inline-flex items-center gap-1.5 text-secondaire text-muted-foreground hover:text-foreground">
  <ArrowLeft class="size-4" aria-hidden="true" /> Séjours
</a>
<h1 class="titre mb-6">Nouveau séjour</h1>

<section class="max-w-2xl rounded-2xl border bg-card p-5">
  <form class="flex flex-col gap-4" onsubmit={creer}>
    <p class="text-secondaire text-muted-foreground">La chambre, les dates et les invités.</p>
    <label class="flex flex-col gap-1 text-secondaire">Chambre
      <select bind:value={chambre} aria-label="Chambre" onchange={changerChambre} class={champ} required disabled={!!cree}>
        {#each chambres as c}<option value={c.cle}>{c.nom} ({c.lits} lit{c.lits > 1 ? 's' : ''})</option>{/each}
      </select>
    </label>

    <Calendrier bind:arrivee bind:depart {lits} min={aujourdhui} id="dates" {soirees} />

    <ChoixPersonne bind:invite={inv1} {personnes} libelle="Premier invité" requis id="1" />

    {#if avec2}
      <div class="flex flex-col gap-3 rounded-xl border p-4" data-deuxieme>
        <div class="flex items-start gap-2">
          <div class="flex-1"><ChoixPersonne bind:invite={inv2} {personnes} libelle="Deuxième invité" requis id="2" /></div>
          <Button type="button" variant="ghost" class="mt-5" onclick={() => (avec2 = false)}>Retirer</Button>
        </div>
        <label class="flex items-center gap-2 text-secondaire">
          <input type="checkbox" bind:checked={autresDates} onchange={autres} /> À d'autres dates
        </label>
        {#if autresDates}
          <Calendrier bind:arrivee={arrivee2} bind:depart={depart2} lits={lits2} min={aujourdhui} id="dates2" {soirees}
            libelleArrivee="Arrivée du deuxième invité" libelleDepart="Son dernier jour" />
        {:else}
          <p class="text-petit text-muted-foreground">Mêmes dates que {inv1.nom.trim() || 'le premier invité'}, sur l'autre lit.</p>
        {/if}
      </div>
    {:else if ch && ch.lits > 1}
      <div><Button type="button" variant="outline" onclick={ajouter2}>
        <Plus class="size-4" aria-hidden="true" /> Ajouter un invité</Button></div>
    {/if}

    {#if avisCarnet}<p class="text-petit text-muted-foreground">{avisCarnet}</p>{/if}
    {#if erreur}
      <p class="text-secondaire text-destructive" role="alert">{erreur}
        {#if cree}<a class="ml-1 text-foreground underline" href={'#/sejour/' + cree}>Ouvrir sa fiche</a>{/if}</p>
    {/if}
    <Button type="submit" size="lg" disabled={attente || !chambres.length}>
      {attente ? 'Création…' : avec2 ? 'Créer les séjours' : 'Créer le séjour'}</Button>
  </form>
</section>
