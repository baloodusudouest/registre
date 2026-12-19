<script>
  // Réglages : ce qui n'est pas un service. Le maître y trouve les chambres, « Terminer tous les séjours »
  // (remplace le bouton de réinitialisation de Home Assistant) et le journal des écritures ; l'hôte, la version
  // et la déconnexion seulement.
  import Repliable from '$lib/components/Repliable.svelte'
  import { onMount, onDestroy } from 'svelte'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import { quand } from '$lib/format.js'

  let { session, deconnecter } = $props()
  const maitre = $derived(session.role === 'maitre')

  let chambres = $state(null)
  let ecritures = $state([])
  let message = $state('')
  let confirmer = $state(false)
  // 0.5.0 : invitation et porte-carte
  let regl = $state(null)
  let phrases = $state({})
  const BALISES = ['{prenoms}', '{maison}', '{chambre}', '{dates}', '{lien_acces}', '{wifi_ssid}', '{wifi_mdp}']

  // 0.7.0 : reprise de tous les séjours depuis les calendriers de HA (lancée à la main, maître seulement)
  let reprise = $state(null)             // {reprise: {etat, chambre, chambres_faites, chambres_total, rapport…}, lecture_seule, ha_relie, depuis_defaut}
  let depuis = $state('')
  let confirmerReprise = $state(false)
  let sonde

  async function lireReprise() {
    try {
      reprise = await api.get('/api/reprise')
      if (!depuis) depuis = reprise.depuis_defaut
      clearTimeout(sonde)
      if (reprise.reprise.etat === 'en_cours') sonde = setTimeout(lireReprise, 1500)
    } catch (err) {
      message = err.message
    }
  }

  async function lancerReprise() {
    confirmerReprise = false
    try {
      await api.post('/api/reprise', { depuis })
      await lireReprise()
    } catch (err) {
      message = err.message
    }
  }
  onDestroy(() => clearTimeout(sonde))

  async function lire() {
    if (!maitre) return
    lireReprise()
    try {
      chambres = await api.get('/api/chambres')
      ecritures = (await api.get('/api/journal')).ecritures
      regl = (await api.get('/api/reglages')).reglages
      phrases = Object.fromEntries(regl.phrases.map((l) => [l.split('=')[0].trim(), l.split('=').slice(1).join('=').trim()]))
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

  async function enregistrerInvitation(e) {
    e.preventDefault()
    try {
      const corps = { maison: regl.maison, invitation: regl.invitation,
        phrases: Object.entries(phrases).filter(([, v]) => v.trim()).map(([k, v]) => `${k}=${v.trim()}`) }
      regl = (await api.put('/api/reglages', corps)).reglages
      message = 'Invitation et porte-carte enregistrés.'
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

    {#if regl}
      <section class="rounded-2xl border bg-card p-5 md:col-span-2" aria-labelledby="r-invitation">
        <h2 id="r-invitation" class="mb-3 font-medium">Invitation et porte-carte</h2>
        <form class="flex flex-col gap-3" onsubmit={enregistrerInvitation}>
          <label class="flex flex-col gap-1 text-sm">Nom de la maison
            <input bind:value={regl.maison} maxlength="60" class="h-10 rounded-lg border border-input bg-transparent px-3" />
          </label>
          <label class="flex flex-col gap-1 text-sm">Message d'invitation
            <textarea bind:value={regl.invitation} rows="9" maxlength="1500"
              class="rounded-lg border border-input bg-transparent p-3 text-sm"></textarea>
          </label>
          <p class="text-xs text-muted-foreground">Remplies pour chaque séjour : {BALISES.join(' ')}. Le wifi et le lien d'accès
            viennent de la stack et du jeton du séjour.</p>
          <fieldset class="flex flex-col gap-2 text-sm">
            <legend class="mb-1">Phrase au dos du porte-carte</legend>
            {#each chambres?.chambres ?? [] as c (c.cle)}
              <label class="flex flex-col gap-1">{c.nom}
                <input bind:value={phrases[c.cle]} maxlength="140" placeholder="Une phrase pour cette chambre"
                  class="h-10 rounded-lg border border-input bg-transparent px-3" />
              </label>
            {/each}
          </fieldset>
          <Button type="submit" class="self-start">Enregistrer l'invitation</Button>
        </form>
      </section>
    {/if}

    {#if reprise}
      <section class="rounded-2xl border bg-card p-5 md:col-span-2" aria-labelledby="r-reprise" data-reprise>
        <h2 id="r-reprise" class="mb-3 font-medium">Reprise depuis Home Assistant</h2>
        <p class="mb-3 max-w-prose text-sm text-muted-foreground">Lit tous les séjours des calendriers des chambres (passés, en cours et à venir)
          et les note dans Registre. Les évènements douteux (à heure donnée, répétés, titre vide, plus de quatre noms,
          chevauchements) ne deviennent jamais des séjours : ils vont dans « À traiter ». 
          Les séjours déjà finis sont « repris » ; ceux en cours ou à venir deviennent des séjours normaux, avec l'évènement de HA rattaché. Registre copie lui-même <code>registre.db</code> juste avant (copie ratée : pas de reprise) ; pense à la copie du fichier <code>.ics</code> de Home Assistant. Relancer ne crée jamais de doublon.</p>
        {#if reprise.lecture_seule}
          <p class="text-sm text-muted-foreground" role="status">Mode lecture seule : la reprise n'écrit rien et ne se lance pas.</p>
        {:else if !reprise.ha_relie}
          <p class="text-sm text-muted-foreground" role="status">Home Assistant n'est pas relié : rien à reprendre.</p>
        {:else if reprise.reprise.etat === 'en_cours'}
          <p class="text-sm" role="status">Reprise en cours : chambre {reprise.reprise.chambre || '…'} ({reprise.reprise.chambres_faites}/{reprise.reprise.chambres_total}).</p>
        {:else}
          <label class="mb-3 flex max-w-xs flex-col gap-1 text-sm">Lire à partir du
            <input type="date" bind:value={depuis} class="h-10 rounded-lg border border-input bg-transparent px-3" />
          </label>
          {#if confirmerReprise}
            <div class="flex flex-wrap gap-2">
              <Button onclick={lancerReprise}>Oui, copies faites : lancer la reprise</Button>
              <Button variant="ghost" onclick={() => (confirmerReprise = false)}>Laisser</Button>
            </div>
          {:else}
            <Button variant="outline" onclick={() => (confirmerReprise = true)}>Lancer la reprise des séjours</Button>
          {/if}
        {/if}
        {#if reprise.reprise.etat === 'erreur'}
          <p class="mt-3 text-sm text-destructive" role="alert">La reprise s'est arrêtée : {reprise.reprise.message}. Relance-la : elle reprend où elle s'est arrêtée.</p>
        {/if}
        {#if reprise.reprise.rapport}
          {@const r = reprise.reprise.rapport}
          <ul class="mt-4 flex flex-col gap-1 text-sm" data-rapport>
            <li>{r.crees} séjour{r.crees > 1 ? 's' : ''} repris, {r.deja} déjà connu{r.deja > 1 ? 's' : ''}.</li>
            <li>{r.a_verifier} évènement{r.a_verifier > 1 ? 's' : ''} à vérifier dont {r.chevauchements} chevauchement{r.chevauchements > 1 ? 's' : ''} et {r.doublons} doublon{r.doublons > 1 ? 's' : ''} probable{r.doublons > 1 ? 's' : ''}.</li>
            <li>{r.invites_a_rattacher} invité{r.invites_a_rattacher > 1 ? 's' : ''} à rattacher à carnet.</li>
            <li>Copie de sécurité faite avant la reprise : <code class="break-all">{r.copie}</code> (dossier de données).</li>
            <li>Marqueur posé sur {r.marqueurs_poses} évènement{r.marqueurs_poses > 1 ? 's' : ''}, {r.marqueurs_non_poses} non posé{r.marqueurs_non_poses > 1 ? 's' : ''}.</li>
            {#each r.erreurs as e}<li class="text-destructive">{e.chambre ? e.chambre + ' : ' : ''}{e.message}</li>{/each}
          </ul>
        {/if}
      </section>
    {/if}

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
        <Repliable titre="Écritures" nombre={ecritures.length}>
        <ol class="flex flex-col gap-1 text-sm">
          {#each ecritures as e}
            <li class="flex flex-wrap gap-x-3">
              <span class="w-32 shrink-0 tabular-nums text-muted-foreground">{quand(e.quand)}</span>
              <span>{e.service} : {e.quoi}</span>
              {#if e.sejour_id}<a class="text-muted-foreground hover:underline" href={'#/sejour/' + e.sejour_id}>n° {e.sejour_id.slice(-6)}</a>{/if}
            </li>
          {/each}
        </ol>
        </Repliable>
      {/if}
    </section>
  {/if}

  <section class="rounded-2xl border bg-card p-5 md:col-span-2" aria-labelledby="r-version">
    <h2 id="r-version" class="mb-3 font-medium">Registre {session.version}</h2>
    <p class="mb-3 text-sm text-muted-foreground">Connecté comme {session.nom}.</p>
    <Button variant="outline" onclick={deconnecter}>Se déconnecter</Button>
  </section>
</div>
