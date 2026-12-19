<script>
  // Onglet Souvenirs d'un séjour commencé : le livre d'or (carnet), les photos (Sillage : vignettes relayées par
  // Registre, jamais d'adresse de Sillage ni d'Immich ni de jeton dans le navigateur), le lien vers la page
  // Sillage et les journaux du séjour (Gazette, PDF relayé). Chaque source répond seule : une panne n'éteint que
  // son bloc. Lectures gardées 10 minutes ; « Rafraîchir » les relit.
  import Repliable from '$lib/components/Repliable.svelte'
  import { onMount } from 'svelte'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import { lu } from '$lib/format.js'
  import MotLivreOr from '$lib/components/MotLivreOr.svelte'

  let { id, s, session } = $props()

  let livre = $state(null)
  let photos = $state(null)
  let journaux = $state(null)
  let message = $state('')

  const base = $derived('/api/sejours/' + encodeURIComponent(id))
  const ETATS_JOURNAL = { approuve: 'Approuvée', a_relire: 'À relire dans Gazette', en_preparation: 'En préparation',
    a_preparer: 'À préparer', vide: 'Pas encore préparée', sans_fiche: 'Pas de fiche dans Gazette' }

  async function lire(rafraichir = false) {
    const r = rafraichir ? '?rafraichir=true' : ''
    const prise = (chemin, mettre, vide) => api.get(base + chemin + r).then(mettre).catch((err) => mettre({ ...vide, erreur: err.message }))
    await Promise.all([
      prise('/livre-or', (v) => (livre = v), { mots: [] }),
      prise('/photos', (v) => (photos = v), { photos: [], page: false }),
      api.get(base + '/gazette').then((v) => (journaux = v)).catch((err) => (journaux = { invites: [], erreur: err.message })),
    ])
  }

  // Après un geste de rangement : le mot a pu quitter ce séjour ; le cache a été vidé, on relit tout de suite
  function range(texte) {
    message = texte
    lire(true)
  }

  onMount(() => lire())
</script>

<div class="mb-4 flex items-center justify-between gap-3 text-xs text-muted-foreground">
  <span>Lectures gardées 10 minutes{livre?.lu_le ? ` (livre d'or lu à ${lu(livre.lu_le)})` : ''}.</span>
  <Button variant="outline" size="sm" onclick={() => lire(true)}>Rafraîchir</Button>
</div>

{#if message}<p class="mb-4 text-sm" role="status" data-message-livre>{message}</p>{/if}

<div class="grid gap-4 lg:grid-cols-2" data-souvenirs>
  <section class="min-w-0 rounded-2xl border bg-card p-5" aria-labelledby="s-livre" data-livre-or>
    <h2 id="s-livre" class="mb-3 font-medium">Livre d'or</h2>
    {#if !livre}
      <p class="text-sm text-muted-foreground">Lecture chez carnet…</p>
    {:else}
      {#if livre.erreur}<p class="mb-2 text-sm text-muted-foreground" role="status">{livre.erreur}{livre.mots.length ? ' Dernière lecture connue :' : ''}</p>{/if}
      {#if livre.mots.length}
        <Repliable titre="Mots du livre d'or" nombre={livre.mots.length}>
        <ul class="flex flex-col gap-3 text-sm">
          {#each livre.mots as m (m.cle)}
            <li><MotLivreOr mot={m} rangement={livre.rangement} maitre={session?.role === 'maitre'} sejourId={id} ontermine={range} /></li>
          {/each}
        </ul>
        </Repliable>
        {#if !livre.rangement?.possible && livre.rangement?.message}
          <p class="mt-3 text-xs text-muted-foreground" role="status" data-livre-lecture-seule>{livre.rangement.message}</p>
        {/if}
      {:else if !livre.erreur}
        <p class="text-sm text-muted-foreground">Aucun mot dans le livre d'or pour ce séjour.</p>
      {/if}
    {/if}
  </section>

  <section class="min-w-0 rounded-2xl border bg-card p-5" aria-labelledby="s-journaux" data-journaux-sejour>
    <h2 id="s-journaux" class="mb-3 font-medium">Journaux du séjour</h2>
    {#if !journaux}
      <p class="text-sm text-muted-foreground">Lecture de Gazette…</p>
    {:else if journaux.erreur}
      <p class="text-sm text-muted-foreground" role="status">{journaux.erreur}</p>
    {:else if !journaux.invites.length}
      <p class="text-sm text-muted-foreground">Aucun journal pour ce séjour.</p>
    {:else}
      <Repliable titre="Journaux du séjour" nombre={journaux.invites.length}>
      <ul class="flex flex-col gap-2 text-sm">
        {#each journaux.invites as g, i}
          <li class="flex flex-wrap items-baseline justify-between gap-2">
            <span>{g.nom} · {g.journal === 'recidive' ? `La Récidive n° ${g.numero}` : 'La Gazette'}</span>
            {#if g.pdf}
              <a class="text-primary underline-offset-4 hover:underline" target="_blank" rel="noreferrer" href={`${base}/gazette/${i}.pdf`}>Ouvrir le PDF</a>
            {:else}
              <span class="text-xs text-muted-foreground">{ETATS_JOURNAL[g.etat] ?? g.etat}</span>
            {/if}
          </li>
        {/each}
      </ul>
      </Repliable>
    {/if}
  </section>

  <section class="min-w-0 rounded-2xl border bg-card p-5 lg:col-span-2" aria-labelledby="s-photos" data-photos>
    <h2 id="s-photos" class="mb-3 font-medium">Photos</h2>
    {#if !photos}
      <p class="text-sm text-muted-foreground">Lecture chez Sillage…</p>
    {:else}
      {#if photos.erreur}<p class="mb-2 text-sm text-muted-foreground" role="status">{photos.erreur}</p>{/if}
      {#if photos.photos.length}
        <ul class="grid grid-cols-3 gap-2 sm:grid-cols-4 lg:grid-cols-6">
          {#each photos.photos as p (p.id)}
            <li class="min-w-0">
              {#if photos.page}
                <a href={`${base}/sillage`} target="_blank" rel="noreferrer" aria-label={`Photo du ${p.date.slice(0, 10)} : ouvrir la page Sillage`}>
                  <img src={p.miniature} alt={`Photo du ${p.date.slice(0, 10)}${p.personnes.length ? ' avec ' + p.personnes.join(', ') : ''}`}
                    loading="lazy" class="aspect-square w-full rounded-lg object-cover" />
                </a>
              {:else}
                <img src={p.miniature} alt={`Photo du ${p.date.slice(0, 10)}${p.personnes.length ? ' avec ' + p.personnes.join(', ') : ''}`}
                  loading="lazy" class="aspect-square w-full rounded-lg object-cover" />
              {/if}
            </li>
          {/each}
        </ul>
      {:else if !photos.erreur}
        <p class="text-sm text-muted-foreground">Aucune photo pour ce séjour (elles ne s'affichent que pour un invité relié à carnet avec une personne dans Immich).</p>
      {/if}
      <p class="mt-4 border-t pt-3 text-sm">
        {#if photos.page}
          <a class="text-primary underline-offset-4 hover:underline" href={`${base}/sillage`} target="_blank" rel="noreferrer">Ouvrir la page Sillage</a>
        {:else}
          <span class="text-muted-foreground">Pas de page Sillage pour ce séjour.</span>
        {/if}
      </p>
    {/if}
  </section>
</div>
