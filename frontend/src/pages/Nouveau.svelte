<script>
  // Nouveau séjour : assistant en deux étapes, comme la carte de Home Assistant.
  // 1. chambre, dates, personne 1 ; 2. personne 2 facultative (mêmes dates ou autres → un séjour sur l'autre lit).
  // Refus si la chambre n'a pas de lit libre (jamais d'écrasement) : le message de Registre s'affiche tel quel.
  // Invités choisis dans carnet (personne_id) ou nom libre (allergies alors « non vérifiées »).
  import { onMount } from 'svelte'
  import ArrowLeft from '@lucide/svelte/icons/arrow-left'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import ChoixPersonne from '$lib/components/ChoixPersonne.svelte'
  import { ajouter, periode } from '$lib/format.js'

  let chambres = $state([])
  let aujourdhui = $state('')
  let etape = $state(1)
  let chambre = $state('')
  let arrivee = $state('')
  let depart = $state('')
  let inv1 = $state({ nom: '', personne_id: '' })
  let personnes = $state([])
  let avisCarnet = $state('')
  let seconde = $state('non')       // 'non' | 'memes' | 'autres'
  let inv2 = $state({ nom: '', personne_id: '' })
  let arrivee2 = $state('')
  let depart2 = $state('')
  let erreur = $state('')
  let attente = $state(false)
  let cree = $state('')            // premier séjour créé quand le second est refusé

  const ch = $derived(chambres.find((c) => c.cle === chambre))
  const champ = 'h-10 rounded-lg border border-input bg-transparent px-3 text-base'

  onMount(async () => {
    try {
      const r = await api.get('/api/sejours')
      chambres = r.chambres
      aujourdhui = r.aujourdhui
      chambre = chambres[0]?.cle ?? ''
      arrivee = aujourdhui
      depart = ajouter(aujourdhui, 1)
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

  const propre = (inv) => ({ nom: inv.nom.trim(), personne_id: inv.personne_id })

  function suivant(e) {
    e.preventDefault()
    erreur = ''
    if (depart < arrivee) { erreur = "Le départ est avant l'arrivée."; return }
    arrivee2 = arrivee
    depart2 = depart
    etape = 2
  }

  async function creer(e) {
    e.preventDefault()
    attente = true
    erreur = ''
    try {
      const premier = cree ? { id: cree } : await api.post('/api/sejours', { chambre, arrivee, depart, invites: [propre(inv1)] })
      if (seconde !== 'non' && inv2.nom.trim()) {
        const [a2, d2] = seconde === 'memes' ? [arrivee, depart] : [arrivee2, depart2]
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

<a href="#/sejours" class="mb-4 inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
  <ArrowLeft class="size-4" aria-hidden="true" /> Séjours
</a>
<h1 class="titre mb-6">Nouveau séjour</h1>

<section class="max-w-lg rounded-2xl border bg-card p-5">
  {#if etape === 1}
    <form class="flex flex-col gap-4" onsubmit={suivant}>
      <p class="text-sm text-muted-foreground">Étape 1 sur 2 : la chambre, les dates et le premier invité.</p>
      <label class="flex flex-col gap-1 text-sm">Chambre
        <select bind:value={chambre} class={champ} required>
          {#each chambres as c}<option value={c.cle}>{c.nom} ({c.lits} lit{c.lits > 1 ? 's' : ''})</option>{/each}
        </select>
      </label>
      <div class="grid gap-3 sm:grid-cols-2">
        <label class="flex flex-col gap-1 text-sm">Arrivée
          <input type="date" bind:value={arrivee} min={aujourdhui} required class={champ} />
        </label>
        <label class="flex flex-col gap-1 text-sm">Départ (dernier jour)
          <input type="date" bind:value={depart} min={arrivee} required class={champ} />
        </label>
      </div>
      <ChoixPersonne bind:invite={inv1} {personnes} libelle="Premier invité" requis id="1" />
      {#if avisCarnet}<p class="text-xs text-muted-foreground">{avisCarnet}</p>{/if}
      {#if erreur}<p class="text-sm text-destructive" role="alert">{erreur}</p>{/if}
      <Button type="submit" size="lg" disabled={!chambres.length}>Continuer</Button>
    </form>
  {:else}
    <form class="flex flex-col gap-4" onsubmit={creer}>
      <p class="text-sm text-muted-foreground">Étape 2 sur 2 : {inv1.nom}, {ch?.nom}, {periode(arrivee, depart)}.</p>
      <fieldset class="flex flex-col gap-2 text-sm">
        <legend class="mb-1">Un deuxième invité ?</legend>
        <label class="flex items-center gap-2"><input type="radio" bind:group={seconde} value="non" /> Non, {inv1.nom} seul</label>
        {#if ch && ch.lits > 1}
          <label class="flex items-center gap-2"><input type="radio" bind:group={seconde} value="memes" /> Oui, aux mêmes dates</label>
          <label class="flex items-center gap-2"><input type="radio" bind:group={seconde} value="autres" /> Oui, à d'autres dates</label>
        {/if}
      </fieldset>
      {#if seconde !== 'non'}
        <ChoixPersonne bind:invite={inv2} {personnes} libelle="Deuxième invité" requis id="2" />
        {#if seconde === 'autres'}
          <div class="grid gap-3 sm:grid-cols-2">
            <label class="flex flex-col gap-1 text-sm">Arrivée
              <input type="date" bind:value={arrivee2} min={aujourdhui} required class={champ} />
            </label>
            <label class="flex flex-col gap-1 text-sm">Départ (dernier jour)
              <input type="date" bind:value={depart2} min={arrivee2} required class={champ} />
            </label>
          </div>
        {/if}
      {/if}
      {#if erreur}
        <p class="text-sm text-destructive" role="alert">{erreur}
          {#if cree}<a class="ml-1 text-foreground underline" href={'#/sejour/' + cree}>Ouvrir sa fiche</a>{/if}</p>
      {/if}
      <div class="flex gap-2">
        <Button type="submit" size="lg" disabled={attente}>{attente ? 'Création…' : 'Créer le séjour'}</Button>
        <Button type="button" variant="ghost" onclick={() => (etape = 1)}>Revenir</Button>
      </div>
    </form>
  {/if}
</section>
