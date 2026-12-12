<script>
  // Fiche d'une personne : ses séjours, son prochain journal (lu chez Gazette, corrigeable à la main), les
  // journaux parus (PDF relayés) et son alimentation (lue chez carnet, sans plaisirs ni note). Chaque source
  // répond seule : une panne n'éteint que son bloc. Lectures gardées 10 minutes ; « Rafraîchir » les relit.
  import { onMount } from 'svelte'
  import ArrowLeft from '@lucide/svelte/icons/arrow-left'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import { periodeCourte, ETATS, lu } from '$lib/format.js'

  let { cle, session } = $props()

  let f = $state(null)
  let erreur = $state('')
  let prochain = $state(null)            // {prochain, erreur, lu_le, a_jour}
  let journaux = $state(null)
  let aliments = $state(null)
  let mode = $state('')                  // '' | 'corriger'
  let choix = $state('gazette')          // 'gazette' | 'recidive' | 'retirer'
  let numero = $state(2)
  let message = $state('')
  let attente = $state(false)

  const pid = $derived(f?.personne_id ?? '')

  async function lire() {
    try {
      f = await api.get('/api/annuaire/fiche?cle=' + encodeURIComponent(cle))
      erreur = ''
      if (f.personne_id) lireSources(false)
    } catch (err) {
      erreur = err.message
    }
  }

  async function lireSources(rafraichir) {
    const r = rafraichir ? '?rafraichir=true' : ''
    const base = '/api/personnes/' + encodeURIComponent(f.personne_id)
    const lecture = (chemin, mettre) =>
      api.get(base + chemin + r).then(mettre).catch((err) => mettre({ erreur: err.message }))
    await Promise.all([
      lecture('/prochain', (v) => (prochain = v)),
      lecture('/journaux', (v) => (journaux = v)),
      lecture('/aliments', (v) => (aliments = v)),
    ])
  }

  function ouvrirCorriger() {
    message = ''
    const p = prochain?.prochain
    choix = p?.journal === 'recidive' ? 'recidive' : 'gazette'
    numero = p?.numero ?? 2
    mode = 'corriger'
  }

  async function enregistrer(e) {
    e.preventDefault()
    attente = true
    message = ''
    const corps = choix === 'retirer' ? { journal: null }
      : choix === 'gazette' ? { journal: 'gazette' } : { journal: 'recidive', numero: Number(numero) }
    try {
      await api.put(`/api/personnes/${encodeURIComponent(pid)}/prochain`, corps)
      mode = ''
      message = choix === 'retirer' ? 'Choix retiré : Gazette reprend son compte.' : 'Prochain journal enregistré.'
      await lireSources(true)
    } catch (err) {
      message = err.message
    }
    attente = false
  }

  const libelleJournal = (p) => (p.journal === 'recidive' ? `La Récidive n° ${p.numero}` : 'La Gazette')
  const GROUPES = [['en_cours', 'En cours'], ['a_venir', 'À venir'], ['passe', 'Passés']]

  onMount(lire)
</script>

<a href="#/personnes" class="mb-4 inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
  <ArrowLeft class="size-4" aria-hidden="true" /> Personnes
</a>

{#if erreur}
  <p class="text-sm text-destructive" role="alert">{erreur}</p>
{:else if !f}
  <p class="text-sm text-muted-foreground">Lecture de la fiche…</p>
{:else}
  <header class="mb-6">
    <h1 class="titre break-words">{f.nom}</h1>
    <p class="mt-2 text-muted-foreground">
      {f.relie ? 'Personne de carnet.' : 'Nom libre : pas de fiche carnet (ni journal, ni alimentation).'}
      {#if f.relie}<button class="ml-2 text-sm text-primary underline-offset-4 hover:underline" onclick={() => lireSources(true)}>Rafraîchir</button>{/if}
    </p>
  </header>
  {#if message}<p class="mb-4 text-sm" role="status">{message}</p>{/if}

  <div class="grid gap-4 lg:grid-cols-2">
    <section class="min-w-0 rounded-2xl border bg-card p-5 lg:col-span-2" aria-labelledby="p-sejours" data-sejours>
      <h2 id="p-sejours" class="mb-3 font-medium">{f.sejours.length} séjour{f.sejours.length > 1 ? 's' : ''}</h2>
      {#each GROUPES as [quand, nom]}
        {@const liste = f.sejours.filter((s) => s.quand === quand)}
        {#if liste.length}
          <h3 class="etiquette mt-3 mb-1">{nom}</h3>
          <ul class="divide-y text-sm">
            {#each liste as s}
              <li>
                <a href={'#/sejour/' + s.id} class="flex flex-wrap items-baseline justify-between gap-x-3 py-2 hover:bg-secondary/40">
                  <span class={['min-w-0', s.test && 'barre']}>{s.chambre_nom} · {periodeCourte(s.arrivee, s.depart)}</span>
                  <span class="text-xs text-muted-foreground">{ETATS[s.etat]}{s.test ? ' · test' : ''}{s.repris ? ' · repris' : ''}</span>
                </a>
              </li>
            {/each}
          </ul>
        {/if}
      {/each}
    </section>

    {#if f.relie}
      <section class="min-w-0 rounded-2xl border bg-card p-5" aria-labelledby="p-prochain" data-prochain>
        <h2 id="p-prochain" class="mb-3 font-medium">Prochain journal</h2>
        {#if !prochain}
          <p class="text-sm text-muted-foreground">Lecture chez Gazette…</p>
        {:else if prochain.erreur && !prochain.prochain}
          <p class="text-sm text-muted-foreground" role="status">{prochain.erreur}</p>
        {:else}
          <p class="text-lg">{libelleJournal(prochain.prochain)}</p>
          {#if prochain.prochain.force}<p class="text-xs text-muted-foreground">Numéro choisi à la main, gardé jusqu'à la parution.</p>{/if}
          {#if prochain.erreur}<p class="text-xs text-muted-foreground">Gazette ne répond pas : dernière lecture ({lu(prochain.lu_le)}).</p>{/if}
          {#if mode === 'corriger'}
            <form class="mt-4 flex flex-col gap-3 text-sm" onsubmit={enregistrer}>
              <fieldset class="flex flex-col gap-2">
                <legend class="mb-1 text-xs text-muted-foreground">Prochain journal</legend>
                <label class="flex items-center gap-2"><input type="radio" bind:group={choix} value="gazette" /> La Gazette</label>
                <label class="flex flex-wrap items-center gap-2"><input type="radio" bind:group={choix} value="recidive" /> La Récidive n°
                  <input type="number" min="2" max="99" bind:value={numero} aria-label="Numéro de la Récidive" disabled={choix !== 'recidive'}
                    class="h-9 w-20 rounded-lg border border-input bg-transparent px-2" /></label>
                {#if prochain.prochain.force}
                  <label class="flex items-center gap-2"><input type="radio" bind:group={choix} value="retirer" /> Retirer mon choix (compte normal)</label>
                {/if}
              </fieldset>
              <div class="flex gap-2">
                <Button type="submit" disabled={attente}>Enregistrer</Button>
                <Button type="button" variant="ghost" onclick={() => (mode = '')}>Laisser</Button>
              </div>
            </form>
          {:else}
            <Button class="mt-4" variant="outline" disabled={session.lecture_seule || !!prochain.erreur} onclick={ouvrirCorriger}>Corriger</Button>
            {#if session.lecture_seule}<p class="mt-2 text-xs text-muted-foreground">Mode lecture seule : le numéro ne se corrige pas.</p>{/if}
          {/if}
        {/if}
      </section>

      <section class="min-w-0 rounded-2xl border bg-card p-5" aria-labelledby="p-journaux" data-journaux>
        <h2 id="p-journaux" class="mb-3 font-medium">Journaux parus</h2>
        {#if !journaux}
          <p class="text-sm text-muted-foreground">Lecture chez Gazette…</p>
        {:else if journaux.erreur && !journaux.journaux?.length}
          <p class="text-sm text-muted-foreground" role="status">{journaux.erreur}</p>
        {:else if !journaux.journaux.length}
          <p class="text-sm text-muted-foreground">Aucun journal paru.</p>
        {:else}
          <ul class="flex flex-col gap-2 text-sm">
            {#each journaux.journaux as j (j.cle)}
              <li class="flex flex-wrap items-baseline justify-between gap-2">
                <span>{j.journal === 'recidive' ? `La Récidive n° ${j.numero}` : 'La Gazette'}
                  <span class="text-xs text-muted-foreground">{j.approuve_le ? ' · ' + j.approuve_le.slice(0, 10) : ''}</span></span>
                {#if j.pdf}<a class="text-primary underline-offset-4 hover:underline" target="_blank" rel="noreferrer" href={j.pdf}>Ouvrir le PDF</a>{/if}
              </li>
            {/each}
          </ul>
        {/if}
      </section>

      <section class="min-w-0 rounded-2xl border bg-card p-5 lg:col-span-2" aria-labelledby="p-alim" data-alimentation>
        <h2 id="p-alim" class="mb-3 font-medium">Alimentation</h2>
        {#if !aliments}
          <p class="text-sm text-muted-foreground">Lecture chez carnet…</p>
        {:else if !aliments.aliments}
          <p class="text-sm text-muted-foreground" role="status">{aliments.erreur || 'carnet ne répond pas.'}</p>
        {:else}
          {#if aliments.aliments.statut === 'inconnu'}
            <p class="mb-2 text-xs font-medium text-destructive">Allergies jamais vérifiées : à demander.</p>
          {/if}
          {#each [['allergies', 'Allergies', true], ['intolerances', 'Intolérances', true], ['non_aimes', "N'aime pas", false]] as [k, nom, sante]}
            {#if aliments.aliments[k].length}
              <div class="mb-2 flex flex-wrap items-center gap-1.5 text-sm">
                <span class="w-full text-xs text-muted-foreground sm:w-36">{nom}</span>
                {#each aliments.aliments[k] as x}
                  <span class={['rounded-full border px-2.5 py-0.5 text-xs', sante && 'border-destructive/60 bg-destructive/15 text-destructive']}>{x}</span>
                {/each}
              </div>
            {/if}
          {/each}
          {#if !aliments.aliments.allergies.length && !aliments.aliments.intolerances.length && !aliments.aliments.non_aimes.length && aliments.aliments.statut !== 'inconnu'}
            <p class="text-sm text-muted-foreground">Rien de noté.</p>
          {/if}
          {#if !aliments.a_jour}<p class="text-xs text-muted-foreground">carnet ne répond pas : dernière lecture connue.</p>{/if}
          <p class="mt-2 text-xs text-muted-foreground">Lecture seule : les modifications se font dans la fiche d'un séjour en cours ou dans carnet.</p>
        {/if}
      </section>
    {/if}
  </div>
{/if}
