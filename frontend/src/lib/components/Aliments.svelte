<script>
  // Alimentation d'un invité, lue et écrite chez carnet (pas de file : un échec s'affiche tout de suite).
  // Allergies et intolérances en rouge ; retirer l'une d'elles demande une confirmation.
  // Les plaisirs coupables et la note d'hôte restent ici : ils ne partent jamais vers Home Assistant.
  import X from '@lucide/svelte/icons/x'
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
  let aConfirmer = $state(null)        // { cle, valeur }
  let erreur = $state('')
  let attente = $state(false)

  async function ecrire(corps) {
    attente = true
    erreur = ''
    try {
      const r = await api.post(`/api/personnes/${encodeURIComponent(invite.personne_id)}/aliments`, corps)
      aliments = r.aliments
      aConfirmer = null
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

  function retirer(liste, valeur) {
    if (liste.sante) aConfirmer = { cle: liste.cle, valeur }
    else ecrire({ retraits: { [liste.cle]: [valeur] } })
  }
</script>

<div class="mt-2 flex flex-col gap-2 text-sm" data-aliments={invite.personne_id}>
  {#if invite.etat === 'sans_fiche'}
    <p class="text-muted-foreground">Pas de fiche carnet : allergies non vérifiées.{modifiable ? ' Choisis la personne dans « Modifier les invités » pour lire son alimentation.' : ''}</p>
  {:else if invite.etat === 'pas_relie'}
    <p class="text-muted-foreground">carnet n'est pas relié : alimentation non lue.</p>
  {:else if !aliments}
    <p class="text-destructive">carnet ne répond pas : alimentation non lue. Demande aux invités en cas de doute.</p>
  {:else}
    {#if !invite.a_jour}
      <p class="text-xs text-muted-foreground">carnet ne répond pas : dernière lecture connue.</p>
    {/if}
    {#if aliments.statut === 'inconnu'}
      <p class="text-xs font-medium text-destructive">Allergies jamais vérifiées : à demander.</p>
    {:else if aliments.statut === 'aucune'}
      <p class="text-xs text-muted-foreground">Aucune allergie ni intolérance connue.</p>
    {/if}
    {#each LISTES as l (l.cle)}
      {#if aliments[l.cle].length || modifiable}
        <div class="flex flex-wrap items-center gap-1.5">
          <span class="w-full shrink-0 text-xs text-muted-foreground sm:w-36">{l.nom}</span>
          {#each aliments[l.cle] as x (x)}
            <span class={['inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs',
              l.sante ? 'border-destructive/60 bg-destructive/15 text-destructive' : '']}>
              {x}
              {#if modifiable}
                <button type="button" class="opacity-70 hover:opacity-100" aria-label={`Retirer ${x}`}
                  disabled={attente} onclick={() => retirer(l, x)}><X class="size-3" aria-hidden="true" /></button>
              {/if}
            </span>
          {/each}
          {#if modifiable}
            <form class="inline-flex" onsubmit={(e) => ajouter(e, l.cle)}>
              <input bind:value={nouveau[l.cle]} maxlength="80" placeholder="Ajouter…" aria-label={`Ajouter : ${l.nom}`}
                class="h-7 w-28 rounded-md border border-input bg-transparent px-2 text-xs" disabled={attente} />
            </form>
          {/if}
        </div>
      {/if}
    {/each}
    {#if aliments.note}<p class="text-xs text-muted-foreground">Note d'hôte : {aliments.note}</p>{/if}
    {#if aConfirmer}
      <div class="rounded-xl border border-destructive/50 p-3" role="alertdialog" aria-label="Confirmer le retrait">
        <p>Retirer « {aConfirmer.valeur} » ? La chambre ne le signalera plus.</p>
        <div class="mt-2 flex gap-3">
          <button type="button" class="text-destructive" disabled={attente}
            onclick={() => ecrire({ retraits: { [aConfirmer.cle]: [aConfirmer.valeur] }, confirme: true })}>Retirer</button>
          <button type="button" class="text-muted-foreground" onclick={() => (aConfirmer = null)}>Garder</button>
        </div>
      </div>
    {/if}
  {/if}
  {#if erreur}<p class="text-destructive" role="alert">Non enregistré : {erreur}</p>{/if}
</div>
