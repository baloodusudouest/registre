<script>
  // Personnes : toutes celles qui ont au moins un séjour, avec une recherche. Les personnes de carnet (fiche,
  // allergies, journaux) se distinguent des noms libres (saisis à la main, sans fiche).
  import { onMount } from 'svelte'
  import { api } from '$lib/api.js'
  import Vide from '$lib/components/Vide.svelte'
  import Attente from '$lib/components/Attente.svelte'

  let q = $state('')
  let liste = $state(null)
  let erreur = $state('')
  let minuteur

  async function lire() {
    try {
      liste = (await api.get('/api/annuaire?q=' + encodeURIComponent(q.trim()))).personnes
      erreur = ''
    } catch (err) {
      erreur = err.message
    }
  }
  function chercher() {
    clearTimeout(minuteur)
    minuteur = setTimeout(lire, 200)
  }
  onMount(lire)
</script>

<h1 class="titre mb-6">Personnes</h1>
<input type="search" bind:value={q} oninput={chercher} aria-label="Chercher une personne" placeholder="Chercher une personne…"
  class="mb-5 h-10 w-full max-w-md rounded-lg border border-input bg-transparent px-3 text-courant" />

{#if erreur}
  <p class="text-secondaire text-destructive" role="alert">{erreur}</p>
{:else if !liste}
  <Attente forme="liste" nombre={4} libelle="Lecture des personnes…" />
{:else if !liste.length}
  <Vide titre={q.trim() ? 'Personne ne porte ce nom.' : "Aucune personne n'a encore de séjour."} ton="calme" />
{:else}
  <ul class="max-w-2xl divide-y rounded-2xl border bg-card" data-personnes>
    {#each liste as p (p.cle)}
      <li>
        <a href={'#/personne/' + encodeURIComponent(p.cle)} class="flex items-baseline justify-between gap-3 px-4 py-3 hover:bg-secondary/60">
          <span class="min-w-0">
            <span class="block truncate font-medium">{p.nom}</span>
            <span class="block text-petit text-muted-foreground">{p.relie ? 'carnet' : 'Nom libre'}</span>
          </span>
          <span class="shrink-0 text-petit text-muted-foreground">{p.sejours} séjour{p.sejours > 1 ? 's' : ''}</span>
        </a>
      </li>
    {/each}
  </ul>
{/if}
