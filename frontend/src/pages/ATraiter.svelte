<script>
  // À traiter : une tuile par sorte de chose qui attend un geste humain, avec son nombre.
  import { onMount } from 'svelte'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import { quand, periodeCourte } from '$lib/format.js'
  import MotLivreOr from '$lib/components/MotLivreOr.svelte'
  import AllerALaTuile from '$lib/services/AllerALaTuile.svelte'

  let { session, onchange = () => {} } = $props()
  let tuiles = $state(null)
  let erreur = $state('')
  let message = $state('')

  const AIDE = {
    annonces: "Ces services n'ont pas accusé réception depuis plus d'une heure. Registre réessaie seul toutes les 10 minutes.",
    jetons: "À supprimer à la main dans Home Assistant (Paramètres, onglet Guest), puis à cocher ici.",
    chambres: '',
    version: "Ces séjours (repris ou marqués « test ») attendent que Gazette, Sillage ou carnet soient à jour : ils annoncent leurs capacités dans /health. Rien à faire ici, sauf mettre ces applis à jour.",
    evenements: "Évènements de calendrier repris mais douteux : jamais transformés en séjour tout seuls. Note le séjour à la main (Nouveau séjour) si besoin, puis écarte l'évènement.",
    rattacher: "Invités de séjours repris restés en nom libre. Ouvre le séjour, « Relier à carnet » : le nom ne change pas, seule la fiche carnet est rattachée.",
    jetons_rattacher: "Séjours repris d'un évènement de HA dont le jeton d'invité existe déjà dans HA : Registre ne peut pas le retrouver sans jeton administrateur (REGISTRE_HA_TOKEN_ADMIN) et n'en crée pas un second. À rattacher à la main, puis à cocher.",
    ha_a_corriger: "Séjours repris corrigés (dates, ou « n'a pas eu lieu ») dont l'évènement d'origine est une série répétée ou à heure donnée : Registre n'y touche jamais. À corriger ou supprimer à la main dans le calendrier de Home Assistant, puis à cocher.",
    mots: "Mots du livre d'or rattachés à aucun séjour. « Ranger » : rattacher à un séjour, changer le signataire, laisser hors séjour (le mot reste chez carnet) ou supprimer (maître seulement). Rien n'est gardé ici : carnet enregistre chaque geste.",
  }
  const PAGE = 30
  let afficher = $state({})              // tuile → nombre d'éléments montrés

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

  async function ecarter(e) {
    try {
      await api.post(`/api/evenements-a-verifier/${e.id}/ecarter`)
      await lire()
    } catch (err) {
      message = err.message
    }
  }

  async function nomLibre(e) {
    try {
      await api.post(`/api/sejours/${encodeURIComponent(e.sejour_id)}/nom-libre`, { rang: e.rang })
      await lire()
    } catch (err) {
      message = err.message
    }
  }

  async function jetonRattache(e) {
    try {
      await api.post(`/api/sejours/${encodeURIComponent(e.sejour_id)}/jeton-rattache`)
      await lire()
    } catch (err) {
      message = err.message
    }
  }

  async function evenementCorrige(e) {
    try {
      await api.post(`/api/sejours/${encodeURIComponent(e.sejour_id)}/evenement-corrige`)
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

<AllerALaTuile pret={tuiles !== null} />

{#if tuiles}
  {#if tuiles.every((t) => t.nombre === 0)}
    <p class="text-muted-foreground">Rien n'attend. Tous les services sont à jour.</p>
  {/if}
  <div class="grid gap-4 md:grid-cols-2">
    {#each tuiles as t}
      <section id={t.id.replaceAll('_', '-')} class={['rounded-2xl border p-5', t.nombre ? 'bg-card' : 'bg-transparent']} aria-labelledby={'t-' + t.id}>
        <div class="flex items-baseline justify-between gap-3">
          <h2 id={'t-' + t.id} class="font-medium">{t.nom}</h2>
          <span class={['chiffre text-3xl', t.nombre ? 'text-primary' : 'text-muted-foreground']}>{t.nombre}</span>
        </div>
        {#if t.nombre && AIDE[t.id]}<p class="mt-2 text-sm text-muted-foreground">{AIDE[t.id]}</p>{/if}
        {#if t.nombre}
          <ul class="mt-3 flex flex-col divide-y text-sm">
            {#each t.elements.slice(0, afficher[t.id] ?? PAGE) as e, i}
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
                {:else if t.id === 'version'}
                  <span>{e.libelle}</span><span class="text-muted-foreground">{e.nombre} annonce{e.nombre > 1 ? 's' : ''}</span>
                {:else if t.id === 'evenements'}
                  <span class="min-w-0">
                    <span class="block break-words font-medium">{e.titre.trim() || '(titre vide)'}</span>
                    <span class="block text-xs text-muted-foreground">{e.chambre}{e.debut ? ' · ' + periodeCourte(e.debut, e.fin || e.debut) : ''}</span>
                    <span class="block text-xs text-muted-foreground">{e.raison}</span>
                  </span>
                  <Button size="sm" variant="outline" disabled={session.lecture_seule} onclick={() => ecarter(e)}>Écarter</Button>
                {:else if t.id === 'rattacher'}
                  <span class="min-w-0">
                    <span class="block break-words font-medium">{e.nom}</span>
                    <span class="block text-xs text-muted-foreground">{e.chambre_nom} · {periodeCourte(e.arrivee, e.depart)}</span>
                  </span>
                  <span class="flex flex-wrap items-center gap-3">
                    <a class="text-primary underline-offset-4 hover:underline" href={'#/sejour/' + e.sejour_id}>Relier à carnet</a>
                    <Button size="sm" variant="ghost" disabled={session.lecture_seule} onclick={() => nomLibre(e)}>Garder en nom libre</Button>
                  </span>
                {:else if t.id === 'jetons_rattacher'}
                  <span class="min-w-0">
                    <a class="block break-words font-medium hover:underline" href={'#/sejour/' + e.sejour_id}>{e.noms}</a>
                    <span class="block text-xs text-muted-foreground">{e.chambre_nom} · {periodeCourte(e.arrivee, e.depart)}</span>
                  </span>
                  <Button size="sm" variant="outline" disabled={session.lecture_seule} onclick={() => jetonRattache(e)}>Rattaché à la main</Button>
                {:else if t.id === 'ha_a_corriger'}
                  <span class="min-w-0">
                    <a class="block break-words font-medium hover:underline" href={'#/sejour/' + e.sejour_id}>{e.noms}</a>
                    <span class="block text-xs text-muted-foreground">{e.chambre_nom} · {periodeCourte(e.arrivee, e.depart)}</span>
                    <span class="block text-xs">{e.raison}</span>
                  </span>
                  <Button size="sm" variant="outline" disabled={session.lecture_seule} onclick={() => evenementCorrige(e)}>Corrigé à la main</Button>
                {:else if t.id === 'mots'}
                  <div class="min-w-0 flex-1">
                    <MotLivreOr mot={e} rangement={t.rangement} maitre={session.role === 'maitre'}
                      ontermine={(m) => { message = m; lire() }} />
                  </div>
                {:else}
                  <span>{e.message}</span>
                {/if}
              </li>
            {/each}
          </ul>
          {#if t.elements.length > (afficher[t.id] ?? PAGE)}
            <Button class="mt-2" size="sm" variant="ghost" onclick={() => (afficher[t.id] = (afficher[t.id] ?? PAGE) + PAGE)}>Afficher plus</Button>
          {/if}
        {/if}
        {#if t.erreur}<p class="mt-2 text-xs text-muted-foreground" role="status">{t.erreur}</p>{/if}
        {#if t.id === 'mots' && t.nombre && t.rangement && !t.rangement.possible}
          <p class="mt-2 text-xs text-muted-foreground" role="status" data-mots-lecture-seule>{t.rangement.message}</p>
        {/if}
      </section>
    {/each}
  </div>
{/if}
