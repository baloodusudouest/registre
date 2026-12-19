<script>
  // Chambres : un bloc par chambre, un tableau avec UNE LIGNE PAR SÉJOUR. Colonnes : dates (arrivée → départ,
  // nombre de jours), puis un lit par colonne (invité, état). Les lits occupés aux mêmes dates sont réunis sur la
  // même ligne ; un lit seul laisse l'autre case vide. Deux onglets : À venir / en cours, Passés. Un clic sur
  // une case ouvre la fiche du séjour. Les séjours « test » sont barrés.
  import Repliable from '$lib/components/Repliable.svelte'
  import { onMount } from 'svelte'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import Vide from '$lib/components/Vide.svelte'
  import { bref, ETATS, noms } from '$lib/format.js'

  const PAS = 60
  let onglet = $state('venir')           // 'venir' | 'passes'
  let limite = $state(PAS)
  let donnees = $state(null)
  let erreur = $state('')

  async function lire() {
    try {
      donnees = await api.get(`/api/chambres/tableau?portee=${onglet}&limite=${limite}`)
      erreur = ''
    } catch (err) {
      erreur = err.message
    }
  }

  function choisir(o) {
    onglet = o
    limite = PAS
    donnees = null
    lire()
  }

  function plus() {
    limite += PAS
    lire()
  }

  onMount(lire)
</script>

<h1 class="titre mb-6">Chambres</h1>

<div role="tablist" aria-label="Période" class="mb-5 flex gap-2">
  {#each [['venir', 'À venir et en cours'], ['passes', 'Passés']] as [cle, nom]}
    <button role="tab" aria-selected={onglet === cle} onclick={() => choisir(cle)}
      class="h-10 rounded-full border px-4 text-sm font-medium aria-selected:bg-foreground aria-selected:text-background">{nom}</button>
  {/each}
</div>

{#if erreur}
  <p class="text-sm text-destructive" role="alert">{erreur}</p>
{:else if !donnees}
  <p class="text-sm text-muted-foreground">Lecture des chambres…</p>
{:else if !donnees.chambres.length}
  <Vide titre="Aucune chambre n'est déclarée." texte={donnees.erreur} ton="calme" />
{:else}
  <div class="grid gap-5 lg:grid-cols-2">
    {#each donnees.chambres as ch (ch.cle)}
      <section class="min-w-0 rounded-2xl border bg-card p-4" aria-labelledby={'c-' + ch.cle} data-chambre={ch.cle}>
        <h2 id={'c-' + ch.cle} class="mb-3 font-medium">{ch.nom}
          <span class="text-xs font-normal text-muted-foreground">{ch.lits} lit{ch.lits > 1 ? 's' : ''}</span></h2>
        {#if !ch.lignes.length}
          <p class="text-sm text-muted-foreground">{onglet === 'venir' ? 'Aucun séjour à venir.' : 'Aucun séjour passé.'}</p>
        {:else}
          <Repliable titre="Séjours de la chambre" nombre={ch.lignes.length}>
          <div class="text-sm" role="table" aria-label={`Séjours de ${ch.nom}`}>
            <div role="row" class="grid gap-2 pb-1 text-xs text-muted-foreground"
              style={`grid-template-columns: 6.2rem repeat(${ch.lits}, minmax(0, 1fr))`}>
              <span role="columnheader">Dates</span>
              {#each Array.from({ length: ch.lits }, (_, i) => i + 1) as n}<span role="columnheader">Lit {n}</span>{/each}
            </div>
            {#each ch.lignes as l (l.arrivee + l.depart)}
              <div role="row" class="grid gap-2 border-t py-2" style={`grid-template-columns: 6.2rem repeat(${ch.lits}, minmax(0, 1fr))`}>
                <span role="cell" class="text-xs tabular-nums">{bref(l.arrivee)}<br />→ {bref(l.depart)}<br />
                  <span class="text-muted-foreground">{l.jours} j</span></span>
                {#each Array.from({ length: ch.lits }, (_, i) => String(i + 1)) as n}
                  <span role="cell" class="min-w-0">
                    {#if l.lits[n]}
                      <a href={'#/sejour/' + l.lits[n].id} data-test={l.lits[n].test ? 'oui' : undefined}
                        class="block min-w-0 rounded-md px-1.5 py-1 hover:bg-secondary/60">
                        <span class={['block break-words font-medium', l.lits[n].test && 'barre']}>{noms(l.lits[n])}</span>
                        <span class={['block text-xs', l.lits[n].etat === 'en_cours' ? 'text-primary' : 'text-muted-foreground']}>
                          {ETATS[l.lits[n].etat]}{l.lits[n].test ? ' · test' : ''}</span>
                      </a>
                    {:else}
                      <span class="px-1.5 text-xs text-muted-foreground" aria-label="Lit libre">·</span>
                    {/if}
                  </span>
                {/each}
              </div>
            {/each}
          </div>
          </Repliable>
          {#if ch.total > ch.lignes.length}
            <Button class="mt-3" variant="outline" size="sm" onclick={plus}>Afficher plus ({ch.total - ch.lignes.length})</Button>
          {/if}
        {/if}
      </section>
    {/each}
  </div>
{/if}
