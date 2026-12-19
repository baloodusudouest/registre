<script>
  // Fiche d'un séjour : tout au même endroit pour les hôtes (dossier § 2).
  // Blocs : Séjour (dates, état, gestes), Invités, Accès (jetons), Annonces (qui a reçu quoi), Journal.
  // Un seul bouton plein par bloc.
  import Repliable from '$lib/components/Repliable.svelte'
  import { onMount } from 'svelte'
  import ArrowLeft from '@lucide/svelte/icons/arrow-left'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import { periode, quand, ETATS, QUOI, noms } from '$lib/format.js'
  import ChoixPersonne from '$lib/components/ChoixPersonne.svelte'
  import Aliments from '$lib/components/Aliments.svelte'
  import Calendrier from '$lib/components/Calendrier.svelte'
  import Souvenirs from '$lib/components/Souvenirs.svelte'
  import { litsOccupes } from '$lib/occupation.js'

  let { id, session, onchange = () => {} } = $props()

  let s = $state(null)
  let erreur = $state('')
  let message = $state('')
  let attente = $state(false)
  let mode = $state('')                 // '', 'dates', 'invites', 'annuler', 'terminer', 'album'
  let arrivee = $state('')
  let depart = $state('')
  let invites = $state([])
  let album = $state('')
  let personnes = $state([])
  let alimentation = $state(null)        // [{nom, personne_id, etat, aliments, a_jour}] lu chez carnet
  let gazette = $state(null)             // {invites: [{nom, journal, etat, pdf}], erreur} lu chez Gazette
  let invit = $state(null)               // {texte, manque} : invitation prête à partager
  let copie = $state('')
  let occupation = $state({ lits: [[]], aujourdhui: '' })   // lit du séjour, sans lui, pour le calendrier (0.6.0)
  // 0.7.0 : 'sejour' | 'souvenirs' ; 0.11.0 : « #/sejour/<id>?onglet=souvenirs » (fiche Personne) ouvre les Souvenirs
  let onglet = $state(new URLSearchParams(location.hash.split('?')[1] || '').get('onglet') === 'souvenirs' ? 'souvenirs' : 'sejour')
  let action = $state('dates')           // 0.7.1 : 'dates' | 'pas_lieu' (boîte « Corriger » d'un séjour repris)
  let motif = $state('')
  let apercu = $state(null)              // {avant, apres, inchange, conflit} : lu au serveur, rien n'est écrit
  let confirme = $state(false)
  let rattache = $state(null)            // 0.7.0 : {rang, invite} : invité repris en cours de rattachement à carnet

  const fini = $derived(s && (s.etat === 'annule' || s.etat === 'termine'))
  const corrigeable = $derived(s && s.repris && s.etat === 'termine')
  const commence = $derived(s && (s.etat === 'en_cours' || s.etat === 'termine'))

  async function lire() {
    try {
      s = await api.get('/api/sejours/' + encodeURIComponent(id))
      erreur = ''
      lireAliments()
      lireGazette()
      lireInvitation()
    } catch (err) {
      erreur = err.message
    }
  }

  async function lireInvitation() {
    try {
      invit = await api.get(`/api/sejours/${encodeURIComponent(id)}/invitation`)
    } catch {
      invit = null
    }
  }

  const MANQUES = { '{lien_acces}': "le jeton d'accès n'est pas encore créé dans Home Assistant",
    '{wifi_ssid}': "le wifi n'est pas réglé dans la stack", '{wifi_mdp}': "le mot de passe du wifi n'est pas réglé",
    '{maison}': 'le nom de la maison est vide (Réglages)' }

  async function partager() {
    copie = ''
    try {
      if (navigator.share) {
        await navigator.share({ text: invit.texte })
        return
      }
      await navigator.clipboard.writeText(invit.texte)
      copie = 'Invitation copiée.'
    } catch {
      copie = "Copie impossible : sélectionne le texte à la main."
    }
  }

  async function lireGazette() {
    try {
      gazette = await api.get(`/api/sejours/${encodeURIComponent(id)}/gazette`)
    } catch (err) {
      gazette = { invites: [], erreur: err.message }
    }
  }

  const ETATS_JOURNAL = { approuve: 'Approuvée', a_relire: 'À relire dans Gazette', en_preparation: 'En préparation',
    a_preparer: 'À préparer', vide: 'Pas encore préparée', sans_fiche: 'Pas de fiche dans Gazette' }

  async function lireAliments() {
    try {
      alimentation = (await api.get(`/api/sejours/${encodeURIComponent(id)}/aliments`)).invites
    } catch {
      alimentation = []
    }
  }

  function ouvrir(m) {
    if (m === 'dates') lireOccupation()
    if (m === 'invites' && !personnes.length) {
      api.get('/api/personnes').then((r) => (personnes = r.personnes)).catch(() => {})
    }
    message = ''
    mode = m
    arrivee = s.arrivee
    depart = s.depart
    invites = s.invites.map((i) => ({ ...i }))
    album = s.album
  }

  let jetonApercu = 0
  async function lireApercu() {
    const mien = ++jetonApercu
    if (!arrivee || !depart) {
      apercu = null
      return
    }
    try {
      const r = await api.post(`/api/sejours/${encodeURIComponent(id)}/corriger-dates`, { arrivee, depart, apercu: true })
      if (mien === jetonApercu) apercu = r
    } catch (err) {
      if (mien === jetonApercu) apercu = { conflit: err.message, inchange: false, avant: null, apres: null }
    }
  }
  $effect(() => {
    if (mode === 'corriger' && action === 'dates') {
      arrivee, depart
      lireApercu()
    }
  })
  function ouvrirCorriger() {
    ouvrir('corriger')
    action = 'dates'
    motif = ''
    confirme = false
    apercu = null
  }
  const corrigerDates = (e) => {
    e.preventDefault()
    faire('corriger-dates', { arrivee, depart }, 'Dates corrigées.')
  }
  const pasEuLieu = (e) => {
    e.preventDefault()
    faire('n-a-pas-eu-lieu', { motif }, "Séjour marqué : n'a pas eu lieu.")
  }

  async function lireOccupation() {
    try {
      const r = await api.get('/api/sejours')
      const ch = r.chambres.find((c) => c.cle === s.chambre)
      occupation = { lits: litsOccupes(r.sejours, s.chambre, ch?.lits ?? s.lit, { sauf: s.id, lit: s.lit }), aujourdhui: r.aujourdhui }
    } catch {
      occupation = { lits: [[]], aujourdhui: '' }      // le serveur vérifie de toute façon à l'enregistrement
    }
  }

  async function faire(chemin, corps, reussite) {
    attente = true
    message = ''
    try {
      s = await api.post(`/api/sejours/${encodeURIComponent(id)}/${chemin}`, corps)
      mode = ''
      message = reussite
      onchange()
      if (chemin === 'invites') lireAliments()
    } catch (err) {
      message = err.message
    }
    attente = false
  }

  const enregistrerDates = (e) => {
    e.preventDefault()
    faire('dates', { arrivee, depart, version: s.version }, 'Dates enregistrées.')
  }
  const enregistrerInvites = (e) => {
    e.preventDefault()
    faire('invites', { invites: invites.filter((i) => i.nom.trim()) }, 'Invités enregistrés.')
  }
  const enregistrerAlbum = (e) => {
    e.preventDefault()
    faire('album', { album }, album ? "Lien d'album enregistré." : "Lien d'album retiré.")
  }

  function ouvrirRattacher(inv, i) {
    if (!personnes.length) api.get('/api/personnes').then((r) => (personnes = r.personnes)).catch(() => {})
    rattache = { rang: i + 1, invite: { nom: inv.nom, personne_id: '' } }
  }
  async function rattacher() {
    await faire('rattacher', { rang: rattache.rang, personne_id: rattache.invite.personne_id }, 'Invité relié à carnet.')
    rattache = null
    lireAliments()
  }

  async function renvoyer(abonne) {
    try {
      const r = await api.post(`/api/envois/${abonne}/${encodeURIComponent(id)}/renvoyer`)
      s = { ...s, envois: r.envois }
    } catch (err) {
      message = err.message
    }
  }

  onMount(lire)
</script>

<a href="#/sejours" class="mb-4 inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
  <ArrowLeft class="size-4" aria-hidden="true" /> Séjours
</a>

{#if erreur}
  <p class="text-sm text-destructive" role="alert">{erreur}</p>
{:else if !s}
  <p class="text-sm text-muted-foreground">Lecture du séjour…</p>
{:else}
  <header class="mb-6">
    <h1 class={['titre break-words', s.test && 'barre']}>{noms(s)}</h1>
    <p class="mt-2 text-muted-foreground">
      {s.chambre_nom}, lit {s.lit}.
      <span class={s.etat === 'en_cours' ? 'text-primary' : ''}>{ETATS[s.etat]}</span>
      {#if s.test}<span class="rounded-full border px-2 py-0.5 text-xs" data-badge="test">Test</span>{/if}
      {#if s.repris}<span class="rounded-full border px-2 py-0.5 text-xs" data-badge="repris">Repris de Home Assistant</span>{/if}
      <span class="text-xs">(n° {s.id_court})</span>
    </p>
  </header>

  {#if commence}
    <div role="tablist" aria-label="Fiche du séjour" class="mb-5 flex gap-2">
      {#each [['sejour', 'Séjour'], ['souvenirs', 'Souvenirs']] as [cle, nom]}
        <button role="tab" aria-selected={onglet === cle} onclick={() => (onglet = cle)}
          class="h-10 rounded-full border px-4 text-sm font-medium aria-selected:bg-foreground aria-selected:text-background">{nom}</button>
      {/each}
    </div>
  {/if}

  {#if message}<p class="mb-4 text-sm" role="status">{message}</p>{/if}

  {#if onglet === 'souvenirs' && commence}
    <Souvenirs {id} {s} {session} />
  {:else}
  <div class="grid gap-4 lg:grid-cols-2">
    <!-- Séjour -->
    <section class="rounded-2xl border bg-card p-5" aria-labelledby="b-sejour">
      <h2 id="b-sejour" class="mb-3 font-medium">Séjour</h2>
      <p class="text-lg tabular-nums">{periode(s.arrivee, s.depart)}</p>
      {#if s.arrivee_detectee}
        <p class="mt-1 text-sm text-muted-foreground">Arrivés dans la chambre le {quand(s.arrivee_detectee)}.</p>
      {/if}

      {#if mode === 'dates'}
        <form class="mt-4 flex flex-col gap-3" onsubmit={enregistrerDates}>
          <Calendrier bind:arrivee bind:depart lits={occupation.lits} min={occupation.aujourdhui}
            arriveeFixe={s.etat === 'en_cours'} id="dates-fiche" />
          {#if s.etat === 'en_cours'}<p class="text-xs text-muted-foreground">Séjour commencé : seul le dernier jour change.</p>{/if}
          <div class="flex gap-2">
            <Button type="submit" disabled={attente || !arrivee || !depart}>Enregistrer les dates</Button>
            <Button type="button" variant="ghost" onclick={() => (mode = '')}>Laisser</Button>
          </div>
        </form>
      {:else if mode === 'annuler'}
        <div class="mt-4 rounded-xl border border-destructive/50 p-4 text-sm">
          <p>Annuler ce séjour ? Home Assistant, Gazette, Sillage et carnet seront prévenus, et le jeton d'accès passera
            dans « Jetons à supprimer ». Un séjour annulé ne se rouvre pas.</p>
          <div class="mt-3 flex gap-2">
            <Button variant="destructive" disabled={attente} onclick={() => faire('annuler', {}, 'Séjour annulé.')}>Annuler le séjour</Button>
            <Button variant="ghost" onclick={() => (mode = '')}>Garder le séjour</Button>
          </div>
        </div>
      {:else if mode === 'terminer'}
        <div class="mt-4 rounded-xl border p-4 text-sm">
          <p>Les invités sont partis ? Le séjour passe « Terminé » et la chambre se libère.</p>
          <div class="mt-3 flex gap-2">
            <Button disabled={attente} onclick={() => faire('terminer', {}, 'Séjour terminé.')}>Séjour terminé</Button>
            <Button variant="ghost" onclick={() => (mode = '')}>Pas encore</Button>
          </div>
        </div>
      {:else if mode === 'corriger'}
        <div class="mt-4 rounded-xl border p-4 text-sm" data-corriger>
          <fieldset class="flex flex-col gap-2">
            <legend class="mb-2 font-medium">Corriger ce séjour repris</legend>
            <label class="flex min-h-10 items-center gap-2"><input type="radio" bind:group={action} value="dates" />
              Corriger les dates</label>
            <label class="flex min-h-10 items-center gap-2"><input type="radio" bind:group={action} value="pas_lieu" />
              N'a pas eu lieu</label>
          </fieldset>
          {#if action === 'dates'}
            <form class="mt-3 flex flex-col gap-3" onsubmit={corrigerDates}>
              <div class="grid grid-cols-2 gap-3">
                <label class="flex flex-col gap-1">Arrivée
                  <input type="date" bind:value={arrivee} class="h-10 rounded-md border bg-background px-2" /></label>
                <label class="flex flex-col gap-1">Départ (inclus)
                  <input type="date" bind:value={depart} class="h-10 rounded-md border bg-background px-2" /></label>
              </div>
              {#if apercu}
                <div data-apercu class="rounded-lg bg-muted/50 p-3">
                  {#if apercu.avant}
                    <p>Avant : <span class="tabular-nums">{periode(apercu.avant.arrivee, apercu.avant.depart)}</span></p>
                    <p>Après : <span class="tabular-nums">{periode(apercu.apres.arrivee, apercu.apres.depart)}</span></p>
                  {/if}
                  {#if apercu.conflit}<p class="mt-1 text-destructive" role="alert">{apercu.conflit}</p>
                  {:else if apercu.inchange}<p class="mt-1 text-muted-foreground">Rien ne change.</p>
                  {:else}<p class="mt-1 text-muted-foreground">Le séjour reste « Terminé ». L'évènement d'origine de
                    Home Assistant suit, avec son titre, sa description et son lieu.</p>{/if}
                </div>
              {/if}
              <div class="flex gap-2">
                <Button type="submit" disabled={attente || session.lecture_seule || !apercu || apercu.conflit || apercu.inchange}>
                  Corriger les dates</Button>
                <Button type="button" variant="ghost" onclick={() => (mode = '')}>Laisser</Button>
              </div>
            </form>
          {:else}
            <form class="mt-3 flex flex-col gap-3" onsubmit={pasEuLieu}>
              <label class="flex flex-col gap-1">Motif (facultatif)
                <input type="text" bind:value={motif} maxlength="200" class="h-10 rounded-md border bg-background px-2" /></label>
              <div data-apercu class="rounded-lg bg-muted/50 p-3">
                <p>Avant : <span class="tabular-nums">{periode(s.arrivee, s.depart)}</span>, Terminé</p>
                <p>Après : Annulé ; l'évènement d'origine de Home Assistant est supprimé (une série répétée n'est jamais
                  touchée : elle va dans « À traiter »).</p>
              </div>
              <label class="flex min-h-10 items-center gap-2"><input type="checkbox" bind:checked={confirme} />
                Oui, ce séjour n'a pas eu lieu</label>
              <div class="flex gap-2">
                <Button type="submit" variant="destructive" disabled={attente || session.lecture_seule || !confirme}>
                  N'a pas eu lieu</Button>
                <Button type="button" variant="ghost" onclick={() => (mode = '')}>Laisser</Button>
              </div>
            </form>
          {/if}
          {#if session.lecture_seule}<p class="mt-2 text-xs text-muted-foreground">Mode lecture seule : rien n'est corrigé.</p>{/if}
        </div>
      {:else if !fini}
        <div class="mt-4 flex flex-wrap gap-2">
          <Button onclick={() => ouvrir('dates')}>Modifier les dates</Button>
          {#if s.etat === 'en_cours' && !s.arrivee_detectee}
            <Button variant="outline" disabled={attente} onclick={() => faire('arrivee', {}, 'Arrivée notée.')}>Noter l'arrivée</Button>
          {/if}
          {#if s.etat === 'en_cours'}
            <Button variant="outline" onclick={() => ouvrir('terminer')}>Séjour terminé</Button>
          {/if}
          <Button variant="ghost" class="text-destructive" onclick={() => ouvrir('annuler')}>Annuler le séjour</Button>
        </div>
      {/if}
      {#if corrigeable && mode !== 'corriger'}
        <div class="mt-4">
          <Button variant="outline" disabled={session.lecture_seule} onclick={ouvrirCorriger}>Corriger</Button>
        </div>
      {/if}
      <!-- 0.7.0 : « test » : sur tout séjour, terminé compris. Il ne compte plus pour Gazette ni pour « habitué ». -->
      <div class="mt-4 border-t pt-4 text-sm">
        {#if s.test}
          <p class="mb-2 text-muted-foreground">Séjour marqué « test » : il ne compte ni pour Gazette ni pour « habitué ».</p>
          <Button variant="outline" disabled={attente || session.lecture_seule} onclick={() => faire('test', { test: false }, 'Marque « test » retirée.')}>
            Retirer la marque « test »</Button>
        {:else}
          <Button variant="outline" disabled={attente || session.lecture_seule} onclick={() => faire('test', { test: true }, 'Séjour marqué comme test.')}>
            Marquer comme test</Button>
        {/if}
        {#if session.lecture_seule}<p class="mt-2 text-xs text-muted-foreground">Mode lecture seule : pas de marque « test ».</p>{/if}
      </div>
    </section>

    <!-- Invités -->
    <section class="rounded-2xl border bg-card p-5" aria-labelledby="b-invites">
      <h2 id="b-invites" class="mb-3 font-medium">Invités</h2>
      {#if mode === 'invites'}
        <form class="flex flex-col gap-3" onsubmit={enregistrerInvites}>
          {#each invites as inv, i}
            <ChoixPersonne bind:invite={invites[i]} {personnes} libelle={`Invité ${i + 1}`} id={String(i)} />
          {/each}
          {#if invites.length < 4}
            <button type="button" class="self-start text-sm text-primary" onclick={() => (invites = [...invites, { nom: '', personne_id: '' }])}>
              Ajouter un invité</button>
          {/if}
          <div class="flex gap-2">
            <Button type="submit" disabled={attente}>Enregistrer les invités</Button>
            <Button type="button" variant="ghost" onclick={() => (mode = '')}>Laisser</Button>
          </div>
        </form>
      {:else}
        <Repliable titre="Invités du séjour" nombre={s.invites.length}>
        <ul class="flex flex-col gap-4">
          {#each s.invites as inv, i}
            <li>
              <div class="flex items-baseline justify-between gap-2">
                <span class="font-medium">{inv.nom}</span>
                <span class="text-xs text-muted-foreground">
                  {#if s.habitues.includes(inv.personne_id)}Habitué{:else if !inv.personne_id}Pas encore relié à carnet{/if}
                </span>
              </div>
              {#if !inv.personne_id && s.cree_par === 'reprise'}
                {#if rattache?.rang === i + 1}
                  <div class="mt-2 flex flex-col gap-2" data-rattacher>
                    <ChoixPersonne bind:invite={rattache.invite} {personnes} libelle="Personne de carnet" id={'r' + i} />
                    <div class="flex gap-2">
                      <Button size="sm" disabled={attente || !rattache.invite.personne_id || session.lecture_seule} onclick={rattacher}>Relier</Button>
                      <Button size="sm" variant="ghost" onclick={() => (rattache = null)}>Laisser</Button>
                    </div>
                  </div>
                {:else}
                  <button class="mt-1 text-sm text-primary underline-offset-4 hover:underline" onclick={() => ouvrirRattacher(inv, i)}>
                    Relier à carnet</button>
                {/if}
              {/if}
              {#if alimentation === null}
                <p class="mt-1 text-xs text-muted-foreground">Lecture de l'alimentation…</p>
              {:else if alimentation[i]}
                {#key alimentation[i]}
                  <Aliments invite={alimentation[i]} modifiable={!fini} />
                {/key}
              {/if}
            </li>
          {/each}
        </ul>
        </Repliable>
        {#if !fini}
          <Button class="mt-4" variant="outline" onclick={() => ouvrir('invites')}>Modifier les invités</Button>
        {/if}
      {/if}
    </section>

    <!-- Accès -->
    <section class="rounded-2xl border bg-card p-5" aria-labelledby="b-acces">
      <h2 id="b-acces" class="mb-3 font-medium">Accès</h2>
      {#if !s.jetons.length}
        <p class="text-sm text-muted-foreground">
          {fini ? 'Aucun jeton.' : "Le jeton d'accès sera créé par Home Assistant dès qu'il sera relié."}</p>
      {:else}
        <Repliable titre="Jetons d'accès" nombre={s.jetons.length}>
        <ul class="flex flex-col gap-2 text-sm">
          {#each s.jetons as j}
            <li class="flex items-baseline justify-between gap-2">
              <span class="min-w-0 truncate">{j.nom_jeton}</span>
              <span class={['shrink-0 text-xs', j.etat === 'actif' ? 'text-primary' : 'text-muted-foreground']}>
                {({ demande: 'Demandé à HA', actif: 'Actif', a_supprimer: 'À supprimer dans HA', supprime: 'Supprimé' })[j.etat]}
              </span>
            </li>
          {/each}
        </ul>
        </Repliable>
      {/if}
      {#if !fini && invit}
        <div class="mt-4 border-t pt-4" data-invitation>
          <h3 class="mb-2 text-sm font-medium">Invitation</h3>
          {#if invit.manque.length}
            <p class="mb-2 text-xs text-muted-foreground">Pas encore complète : {invit.manque.map((m) => MANQUES[m] ?? m).join(' ; ')}.</p>
          {/if}
          <p class="max-h-48 overflow-auto rounded-lg border bg-background/40 p-3 text-sm whitespace-pre-line select-all">{invit.texte}</p>
          <div class="mt-3 flex flex-wrap items-center gap-3">
            <Button variant="outline" onclick={partager}>Partager l'invitation</Button>
            {#if s.jetons.some((j) => j.etat === 'actif')}
              <a class="text-sm text-primary underline-offset-4 hover:underline" target="_blank" rel="noreferrer"
                href={`/api/sejours/${encodeURIComponent(id)}/porte-carte.pdf`}>Porte-carte à imprimer (PDF)</a>
            {/if}
            {#if copie}<span class="text-xs text-muted-foreground" role="status">{copie}</span>{/if}
          </div>
        </div>
      {/if}
      <div class="mt-4 border-t pt-4">
        {#if mode === 'album'}
          <form class="flex flex-col gap-2" onsubmit={enregistrerAlbum}>
            <label class="flex flex-col gap-1 text-sm">Lien de l'album partagé
              <input type="url" bind:value={album} placeholder="https://" class="h-10 rounded-lg border border-input bg-transparent px-3" />
            </label>
            <div class="flex gap-2">
              <Button type="submit" variant="outline" disabled={attente}>Enregistrer le lien</Button>
              <Button type="button" variant="ghost" onclick={() => (mode = '')}>Laisser</Button>
            </div>
          </form>
        {:else}
          <p class="text-sm">
            {#if s.album}<a class="text-primary underline-offset-4 hover:underline" href={s.album} target="_blank" rel="noreferrer">Album partagé</a>
            {:else}<span class="text-muted-foreground">Pas d'album partagé.</span>{/if}
            <button class="ml-2 text-sm text-muted-foreground underline-offset-4 hover:underline" onclick={() => ouvrir('album')}>
              {s.album ? 'Changer' : 'Ajouter le lien'}</button>
          </p>
        {/if}
      </div>
    </section>

    <!-- Gazette et Sillage -->
    <section class="rounded-2xl border bg-card p-5" aria-labelledby="b-journaux">
      <h2 id="b-journaux" class="mb-3 font-medium">Gazette et Sillage</h2>
      {#if gazette === null}
        <p class="text-sm text-muted-foreground">Lecture de Gazette…</p>
      {:else if gazette.erreur}
        <p class="text-sm text-muted-foreground">{gazette.erreur}</p>
      {:else}
        <Repliable titre="Journaux" nombre={gazette.invites.length}>
        <ul class="flex flex-col gap-2 text-sm" data-gazette>
          {#each gazette.invites as g, i}
            <li class="flex flex-wrap items-baseline justify-between gap-2">
              <span>{g.nom} · {g.journal === 'recidive' ? `La Récidive n° ${g.numero}` : 'La Gazette'}</span>
              {#if g.pdf}
                <a class="text-primary underline-offset-4 hover:underline" target="_blank" rel="noreferrer"
                  href={`/api/sejours/${encodeURIComponent(id)}/gazette/${i}.pdf`}>Ouvrir le PDF</a>
              {:else}
                <span class="text-xs text-muted-foreground">{ETATS_JOURNAL[g.etat] ?? g.etat}</span>
              {/if}
            </li>
          {/each}
        </ul>
        </Repliable>
      {/if}
      <p class="mt-4 border-t pt-4 text-sm">
        {#if s.sillage?.lien}
          <a class="text-primary underline-offset-4 hover:underline" href={s.sillage.lien} target="_blank" rel="noreferrer">
            Page Sillage de la chambre</a>
        {:else}
          <span class="text-muted-foreground">Pas encore de page Sillage pour la chambre.</span>
        {/if}
      </p>
    </section>

    <!-- Annonces -->
    <section class="rounded-2xl border bg-card p-5" aria-labelledby="b-annonces">
      <h2 id="b-annonces" class="sr-only">Prévenus</h2>
      <Repliable titre="Prévenus" nombre={s.envois.length}>
      <ul class="flex flex-col gap-2 text-sm">
        {#each s.envois as e}
          <li class="flex items-baseline justify-between gap-2">
            <span>{e.libelle}</span>
            <span class="text-right text-xs">
              {#if e.non_concerne}<span class="text-muted-foreground">Non concerné (séjour repris)</span>
              {:else if !e.relie}<span class="text-muted-foreground">Pas relié</span>
              {:else if e.a_jour}<span class="text-primary">À jour</span>
              {:else}
                <span class="text-muted-foreground" title={e.derniere_erreur}>En attente{e.derniere_erreur ? ' : ' + e.derniere_erreur : ''}</span>
                <button class="ml-1 text-primary" onclick={() => renvoyer(e.abonne)}>Renvoyer</button>
              {/if}
            </span>
          </li>
        {/each}
      </ul>
      </Repliable>
    </section>

    <!-- Journal -->
    <section class="rounded-2xl border bg-card p-5 lg:col-span-2" aria-labelledby="b-journal">
      <h2 id="b-journal" class="mb-3 font-medium">Journal</h2>
      <Repliable titre="Journal du séjour" nombre={s.historique.length}>
      <ol class="flex flex-col gap-1.5 text-sm">
        {#each [...s.historique].reverse() as h}
          <li class="flex flex-wrap gap-x-3">
            <span class="w-32 shrink-0 text-muted-foreground tabular-nums">{quand(h.quand)}</span>
            <span>{QUOI[h.quoi] ?? h.quoi}</span>
            <span class="text-muted-foreground">par {h.auteur_nom}</span>
          </li>
        {/each}
      </ol>
      </Repliable>
    </section>
  </div>
  {/if}
{/if}
