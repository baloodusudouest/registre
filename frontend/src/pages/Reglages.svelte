<script>
  // Réglages : ce qui n'est pas un service. Le maître y trouve les chambres, « Terminer tous les séjours »
  // (remplace le bouton de réinitialisation de Home Assistant) et le journal des écritures ; l'hôte, la version
  // et la déconnexion seulement.
  import { onMount } from 'svelte'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import { quand } from '$lib/format.js'

  let { session, deconnecter } = $props()
  const maitre = $derived(session.role === 'maitre')

  let chambres = $state(null)
  let ecritures = $state([])
  let message = $state('')
  let confirmer = $state(false)

  async function lire() {
    if (!maitre) return
    try {
      chambres = await api.get('/api/chambres')
      ecritures = (await api.get('/api/journal')).ecritures
    } catch (err) {
      message = err.message
    }
  }

  async function recharger() {
    try {
      chambres = await api.post('/api/chambres/recharger')
      message = chambres.erreur || `${chambres.chambres.length} chambre(s) lue(s).`
    } catch (err) {
      message = err.message
    }
  }

  async function terminerTous() {
    try {
      const r = await api.post('/api/terminer-tous')
      message = `${r.termines.length} séjour(s) terminé(s).`
      confirmer = false
    } catch (err) {
      message = err.message
    }
  }

  onMount(lire)
</script>

<h1 class="titre mb-6">Réglages</h1>
{#if message}<p class="mb-4 text-sm" role="status">{message}</p>{/if}

<div class="grid gap-4 md:grid-cols-2">
  {#if maitre}
    <section class="rounded-2xl border bg-card p-5" aria-labelledby="r-chambres">
      <h2 id="r-chambres" class="mb-3 font-medium">Chambres</h2>
      {#if chambres?.erreur}<p class="mb-2 text-sm text-destructive">{chambres.erreur}</p>{/if}
      <ul class="mb-3 flex flex-col gap-1 text-sm">
        {#each chambres?.chambres ?? [] as c}
          <li>{c.nom} <span class="text-muted-foreground">({c.lits} lit{c.lits > 1 ? 's' : ''}{c.calendrier ? ', ' + c.calendrier : ''})</span></li>
        {/each}
      </ul>
      <p class="mb-3 text-xs text-muted-foreground">Lues dans le fichier chambres.json du dossier de données.</p>
      <Button variant="outline" onclick={recharger}>Relire le fichier</Button>
    </section>

    <section class="rounded-2xl border bg-card p-5" aria-labelledby="r-fin">
      <h2 id="r-fin" class="mb-3 font-medium">Fin des séjours</h2>
      <p class="mb-3 text-sm text-muted-foreground">Tous les invités sont partis : passer d'un coup tous les séjours en cours à « Terminé ».
        Les chambres se remettent à zéro dans Home Assistant.</p>
      {#if confirmer}
        <div class="flex gap-2">
          <Button variant="destructive" onclick={terminerTous}>Terminer tous les séjours</Button>
          <Button variant="ghost" onclick={() => (confirmer = false)}>Laisser</Button>
        </div>
      {:else}
        <Button variant="outline" onclick={() => (confirmer = true)}>Terminer tous les séjours en cours</Button>
      {/if}
    </section>

    <section class="rounded-2xl border bg-card p-5 md:col-span-2" aria-labelledby="r-journal">
      <h2 id="r-journal" class="mb-3 font-medium">Écritures chez les services</h2>
      {#if !ecritures.length}
        <p class="text-sm text-muted-foreground">Rien d'écrit pour l'instant.</p>
      {:else}
        <ol class="flex flex-col gap-1 text-sm">
          {#each ecritures as e}
            <li class="flex flex-wrap gap-x-3">
              <span class="w-32 shrink-0 tabular-nums text-muted-foreground">{quand(e.quand)}</span>
              <span>{e.service} : {e.quoi}</span>
              <a class="text-muted-foreground hover:underline" href={'#/sejour/' + e.sejour_id}>n° {e.sejour_id.slice(-6)}</a>
            </li>
          {/each}
        </ol>
      {/if}
    </section>
  {/if}

  <section class="rounded-2xl border bg-card p-5 md:col-span-2" aria-labelledby="r-version">
    <h2 id="r-version" class="mb-3 font-medium">Registre {session.version}</h2>
    <p class="mb-3 text-sm text-muted-foreground">Connecté comme {session.nom}.</p>
    <Button variant="outline" onclick={deconnecter}>Se déconnecter</Button>
  </section>
</div>
