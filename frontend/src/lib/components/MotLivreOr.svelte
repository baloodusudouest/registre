<script>
  // Un mot du livre d'or (un GROUPE : plusieurs signataires = un seul mot) et son menu « Ranger » (0.8.0).
  // Le livre d'or reste chez carnet : chaque geste est envoyé à carnet par Registre, qui ne garde rien. Une erreur de
  // carnet (409, 422, panne…) s'affiche ici telle quelle. Dans « Mots sans séjour » (`sejourId` vide) : Rattacher,
  // Changer le signataire, Laisser hors séjour, Supprimer. Dans les Souvenirs d'un séjour : Déplacer, Détacher,
  // Changer le signataire, Supprimer (et « Rendre à l'automatique » pour un mot placé à la main).
  // Supprimer : maître seulement (le bouton n'existe pas pour l'hôte).
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import ChoixPersonne from '$lib/components/ChoixPersonne.svelte'
  import { periodeCourte } from '$lib/format.js'

  let { mot, rangement = { possible: false, message: '' }, maitre = false, sejourId = '', ontermine = () => {} } = $props()

  let menu = $state(false)
  let action = $state('')                 // '' | 'sejour' | 'signataire' | 'supprimer'
  let erreur = $state('')
  let attente = $state(false)

  // rattacher / déplacer
  let recherche = $state('')
  let propositions = $state(null)         // null : lecture en cours
  let choix = $state(null)
  let minuterie
  // changer le signataire
  let personnes = $state([])
  let ancien = $state('')
  let nouvelle = $state({ nom: '', personne_id: '' })

  const cle = $derived(encodeURIComponent(mot.cle))
  const noms = $derived(mot.signataires.map((x) => x.nom || 'Signature inconnue').join(' & ') || 'Signature inconnue')

  function fermer() {
    menu = false
    action = ''
    choix = null
    erreur = ''
    recherche = ''
  }

  async function chercher() {
    const p = new URLSearchParams()
    for (const x of mot.signataires) {
      if (x.personne_id) p.append('personne', x.personne_id)
      if (x.nom) p.append('nom', x.nom)
    }
    if (mot.chambre) p.set('chambre', mot.chambre)
    if (mot.le) p.set('le', mot.le.slice(0, 10))
    if (recherche.trim()) p.set('q', recherche.trim())
    if (sejourId) p.set('sauf', sejourId)
    try {
      propositions = (await api.get('/api/livre-or/propositions?' + p)).sejours
    } catch (err) {
      propositions = []
      erreur = err.message
    }
  }

  function ouvrirSejour() {
    action = 'sejour'
    choix = null
    erreur = ''
    propositions = null
    chercher()
  }

  function taper() {
    clearTimeout(minuterie)
    minuterie = setTimeout(chercher, 250)
  }

  function ouvrirSignataire() {
    action = 'signataire'
    erreur = ''
    ancien = mot.signataires[0]?.cle ?? ''
    nouvelle = { nom: '', personne_id: '' }
    if (!personnes.length) api.get('/api/personnes').then((r) => (personnes = r.personnes)).catch(() => {})
  }

  async function faire(appel, succes) {
    attente = true
    erreur = ''
    try {
      const r = await appel()
      fermer()
      ontermine(typeof succes === 'function' ? succes(r) : succes)
    } catch (err) {
      // 409 « le mot a changé » (un signataire arrivé entre-temps par HA) : on relit, le geste est à refaire
      if (err.statut === 409 && !/LECTURE_SEULE|lecture seule/i.test(err.message)) {
        fermer()
        ontermine(`Le mot a changé chez carnet depuis son affichage : la liste est relue, recommence. (${err.message})`)
        return
      }
      erreur = err.message
    } finally {
      attente = false
    }
  }

  const corps = (sejour) => ({ sejour_id: sejour, cles: mot.cles })
  const rattacher = () => faire(() => api.put(`/api/livre-or/${cle}/sejour`, corps(choix.id)),
    sejourId ? 'Mot déplacé vers l\'autre séjour.' : 'Mot rattaché au séjour.')
  const laisserHors = () => faire(() => api.put(`/api/livre-or/${cle}/sejour`, corps(null)),
    sejourId ? 'Mot détaché : il reste chez carnet, hors séjour.' : 'Mot laissé hors séjour : il reste chez carnet.')
  const automatique = () => faire(() => api.del(`/api/livre-or/${cle}/sejour`), 'Mot rendu au rangement automatique.')
  const changerSignataire = () => faire(() => api.put(`/api/livre-or/${cle}/signataire`,
    { ancienne_cle: ancien, personne_id: nouvelle.personne_id }), 'Signataire changé.')
  const supprimer = () => faire(() => api.del(`/api/livre-or/${cle}?cles=${encodeURIComponent(mot.cles.join(','))}`),
    (r) => ('Mot supprimé du livre d\'or. ' + (r?.message || '')).trim())

  const bouton = 'justify-start'
</script>

<div class="min-w-0" data-mot={mot.cle}>
  <p class="whitespace-pre-line break-words">{mot.message}</p>
  <p class="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
    <span class="break-words" data-signataires>{noms}</span>
    {#if mot.le}<span>· {mot.le.slice(0, 10)}</span>{/if}
    {#if sejourId}
      <span class="rounded-full border px-2 py-0.5" data-place={mot.place}>{mot.place === 'main' ? 'placé à la main' : 'automatique'}</span>
    {/if}
    {#if mot.motif === 'sejour_annule'}
      <span class="rounded-full border border-destructive/50 px-2 py-0.5 text-destructive" data-motif>séjour annulé</span>
    {/if}
  </p>

  <div class="mt-2">
    <Button size="sm" variant="outline" disabled={!rangement.possible || attente} aria-expanded={menu} aria-haspopup="true"
      onclick={() => (menu ? fermer() : (menu = true))} data-menu-mot>Ranger</Button>
  </div>

  {#if menu}
    <div class="mt-2 flex flex-col items-stretch gap-1 rounded-xl border bg-background p-2 sm:max-w-xs" role="group" aria-label="Ranger ce mot">
      <Button size="sm" variant="ghost" class={bouton} onclick={ouvrirSejour}>{sejourId ? 'Déplacer vers un autre séjour' : 'Rattacher à un séjour'}</Button>
      {#if sejourId}
        <Button size="sm" variant="ghost" class={bouton} disabled={attente} onclick={laisserHors}>Détacher</Button>
        {#if mot.place === 'main'}
          <Button size="sm" variant="ghost" class={bouton} disabled={attente} onclick={automatique}>Rendre au rangement automatique</Button>
        {/if}
      {/if}
      <Button size="sm" variant="ghost" class={bouton} onclick={ouvrirSignataire}>Changer le signataire</Button>
      {#if !sejourId}
        <Button size="sm" variant="ghost" class={bouton} disabled={attente} onclick={laisserHors}>Laisser hors séjour</Button>
      {/if}
      {#if maitre}
        <Button size="sm" variant="ghost" class={bouton + ' text-destructive'} onclick={() => { action = 'supprimer'; erreur = '' }}>Supprimer</Button>
      {/if}
    </div>
  {/if}

  {#if action === 'sejour'}
    <div class="mt-2 rounded-xl border bg-background p-3" data-choix-sejour>
      <label class="flex flex-col gap-1 text-sm">Séjour (nom d'invité ou date)
        <input type="search" bind:value={recherche} oninput={taper} autocomplete="off" maxlength="60"
          placeholder="Alice, 12/08/2026, 08/2026…" class="h-10 rounded-lg border border-input bg-transparent px-3 text-base" />
      </label>
      {#if propositions === null}
        <p class="mt-2 text-sm text-muted-foreground">Lecture des séjours…</p>
      {:else if !propositions.length}
        <p class="mt-2 text-sm text-muted-foreground">{recherche.trim() ? 'Aucun séjour ne correspond.' : 'Aucun séjour proposé : tape un nom ou une date.'} Seuls les séjours que carnet a reçus sont proposés.</p>
      {:else}
        <ul class="mt-2 flex flex-col divide-y text-sm">
          {#each propositions as p (p.id)}
            <li>
              <button type="button" class={['flex w-full min-w-0 flex-col items-start gap-0.5 rounded-md px-2 py-2 text-left hover:bg-accent', choix?.id === p.id && 'bg-accent']}
                aria-pressed={choix?.id === p.id} onclick={() => (choix = p)} data-proposition>
                <span class="break-words font-medium">{p.invites.join(' & ') || 'Séjour'}</span>
                <span class="text-xs text-muted-foreground">{p.chambre_nom} · {periodeCourte(p.arrivee, p.depart)}{p.raison ? ' · ' + p.raison : ''}</span>
              </button>
            </li>
          {/each}
        </ul>
      {/if}
      {#if choix}
        <p class="mt-3 text-sm">Ranger ce mot de {noms} chez <strong>{choix.invites.join(' & ')}</strong> ({choix.chambre_nom}, {periodeCourte(choix.arrivee, choix.depart)}) ?</p>
        <div class="mt-2 flex flex-wrap gap-2">
          <Button size="sm" disabled={attente} onclick={rattacher} data-confirmer-sejour>Confirmer</Button>
          <Button size="sm" variant="ghost" onclick={fermer}>Annuler</Button>
        </div>
      {:else}
        <div class="mt-2"><Button size="sm" variant="ghost" onclick={fermer}>Annuler</Button></div>
      {/if}
    </div>
  {/if}

  {#if action === 'signataire'}
    <div class="mt-2 flex flex-col gap-3 rounded-xl border bg-background p-3" data-choix-signataire>
      {#if mot.signataires.length > 1}
        <label class="flex flex-col gap-1 text-sm">Signataire à remplacer
          <select bind:value={ancien} class="h-10 rounded-lg border border-input bg-background px-3 text-base">
            {#each mot.signataires as x (x.cle)}<option value={x.cle}>{x.nom || 'Signature inconnue'}</option>{/each}
          </select>
        </label>
      {/if}
      <ChoixPersonne bind:invite={nouvelle} {personnes} libelle="Nouveau signataire (personne de carnet)" id={'mot-' + mot.cle} />
      <div class="flex flex-wrap gap-2">
        <Button size="sm" disabled={attente || !nouvelle.personne_id || !ancien} onclick={changerSignataire}>Changer</Button>
        <Button size="sm" variant="ghost" onclick={fermer}>Annuler</Button>
      </div>
    </div>
  {/if}

  {#if action === 'supprimer'}
    <div class="mt-2 rounded-xl border border-destructive/50 bg-background p-3" role="alertdialog" aria-label="Confirmer la suppression" data-confirmer-suppression>
      <p class="text-sm font-medium">Supprimer ce mot du livre d'or ?</p>
      <p class="mt-1 text-sm text-muted-foreground">Il ne reviendra pas{mot.cles.length > 1 ? ` (les ${mot.cles.length} lignes du mot, une par signataire)` : ''}. Carnet dira ce qu'il en reste dans Home Assistant.</p>
      <div class="mt-2 flex flex-wrap gap-2">
        <Button size="sm" variant="destructive" disabled={attente} onclick={supprimer}>Supprimer</Button>
        <Button size="sm" variant="ghost" onclick={fermer}>Annuler</Button>
      </div>
    </div>
  {/if}

  {#if erreur}<p class="mt-2 text-sm text-destructive" role="alert" data-erreur-mot>{erreur}</p>{/if}
</div>
