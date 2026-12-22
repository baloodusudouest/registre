<script>
  // Alimentation d'un invité, lue et écrite chez carnet (pas de file : un échec s'affiche tout de suite).
  // Allergies et intolérances en rouge ; retirer un aliment est un geste qui efface : appui maintenu (BoutonMaintenu).
  // Les plaisirs coupables et la note d'hôte restent ici : ils ne partent jamais vers Home Assistant.
  import BoutonMaintenu from '$lib/components/BoutonMaintenu.svelte'
  import { api } from '$lib/api.js'

  let { invite, modifiable = true } = $props()

  const LISTES = [
    { cle: 'allergies', nom: 'Allergies', sante: true },
    { cle: 'intolerances', nom: 'Intolérances', sante: true },
    { cle: 'non_aimes', nom: "N'aime pas", sante: false },
    { cle: 'plaisirs', nom: 'Plaisirs coupables', sante: false },
  ]

  let aliments = $state(invite.aliments)
  let nouveau = $state({ allergies: '', intolerances: '', non_aimes: '', plaisirs: '' })
  let erreur = $state('')
  let attente = $state(false)
  // Un foyer (carnet ≥ 3.27.1) : la réunion de ses membres, que carnet refuse de modifier ici
  const ecriture = $derived(modifiable && !aliments?.foyer)

  async function ecrire(corps) {
    attente = true
    erreur = ''
    try {
      const r = await api.post(`/api/personnes/${encodeURIComponent(invite.personne_id)}/aliments`, corps)
      aliments = r.aliments
    } catch (err) {
      erreur = err.message
    }
    attente = false
  }

  function ajouter(e, cle) {
    e.preventDefault()
    const valeur = nouveau[cle].trim()
    if (!valeur) return
    nouveau[cle] = ''
    ecrire({ ajouts: { [cle]: [valeur] } })
  }

  // L'appui maintenu vaut la confirmation que carnet demande pour une allergie ou une intolérance
  function retirer(liste, valeur) {
    ecrire({ retraits: { [liste.cle]: [valeur] }, ...(liste.sante ? { confirme: true } : {}) })
  }
</script>

<div class="mt-2 flex flex-col gap-2 text-secondaire" data-aliments={invite.personne_id}>
  {#if invite.etat === 'sans_fiche'}
    <p class="text-muted-foreground">Pas de fiche carnet : allergies non vérifiées.{modifiable ? ' Choisis la personne dans « Modifier les invités » pour lire son alimentation.' : ''}</p>
  {:else if invite.etat === 'pas_relie'}
    <p class="text-muted-foreground">carnet n'est pas relié : alimentation non lue.</p>
  {:else if !aliments}
    <p class="text-destructive">carnet ne répond pas : alimentation non lue. Demande aux invités en cas de doute.</p>
  {:else}
    {#if !invite.a_jour}
      <p class="text-petit text-muted-foreground">carnet ne répond pas : dernière lecture connue.</p>
    {/if}
    {#if aliments.statut === 'inconnu'}
      <p class="text-petit font-medium text-destructive">Allergies jamais vérifiées : à demander.</p>
    {:else if aliments.statut === 'aucune'}
      <p class="text-petit text-muted-foreground">Aucune allergie ni intolérance connue.</p>
    {/if}
    {#if aliments.foyer}
      <p class="text-petit text-muted-foreground">Cette fiche est un foyer : modifie l'alimentation de chaque personne dans carnet.</p>
    {/if}
    {#each LISTES as l (l.cle)}
      {#if aliments[l.cle].length || ecriture}
        <div class="flex flex-wrap items-center gap-1.5">
          <span class="w-full shrink-0 text-petit text-muted-foreground sm:w-36">{l.nom}</span>
          {#each aliments[l.cle] as x (x)}
            <span class={['inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-petit',
              l.sante ? 'border-destructive/60 bg-destructive/15 text-destructive' : '']}>
              <span>{x}</span>
              {#if ecriture}
                <BoutonMaintenu nom={`Retirer ${x}`} disabled={attente} onconfirme={() => retirer(l, x)} />
              {/if}
            </span>
          {/each}
          {#if ecriture}
            <form class="inline-flex" onsubmit={(e) => ajouter(e, l.cle)}>
              <input bind:value={nouveau[l.cle]} maxlength="80" placeholder="Ajouter…" aria-label={`Ajouter : ${l.nom}`}
                class="h-7 w-28 rounded-md border border-input bg-transparent px-2 text-petit" disabled={attente} />
            </form>
          {/if}
        </div>
      {/if}
    {/each}
    {#if aliments.note}<p class="text-petit text-muted-foreground">Note d'hôte : {aliments.note}</p>{/if}
  {/if}
  {#if erreur}<p class="text-destructive" role="alert">Non enregistré : {erreur}</p>{/if}
</div>
