<script>
  // Fiche d'une personne : ses séjours avec leurs souvenirs (0.11.0 : ReprisePersonne), son prochain journal (lu chez Gazette, corrigeable à la main), les
  // journaux parus (PDF relayés) et son alimentation (lue chez carnet, sans plaisirs ni note). Chaque source
  // répond seule : une panne n'éteint que son bloc. Lectures gardées 10 minutes ; « Rafraîchir » les relit.
  import Repliable from '$lib/components/Repliable.svelte'
  import { onMount } from 'svelte'
  import ArrowLeft from '@lucide/svelte/icons/arrow-left'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import Attente from '$lib/components/Attente.svelte'
  import Champ from '$lib/components/Champ.svelte'
  import { dateCourte, ilYAOuDate } from '$lib/dates.ts'
  import ReprisePersonne from '$lib/components/ReprisePersonne.svelte'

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

  onMount(lire)
</script>

<a href="#/personnes" class="mb-4 inline-flex items-center gap-1.5 text-secondaire text-muted-foreground hover:text-foreground">
  <ArrowLeft class="size-4" aria-hidden="true" /> Personnes
</a>

{#if erreur}
  <p class="text-secondaire text-destructive" role="alert">{erreur}</p>
{:else if !f}
  <Attente forme="liste" nombre={3} libelle="Lecture de la fiche…" />
{:else}
  <header class="mb-6">
    <h1 class="titre break-words">{f.nom}</h1>
    <p class="mt-2 text-muted-foreground">
      {f.relie ? 'Personne de carnet.' : 'Nom libre : pas de fiche carnet (ni journal, ni alimentation).'}
      {#if f.relie}<Button variant="link" onclick={() => lireSources(true)}>Rafraîchir</Button>{/if}
    </p>
  </header>
  {#if message}<p class="mb-4 text-secondaire" role="status">{message}</p>{/if}

  <div class="grid gap-4 lg:grid-cols-2">
    <ReprisePersonne cle={f.cle} />

    {#if f.relie}
      <section class="min-w-0 rounded-2xl border bg-card p-5" aria-labelledby="p-prochain" data-prochain>
        <h2 id="p-prochain" class="mb-3 font-medium">Prochain journal</h2>
        {#if !prochain}
          <p class="text-secondaire text-muted-foreground">Lecture chez Gazette…</p>
        {:else if prochain.erreur && !prochain.prochain}
          <p class="text-secondaire text-muted-foreground" role="status">{prochain.erreur}</p>
        {:else}
          <p class="text-intertitre">{libelleJournal(prochain.prochain)}</p>
          {#if prochain.prochain.force}<p class="text-petit text-muted-foreground">Numéro choisi à la main, gardé jusqu'à la parution.</p>{/if}
          {#if prochain.erreur}<p class="text-petit text-muted-foreground">Gazette ne répond pas : dernière lecture {ilYAOuDate(prochain.lu_le)}.</p>{/if}
          {#if mode === 'corriger'}
            <form class="mt-4 flex flex-col gap-3 text-secondaire" onsubmit={enregistrer}>
              <fieldset class="flex flex-col gap-2">
                <legend class="mb-1 text-petit text-muted-foreground">Prochain journal</legend>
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
            {#if session.lecture_seule}<p class="mt-2 text-petit text-muted-foreground">Mode lecture seule : le numéro ne se corrige pas.</p>{/if}
          {/if}
        {/if}
      </section>

      <section class="min-w-0" aria-label="Journaux parus" data-journaux>
        {#if !journaux}
          <div class="rounded-2xl border bg-card p-5"><h2 class="mb-3 font-medium">Journaux parus</h2><p class="text-secondaire text-muted-foreground">Lecture chez Gazette…</p></div>
        {:else if journaux.erreur && !journaux.journaux?.length}
          <div class="rounded-2xl border bg-card p-5"><h2 class="mb-3 font-medium">Journaux parus</h2><p class="text-secondaire text-muted-foreground" role="status">{journaux.erreur}</p></div>
        {:else if !journaux.journaux.length}
          <div class="rounded-2xl border bg-card p-5"><h2 class="mb-3 font-medium">Journaux parus</h2><p class="text-secondaire text-muted-foreground">Aucun journal paru.</p></div>
        {:else}
          <Repliable titre="Journaux parus" nombre={journaux.journaux.length}>
          <ul class="flex flex-col gap-2 text-secondaire">
            {#each journaux.journaux as j (j.cle)}
              <li class="flex flex-wrap items-baseline justify-between gap-2">
                <span>{j.journal === 'recidive' ? `La Récidive n° ${j.numero}` : 'La Gazette'}
                  <span class="text-petit text-muted-foreground">{j.approuve_le ? ' · ' + dateCourte(j.approuve_le) : ''}</span></span>
                {#if j.pdf}<a class="text-app-texte underline-offset-4 hover:underline" target="_blank" rel="noreferrer" href={j.pdf}>Ouvrir le PDF</a>{/if}
              </li>
            {/each}
          </ul>
          </Repliable>
        {/if}
      </section>

      <section class="min-w-0 rounded-2xl border bg-card p-5 lg:col-span-2" aria-labelledby="p-alim" data-alimentation>
        <h2 id="p-alim" class="mb-3 font-medium">Alimentation</h2>
        {#if !aliments}
          <p class="text-secondaire text-muted-foreground">Lecture chez carnet…</p>
        {:else if !aliments.aliments}
          <p class="text-secondaire text-muted-foreground" role="status">{aliments.erreur || 'carnet ne répond pas.'}</p>
        {:else}
          {#if aliments.aliments.statut === 'inconnu'}
            <p class="mb-2 text-petit font-medium text-destructive">Allergies jamais vérifiées : à demander.</p>
          {/if}
          {#each [['allergies', 'Allergies', true], ['intolerances', 'Intolérances', true], ['non_aimes', "N'aime pas", false]] as [k, nom, sante]}
            {#if aliments.aliments[k].length}
              <div class="mb-2 flex flex-wrap items-center gap-1.5 text-secondaire">
                <span class="w-full text-petit text-muted-foreground sm:w-36">{nom}</span>
                {#each aliments.aliments[k] as x}
                  <span class={['rounded-full border px-2.5 py-0.5 text-petit', sante && 'border-destructive/60 bg-destructive/15 text-destructive']}>{x}</span>
                {/each}
              </div>
            {/if}
          {/each}
          {#if !aliments.aliments.allergies.length && !aliments.aliments.intolerances.length && !aliments.aliments.non_aimes.length && aliments.aliments.statut !== 'inconnu'}
            <p class="text-secondaire text-muted-foreground">Rien de noté.</p>
          {/if}
          {#if !aliments.a_jour}<p class="text-petit text-muted-foreground">carnet ne répond pas : dernière lecture connue.</p>{/if}
          <p class="mt-2 text-petit text-muted-foreground">Lecture seule : les modifications se font dans la fiche d'un séjour en cours ou dans carnet.</p>
        {/if}
      </section>
    {/if}
  </div>
{/if}
