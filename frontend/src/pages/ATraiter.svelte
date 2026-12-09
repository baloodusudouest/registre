<script>
  // À traiter : une tuile par sorte de chose qui attend un geste humain, avec son nombre.
  import { onMount } from 'svelte'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import { quand } from '$lib/format.js'

  let { session, onchange = () => {} } = $props()
  let tuiles = $state(null)
  let erreur = $state('')
  let message = $state('')

  const AIDE = {
    annonces: "Ces services n'ont pas accusé réception depuis plus d'une heure. Registre réessaie seul toutes les 10 minutes.",
    jetons: "À supprimer à la main dans Home Assistant (Paramètres, onglet Guest), puis à cocher ici.",
    chambres: '',
  }

  async function lire() {
    try {
      tuiles = (await api.get('/api/a-traiter')).tuiles
      onchange()
    } catch (err) {
      erreur = err.message
    }
  }

  async function renvoyer(e) {
    message = ''
    try {
      const r = await api.post(`/api/envois/${e.abonne}/${encodeURIComponent(e.sejour_id)}/renvoyer`)
      message = r.ok ? `${e.libelle} a reçu l'annonce.` : `${e.libelle} ne l'a toujours pas reçue.`
      await lire()
    } catch (err) {
      message = err.message
    }
  }

  async function supprime(j) {
    try {
      await api.post(`/api/jetons/${j.id}/supprime`)
      await lire()
    } catch (err) {
      message = err.message
    }
  }

  onMount(lire)
</script>

<h1 class="titre mb-6">À traiter</h1>
{#if erreur}<p class="text-sm text-destructive" role="alert">{erreur}</p>{/if}
{#if message}<p class="mb-4 text-sm" role="status">{message}</p>{/if}

{#if tuiles}
  {#if tuiles.every((t) => t.nombre === 0)}
    <p class="text-muted-foreground">Rien n'attend. Tous les services sont à jour.</p>
  {/if}
  <div class="grid gap-4 md:grid-cols-2">
    {#each tuiles as t}
      <section class={['rounded-2xl border p-5', t.nombre ? 'bg-card' : 'bg-transparent']} aria-labelledby={'t-' + t.id}>
        <div class="flex items-baseline justify-between gap-3">
          <h2 id={'t-' + t.id} class="font-medium">{t.nom}</h2>
          <span class={['chiffre text-3xl', t.nombre ? 'text-primary' : 'text-muted-foreground']}>{t.nombre}</span>
        </div>
        {#if t.nombre && AIDE[t.id]}<p class="mt-2 text-sm text-muted-foreground">{AIDE[t.id]}</p>{/if}
        {#if t.nombre}
          <ul class="mt-3 flex flex-col divide-y text-sm">
            {#each t.elements as e, i}
              <li class="flex flex-wrap items-center justify-between gap-2 py-2">
                {#if t.id === 'annonces'}
                  <span class="min-w-0">
                    <a class="font-medium hover:underline" href={'#/sejour/' + e.sejour_id}>{e.libelle}, séjour n° {e.sejour_id.slice(-6)}</a>
                    <span class="block text-xs text-muted-foreground">Depuis {quand(e.depuis)} : {e.derniere_erreur}</span>
                  </span>
                  <Button size="sm" variant={i === 0 ? 'default' : 'outline'} onclick={() => renvoyer(e)}>Renvoyer</Button>
                {:else if t.id === 'jetons'}
                  <a class="min-w-0 truncate hover:underline" href={'#/sejour/' + e.sejour_id}>{e.nom_jeton}</a>
                  <Button size="sm" variant={i === 0 ? 'default' : 'outline'} onclick={() => supprime(e)}>Supprimé dans HA</Button>
                {:else}
                  <span>{e.message}</span>
                {/if}
              </li>
            {/each}
          </ul>
        {/if}
      </section>
    {/each}
  </div>
{/if}
