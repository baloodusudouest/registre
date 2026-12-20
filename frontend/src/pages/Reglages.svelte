<script>
  // « Réglages » (socle 0.17.0, format.md § 8) : seulement ce qui est propre à Registre, par fonction ; puis le commun, toujours
  // dans cet ordre : Restaurer les réglages, Journal, lignes d'état, version et déconnexion.
  //  - Chambres (lecture du fichier), Invitation et porte-carte (un seul « Enregistrer », en pourtour seul tant que rien n'a
  //    changé), Reprise depuis Home Assistant et Fin des séjours : des ACTIONS qui n'ont rien d'un réglage, gardées ici car
  //    elles ne concernent aucun service en particulier.
  //  - Tout geste qui efface ou clôt d'un coup passe par BoutonMaintenu.
  //  - L'hôte ne voit que les lignes d'état, la version et la déconnexion.
  //  - Aucun nom de variable, d'identifiant, de chemin ni de date au format machine à l'écran.
  import { onMount, onDestroy } from 'svelte'
  import { api } from '$lib/api.js'
  import { NOM_APPLI } from '$lib/config.js'
  import { dateCourte } from '$lib/dates.ts'
  import { Button } from '$lib/components/ui/button/index.js'
  import Champ from '$lib/components/Champ.svelte'
  import BoutonMaintenu from '$lib/components/BoutonMaintenu.svelte'
  import Journal from '$lib/components/Journal.svelte'
  import Attente from '$lib/components/Attente.svelte'

  let { session, deconnecter, onversion = () => {} } = $props()
  const maitre = $derived(session.role === 'maitre')

  // Noms affichés des réglages : UNE seule table, celle du serveur (REGLAGES_LIBELLES, rendue par GET /api/reglages dans
  // `noms`), la même que celle du Journal. Tant qu'elle n'est pas lue, ou pour une clé inconnue : jamais le nom technique.
  let noms = $state({})
  const nom = (cle) => noms[cle] ?? 'Un autre réglage'

  let chambres = $state(null)
  let message = $state('')
  let journal = $state(null)           // le Journal est rechargé par journal.lire(), jamais recréé

  // ------------------------------------------------------------ invitation et porte-carte
  let regl = $state(null)              // ce que le serveur garde
  let brouillon = $state({ maison: '', invitation: '', phrases: {} })
  let messageInvitation = $state('')
  let enregistrement = $state(false)
  const BALISES = ['{prenoms}', '{maison}', '{chambre}', '{dates}', '{lien_acces}', '{wifi_ssid}', '{wifi_mdp}']

  const versPhrases = (liste) => Object.fromEntries((liste ?? []).map((l) => [l.split('=')[0].trim(), l.split('=').slice(1).join('=').trim()]))
  const phrasesEnvoyees = (p) => Object.entries(p).filter(([, v]) => (v ?? '').trim()).map(([k, v]) => `${k}=${v.trim()}`)
  function prendre(r, tableau) {
    if (tableau) noms = tableau
    regl = { maison: r.maison ?? '', invitation: r.invitation ?? '', phrases: versPhrases(r.phrases) }
    brouillon = { maison: regl.maison, invitation: regl.invitation, phrases: { ...regl.phrases } }
  }
  const modifie = $derived(
    !!regl && (brouillon.maison !== regl.maison || brouillon.invitation !== regl.invitation
      || JSON.stringify(phrasesEnvoyees(brouillon.phrases)) !== JSON.stringify(phrasesEnvoyees(regl.phrases))),
  )

  async function enregistrerInvitation(e) {
    e.preventDefault()
    enregistrement = true
    messageInvitation = ''
    try {
      prendre((await api.put('/api/reglages', { maison: brouillon.maison, invitation: brouillon.invitation,
        phrases: phrasesEnvoyees(brouillon.phrases) })).reglages)
      messageInvitation = 'Invitation et porte-carte enregistrés.'
      journal?.lire()
    } catch (err) {
      messageInvitation = err.message
    }
    enregistrement = false
  }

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

  async function recharger() {
    try {
      chambres = await api.post('/api/chambres/recharger')
      message = chambres.erreur || `${chambres.chambres.length} chambre${chambres.chambres.length > 1 ? 's' : ''} lue${chambres.chambres.length > 1 ? 's' : ''}.`
    } catch (err) {
      message = err.message
    }
  }

  async function terminerTous() {
    try {
      const r = await api.post('/api/terminer-tous')
      message = `${r.termines.length} séjour${r.termines.length > 1 ? 's' : ''} terminé${r.termines.length > 1 ? 's' : ''}.`
      journal?.lire()
    } catch (err) {
      message = err.message
    }
  }

  // ------------------------------------------------------------ restaurer
  let dates = $state(null)          // null : pas encore demandé
  let choisie = $state('')
  let apercu = $state(null)         // { le, version, differences }
  let confirmer = $state(false)
  let messageRestaurer = $state('')
  let attenteRestaurer = $state(false)
  let lectureDates = $state(false)

  async function lireDates() {
    messageRestaurer = ''
    lectureDates = true
    try {
      dates = (await api.get('/api/restaurer')).dates
      if (dates.length && !choisie) await choisir(dates[0])
    } catch (err) {
      dates = []
      messageRestaurer = err.message
    }
    lectureDates = false
  }

  async function choisir(le) {
    choisie = le
    apercu = null
    confirmer = false
    messageRestaurer = ''
    if (!le) return
    try {
      apercu = await api.get('/api/restaurer?le=' + encodeURIComponent(le))
    } catch (err) {
      messageRestaurer = err.message
    }
  }

  async function restaurer() {
    attenteRestaurer = true
    try {
      const r = await api.post('/api/restaurer', { le: choisie })
      prendre(r.reglages)
      messageRestaurer = `${r.appliques.length} réglage${r.appliques.length > 1 ? 's' : ''} restauré${r.appliques.length > 1 ? 's' : ''}`
        + (r.ignores.length ? ` ; ignoré${r.ignores.length > 1 ? 's' : ''} (valeur d'une autre version) : ${r.ignores.map(nom).join(', ')}.` : '.')
      apercu = { ...apercu, differences: [] }
      journal?.lire()
    } catch (err) {
      messageRestaurer = err.message
    }
    confirmer = false
    attenteRestaurer = false
  }

  function valeur(v) {
    if (v === true) return 'oui'
    if (v === false) return 'non'
    if (v === '' || v === null || v === undefined) return '(vide)'
    if (Array.isArray(v)) return v.length ? v.join(', ') : '(vide)'
    if (typeof v === 'object') return v.regle ? 'réglé' : '(vide)'
    const t = String(v)
    return t.length > 80 ? t.slice(0, 80) + '…' : t
  }

  // ------------------------------------------------------------ lignes d'état (GET /api/etat)
  let etat = $state(null)
  let erreurEtat = $state(false)
  async function lireEtat() {
    try { etat = await api.get('/api/etat') } catch { erreurEtat = true }
  }
  const lectureSeule = $derived(etat ? etat.lecture_seule : session.lecture_seule)

  async function lire() {
    lireEtat()
    if (!maitre) return
    lireReprise()
    try {
      chambres = await api.get('/api/chambres')
      const rep = await api.get('/api/reglages')
      prendre(rep.reglages, rep.noms)
    } catch (err) {
      message = err.message
    }
  }

  onMount(lire)
</script>

<header class="mb-5">
  <h1 class="titre">Réglages</h1>
</header>
{#if message}<p class="mb-4 text-secondaire" role="status">{message}</p>{/if}

<div class="grid gap-3 md:grid-cols-2 md:gap-4">
  {#if maitre}
    <section class="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5" aria-label="Chambres">
      <div>
        <h2 class="text-intertitre font-semibold">Chambres</h2>
        <p class="mt-1 text-secondaire text-muted-foreground">Lues dans le fichier des chambres, posé dans le dossier de données.</p>
      </div>
      {#if chambres === null}
        <Attente forme="liste" nombre={2} libelle="Lecture des chambres…" />
      {:else}
        {#if chambres.erreur}<p class="text-secondaire text-destructive" role="alert">{chambres.erreur}</p>{/if}
        <ul class="flex flex-col gap-1 text-secondaire">
          {#each chambres.chambres ?? [] as c}
            <li>{c.nom} <span class="text-muted-foreground">({c.lits} lit{c.lits > 1 ? 's' : ''})</span></li>
          {/each}
        </ul>
      {/if}
      <div><Button variant="outline" onclick={recharger}>Relire le fichier</Button></div>
    </section>

    <section class="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5" aria-label="Fin des séjours">
      <div>
        <h2 class="text-intertitre font-semibold">Fin des séjours</h2>
        <p class="mt-1 text-secondaire text-muted-foreground">Tous les invités sont partis : passer d'un coup tous les séjours en cours à « Terminé ». Les chambres se remettent à zéro dans Home Assistant.</p>
      </div>
      <div><BoutonMaintenu forme="bouton" nom="Terminer tous les séjours en cours" onconfirme={terminerTous} /></div>
    </section>

    {#if regl}
      <section class="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5 md:col-span-2" aria-label="Invitation et porte-carte">
        <div>
          <h2 class="text-intertitre font-semibold">Invitation et porte-carte</h2>
          <p class="mt-1 text-secondaire text-muted-foreground">Le message envoyé aux invités et la phrase au dos du porte-carte de chaque chambre.</p>
        </div>
        <form class="flex flex-col gap-4" onsubmit={enregistrerInvitation}>
          <Champ label={nom('maison')}>
            <input bind:value={brouillon.maison} maxlength="60" class="h-11 min-w-0 rounded-lg border border-input bg-transparent px-3 text-courant outline-none focus:border-ring md:h-10" />
          </Champ>
          <Champ label={nom('invitation')} aide={`Remplies pour chaque séjour : ${BALISES.join(' ')}. Le wifi et le lien d'accès viennent de la stack et du jeton du séjour.`}>
            <textarea bind:value={brouillon.invitation} rows="9" maxlength="1500"
              class="min-w-0 rounded-lg border border-input bg-transparent p-3 text-courant outline-none focus:border-ring"></textarea>
          </Champ>
          <fieldset class="flex flex-col gap-3">
            <legend class="mb-1 text-secondaire">{nom('phrases')} (au dos du porte-carte)</legend>
            {#each chambres?.chambres ?? [] as c (c.cle)}
              <Champ label={c.nom}>
                <input bind:value={brouillon.phrases[c.cle]} maxlength="140" placeholder="Une phrase pour cette chambre"
                  class="h-11 min-w-0 rounded-lg border border-input bg-transparent px-3 text-courant outline-none focus:border-ring md:h-10" />
              </Champ>
            {/each}
          </fieldset>
          <div class="flex flex-wrap items-center gap-3">
            <Button type="submit" attente={!modifie} disabled={enregistrement}>{enregistrement ? 'Enregistrement…' : 'Enregistrer'}</Button>
            {#if messageInvitation}<p class="text-secondaire" role="status">{messageInvitation}</p>{/if}
          </div>
        </form>
      </section>
    {/if}

    {#if reprise}
      <section class="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5 md:col-span-2" aria-label="Reprise depuis Home Assistant" data-reprise>
        <div>
          <h2 class="text-intertitre font-semibold">Reprise depuis Home Assistant</h2>
          <p class="mt-1 max-w-prose text-secondaire text-muted-foreground">Lit tous les séjours des calendriers des chambres (passés, en cours et à venir)
            et les note dans Registre. Les évènements douteux (à heure donnée, répétés, titre vide, plus de quatre noms,
            chevauchements) ne deviennent jamais des séjours : ils vont dans « À traiter ».
            Les séjours déjà finis sont « repris » ; ceux en cours ou à venir deviennent des séjours normaux, avec l'évènement de Home Assistant rattaché.
            Registre copie lui-même sa base juste avant (copie ratée : pas de reprise) ; pense aussi à la copie du fichier de calendrier de Home Assistant. Relancer ne crée jamais de doublon.</p>
        </div>
        {#if reprise.lecture_seule}
          <p class="text-secondaire text-muted-foreground" role="status">Mode lecture seule : la reprise n'écrit rien et ne se lance pas.</p>
        {:else if !reprise.ha_relie}
          <p class="text-secondaire text-muted-foreground" role="status">Home Assistant n'est pas relié : rien à reprendre.</p>
        {:else if reprise.reprise.etat === 'en_cours'}
          <p class="text-secondaire" role="status">Reprise en cours : chambre {reprise.reprise.chambre || '…'} ({reprise.reprise.chambres_faites} sur {reprise.reprise.chambres_total}).</p>
        {:else}
          <Champ label="Lire à partir du" class="max-w-xs" aide={depuis ? dateCourte(depuis) : ''}>
            <input type="date" bind:value={depuis} class="h-11 min-w-0 rounded-lg border border-input bg-transparent px-3 text-courant outline-none focus:border-ring md:h-10" />
          </Champ>
          {#if confirmerReprise}
            <div class="flex flex-wrap gap-2">
              <Button onclick={lancerReprise}>Oui, copies faites : lancer la reprise</Button>
              <Button variant="ghost" onclick={() => (confirmerReprise = false)}>Laisser</Button>
            </div>
          {:else}
            <div><Button variant="outline" onclick={() => (confirmerReprise = true)}>Lancer la reprise des séjours</Button></div>
          {/if}
        {/if}
        {#if reprise.reprise.etat === 'erreur'}
          <p class="text-secondaire text-destructive" role="alert">La reprise s'est arrêtée : {reprise.reprise.message}. Relance-la : elle reprend où elle s'est arrêtée.</p>
        {/if}
        {#if reprise.reprise.rapport}
          {@const r = reprise.reprise.rapport}
          <ul class="flex flex-col gap-1 text-secondaire" data-rapport>
            <li>{r.crees} séjour{r.crees > 1 ? 's' : ''} repris, {r.deja} déjà connu{r.deja > 1 ? 's' : ''}.</li>
            <li>{r.a_verifier} évènement{r.a_verifier > 1 ? 's' : ''} à vérifier dont {r.chevauchements} chevauchement{r.chevauchements > 1 ? 's' : ''} et {r.doublons} doublon{r.doublons > 1 ? 's' : ''} probable{r.doublons > 1 ? 's' : ''}.</li>
            <li>{r.invites_a_rattacher} invité{r.invites_a_rattacher > 1 ? 's' : ''} à rattacher à carnet.</li>
            <li>Copie de sécurité faite avant la reprise, dans le dossier de données.</li>
            <li>Marqueur posé sur {r.marqueurs_poses} évènement{r.marqueurs_poses > 1 ? 's' : ''}, {r.marqueurs_non_poses} non posé{r.marqueurs_non_poses > 1 ? 's' : ''}.</li>
            {#each r.erreurs as e}<li class="text-destructive">{e.chambre ? e.chambre + ' : ' : ''}{e.message}</li>{/each}
          </ul>
        {/if}
      </section>
    {/if}

    <section class="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5 md:col-span-2" aria-label="Restaurer les réglages">
      <div>
        <h2 class="text-intertitre font-semibold">Restaurer les réglages</h2>
        <p class="mt-1 text-secondaire text-muted-foreground">Reprendre les réglages d'un jour gardé par l'Anneau. Seuls les réglages de l'appli changent, jamais les séjours.</p>
      </div>
      {#if dates === null}
        <div><Button variant="outline" onclick={lireDates} disabled={lectureDates}>{lectureDates ? 'Lecture…' : 'Voir les sauvegardes'}</Button></div>
      {:else if dates.length === 0}
        <p class="text-secondaire text-muted-foreground" role="status">{messageRestaurer || "L'Anneau n'a encore aucune sauvegarde de cette appli."}</p>
        <div><Button variant="outline" onclick={lireDates} disabled={lectureDates}>Vérifier</Button></div>
      {:else}
        <Champ label="Sauvegarde du">
          <select
            id="date-sauvegarde"
            value={choisie}
            onchange={(e) => choisir(e.currentTarget.value)}
            class="h-11 min-w-0 rounded-lg border border-input bg-card px-3 text-courant outline-none focus:border-ring md:h-10"
          >
            {#each dates as d}<option value={d}>{dateCourte(d)}</option>{/each}
          </select>
        </Champ>
        {#if apercu}
          {#if apercu.differences.length === 0}
            <p class="text-secondaire text-muted-foreground">Rien ne diffère des réglages actuels.</p>
          {:else}
            <ul class="flex flex-col divide-y rounded-xl border" aria-label="Différences">
              {#each apercu.differences as d}
                <li class="flex min-w-0 flex-col gap-0.5 px-3 py-2 text-secondaire">
                  <span class="font-medium">{nom(d.cle)}</span>
                  <span class="min-w-0 break-words text-muted-foreground">
                    {valeur(d.actuel)} <span aria-hidden="true">→</span><span class="sr-only">devient</span> <span class="text-foreground">{valeur(d.sauve)}</span>
                  </span>
                </li>
              {/each}
            </ul>
            {#if confirmer}
              <div class="flex flex-wrap items-center gap-2" role="group" aria-label="Confirmer la restauration">
                <span class="text-secondaire">Remplacer {apercu.differences.length} réglage{apercu.differences.length > 1 ? 's' : ''} ?</span>
                <Button variant="valider" onclick={restaurer} disabled={attenteRestaurer}>Confirmer</Button>
                <Button variant="outline" onclick={() => (confirmer = false)}>Annuler</Button>
              </div>
            {:else}
              <div><Button onclick={() => (confirmer = true)}>Restaurer</Button></div>
            {/if}
          {/if}
        {/if}
        {#if messageRestaurer}<p class="text-secondaire" role="status">{messageRestaurer}</p>{/if}
      {/if}
    </section>

    <div class="min-w-0 md:col-span-2"><Journal bind:this={journal} /></div>
  {/if}

  <section class="rounded-2xl border bg-card p-5 md:col-span-2" aria-label="État">
    <h2 class="text-intertitre font-semibold">État</h2>
    <dl class="mt-3 grid gap-x-6 gap-y-2 text-secondaire sm:grid-cols-[auto_1fr]">
      <dt class="text-muted-foreground">Données</dt>
      <dd>{#if etat}{etat.donnees_ecriture ? 'écriture possible' : 'écriture refusée'}{:else if erreurEtat}état indisponible{:else}lecture…{/if}</dd>
      <dt class="text-muted-foreground">Écriture</dt>
      <dd>{lectureSeule ? 'lecture seule' : 'permise'}</dd>
      <dt class="text-muted-foreground">Annonces en attente de version</dt>
      <dd>
        {#if !etat}lecture…{:else if !etat.en_attente_de_version?.nombre}aucune
        {:else}{etat.en_attente_de_version.nombre} ({etat.en_attente_de_version.abonnes.map((a) => `${a.libelle} : ${a.nombre}`).join(', ')}){/if}
      </dd>
    </dl>
    {#if etat?.en_attente_de_version?.nombre}
      <p class="mt-2 text-secondaire text-muted-foreground">Ces séjours (repris ou marqués « test ») attendent que Gazette, Sillage ou carnet soient à jour. Rien à faire ici, sauf mettre ces applis à jour.</p>
    {/if}
    {#if lectureSeule}
      <p class="mt-2 text-secondaire text-muted-foreground">Registre lit tout mais n'écrit rien chez les autres services. Les séjours et les réglages restent modifiables : ils sont à l'appli.</p>
    {/if}
  </section>
</div>

<p class="mt-6 flex items-center justify-between gap-3 text-secondaire text-muted-foreground">
  <Button variant="ghost" onclick={onversion} aria-haspopup="dialog" aria-label={`Nouveautés de la version ${session.version}`}>{NOM_APPLI} {session.version}</Button>
  <Button variant="outline" onclick={deconnecter}>Se déconnecter</Button>
</p>
