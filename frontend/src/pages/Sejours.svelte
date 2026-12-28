<script>
  // Séjours : la page du registre. Deux onglets : « En cours et à venir » (frise + liste) et « Passés » (du plus
  // récent au plus ancien, filtrés par chambre et par année). Une recherche par invité retrouve tous ses séjours.
  // Frise : une ligne par lit, deux semaines en colonnes (du lundi au dimanche, colonnes élargies pour remplir la
  // largeur) ; les flèches avancent ou reculent d'une semaine (0.10.0) ; les séjours terminés sont grisés, les
  // séjours « test » barrés. Toucher une bande ouvre la fiche.
  // 0.15.0 : les soirées de Douze points, pour information : une ligne « Soirée » en tête de la frise (seulement s'il y en
  // a une dans les deux semaines) et une ligne à leur date dans les deux listes. Lues à part : elles n'attendent personne.
  import { onMount } from 'svelte'
  import Plus from '@lucide/svelte/icons/plus'
  import ChevronLeft from '@lucide/svelte/icons/chevron-left'
  import ChevronRight from '@lucide/svelte/icons/chevron-right'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import Repliable from '$lib/components/Repliable.svelte'
  import Vide from '$lib/components/Vide.svelte'
  import Attente from '$lib/components/Attente.svelte'
  import MicVocal from '@lucide/svelte/icons/mic-vocal'
  import LigneSoiree from '$lib/components/LigneSoiree.svelte'
  import { lireSoirees, quandSoiree, rangeesDeSoirees, soireesPendant } from '$lib/soirees.js'
  import { ajouter, ecart, lundi, nomJour, numero, mois, periode, ETATS, noms } from '$lib/format.js'

  const JOURS = 14     // deux semaines affichées
  const SEMAINE = 7    // pas des flèches

  let onglet = $state('venir')           // 'venir' | 'passes'
  let donnees = $state(null)             // /api/sejours : en cours et à venir
  let frise = $state(null)               // /api/frise : séjours de la fenêtre affichée
  let debut = $state('')
  let passes = $state(null)
  let chambre = $state('')
  let annee = $state('')
  let q = $state('')
  let trouves = $state(null)
  let erreur = $state('')

  const fin = $derived(debut ? ajouter(debut, JOURS - 1) : '')
  const jours = $derived(debut ? Array.from({ length: JOURS }, (_, i) => ajouter(debut, i)) : [])
  const auj = $derived(donnees?.aujourdhui ?? '')

  let soirees = $state(null)             // /api/soirees : {soirees, relie, erreur}
  const toutes = $derived(soirees?.soirees ?? [])
  const rangees = $derived(debut ? rangeesDeSoirees(soireesPendant(toutes, debut, fin)) : [])
  const aVenir = $derived(auj ? toutes.filter((x) => x.date >= auj) : [])
  // Passées : une soirée n'a pas de chambre (rien si une chambre est choisie) ; liste coupée : pas plus loin que son dernier séjour
  const passees = $derived.by(() => {
    if (!passes || chambre) return []
    const coupe = passes.total > passes.sejours.length ? passes.sejours.at(-1)?.arrivee ?? '' : ''
    return toutes.filter((x) => x.date < auj && x.date >= coupe && (!annee || x.date.startsWith(annee)))
  })
  const annees = $derived([...new Set([...(passes?.annees ?? []), ...toutes.filter((x) => x.date < auj).map((x) => Number(x.date.slice(0, 4)))])].sort((a, b) => b - a))

  /** Séjours et soirées dans une seule liste, par date (sens 1 : du plus proche au plus lointain ; -1 : l'inverse). */
  function melanger(sejours, liste, sens) {
    const tout = [...sejours.map((s) => ({ jour: s.arrivee, s })), ...liste.map((x) => ({ jour: x.date, x }))]
    return tout.sort((a, b) => (a.jour < b.jour ? -sens : a.jour > b.jour ? sens : 0))
  }

  function lignes(ch) {
    return Array.from({ length: ch.lits }, (_, i) => ({
      lit: i + 1,
      sejours: frise.sejours.filter((s) => s.chambre === ch.cle && s.lit === i + 1 && s.depart >= debut && s.arrivee <= fin),
    }))
  }

  async function lire() {
    try {
      donnees = await api.get('/api/sejours')
      debut = lundi(donnees.aujourdhui)
      await lireFrise()
    } catch (err) {
      erreur = err.message
    }
  }

  async function lireFrise() {
    try {
      frise = await api.get(`/api/frise?debut=${debut}&jours=${JOURS}`)
    } catch (err) {
      erreur = err.message
    }
  }

  async function aller(nouveau) {
    debut = nouveau
    await lireFrise()
  }

  async function lirePasses() {
    try {
      const p = new URLSearchParams({ portee: 'passes' })
      if (chambre) p.set('chambre', chambre)
      if (annee) p.set('annee', annee)
      passes = await api.get('/api/sejours/recherche?' + p)
    } catch (err) {
      erreur = err.message
    }
  }

  let minuteur
  function chercher() {
    clearTimeout(minuteur)
    if (!q.trim()) {
      trouves = null
      return
    }
    minuteur = setTimeout(async () => {
      try {
        trouves = await api.get('/api/sejours/recherche?q=' + encodeURIComponent(q.trim()))
      } catch (err) {
        erreur = err.message
      }
    }, 250)
  }

  function choisir(o) {
    onglet = o
    if (o === 'passes' && !passes) lirePasses()
  }

  onMount(() => {
    lire()
    lireSoirees().then((r) => (soirees = r))
  })
</script>

<header class="mb-6 flex flex-wrap items-end justify-between gap-3">
  <h1 class="titre">Séjours</h1>
  <Button href="#/nouveau" size="lg"><Plus class="size-4" aria-hidden="true" /> Nouveau séjour</Button>
</header>

{#if erreur}
  <p class="text-secondaire text-destructive" role="alert">{erreur}</p>
{:else if !donnees}
  <Attente forme="liste" nombre={4} libelle="Lecture du registre…" />
{:else if !donnees.chambres.length}
  <p class="max-w-prose text-secondaire text-muted-foreground">
    Aucune chambre n'est déclarée. {donnees.erreur} Pose le fichier <code>chambres.json</code> dans le dossier de données,
    puis relis-le depuis Réglages.
  </p>
{:else}
  <input type="search" bind:value={q} oninput={chercher} aria-label="Chercher un invité" placeholder="Chercher un invité…"
    class="mb-5 h-10 w-full max-w-md rounded-lg border border-input bg-transparent px-3 text-courant" />

  {#if trouves}
    <section aria-label="Séjours de l'invité" class="max-w-2xl" data-recherche>
      <p class="mb-3 text-secondaire text-muted-foreground">{trouves.total} séjour{trouves.total > 1 ? 's' : ''} pour « {q.trim()} »</p>
      {#if !trouves.sejours.length}
        <Vide titre="Aucun invité de ce nom." ton="calme" />
      {:else}
        <ul class="divide-y rounded-2xl border bg-card">
          {#each trouves.sejours as s}
            {@render ligneSejour(s)}
          {/each}
        </ul>
      {/if}
    </section>
  {:else}
    <div role="tablist" aria-label="Période" class="mb-5 flex gap-2">
      {#each [['venir', 'En cours et à venir'], ['passes', 'Passés']] as [cle, nom]}
        <Button role="tab" aria-selected={onglet === cle} variant={onglet === cle ? 'default' : 'outline'} onclick={() => choisir(cle)}>{nom}</Button>
      {/each}
    </div>

    {#if onglet === 'venir'}
      <div class="mb-2 flex flex-wrap items-center gap-2" aria-label="Déplacer la frise">
        <Button variant="outline" size="sm" onclick={() => aller(ajouter(debut, -SEMAINE))} aria-label="Reculer d'une semaine">
          <ChevronLeft class="size-4" aria-hidden="true" /> Semaine</Button>
        <Button variant="ghost" size="sm" onclick={() => aller(lundi(auj))}>Aujourd'hui</Button>
        <Button variant="outline" size="sm" onclick={() => aller(ajouter(debut, SEMAINE))} aria-label="Avancer d'une semaine">
          Semaine <ChevronRight class="size-4" aria-hidden="true" /></Button>
      </div>
      {#if frise}
        <section aria-label="Frise des séjours" class="-mx-4 overflow-x-auto px-4 pb-2 md:mx-0 md:px-0" data-frise>
          <div class="frise w-full text-secondaire" style={`--n:${JOURS}`}>
            <div></div>
            {#each jours as j, i}
              <div class={['flex flex-col items-center pb-2 text-petit tabular-nums text-muted-foreground', j === auj && 'aujourdhui rounded-t-lg text-foreground']}>
                <span class="h-4 leading-4">{numero(j) === 1 || i === 0 ? mois(j) : ''}</span>
                <span>{nomJour(j)}</span>
                <span class={['text-secondaire', j === auj ? 'font-semibold text-app-texte' : 'text-foreground/80']}>{numero(j)}</span>
              </div>
            {/each}

            {#each rangees as r, n}
              <div class="sticky left-0 z-10 mt-1 flex h-11 items-center bg-background pr-2 text-petit text-muted-foreground">{n === 0 ? 'Soirée' : ''}</div>
              <div class="relative mt-1 grid h-11" data-ligne-soirees style={`grid-column: 2 / -1; grid-template-columns: repeat(${JOURS}, minmax(0, 1fr))`}>
                {#each jours as j}
                  <span class={['border-l border-border/40', j === auj && 'aujourdhui']} aria-hidden="true"></span>
                {/each}
                {#each r as x (x.id)}
                  <a href={`/api/soirees/${x.id}/ouvrir`} target="_blank" rel="noopener noreferrer"
                    class="absolute inset-y-1.5 flex items-center justify-center rounded-md border border-app-texte text-app-texte hover:brightness-125"
                    style={`left: calc(${ecart(debut, x.date)} * 100% / ${JOURS} + 2px); width: calc(100% / ${JOURS} - 4px)`}
                    title={`${x.nom} : ${quandSoiree(x)}`} aria-label={`Soirée ${x.nom}, ${quandSoiree(x)}, ouvrir dans Douze points`}>
                    <MicVocal class="size-4 shrink-0" aria-hidden="true" /></a>
                {/each}
              </div>
            {/each}

            {#each frise.chambres as ch}
              <div class="sticky left-0 mt-3 w-max pb-1 text-petit font-medium" style="grid-column: 1 / -1">
                {ch.nom}
              </div>
              {#each lignes(ch) as l}
                <div class="sticky left-0 z-10 flex h-11 items-center bg-background pr-2 text-petit text-muted-foreground">
                  Lit {l.lit}
                </div>
                <div class="relative grid h-11" style={`grid-column: 2 / -1; grid-template-columns: repeat(${JOURS}, minmax(0, 1fr))`}>
                  {#each jours as j}
                    <span class={['border-l border-border/40', j === auj && 'aujourdhui']} aria-hidden="true"></span>
                  {/each}
                  {#each l.sejours as s}
                    <a
                      href={'#/sejour/' + s.id}
                      data-etat={s.etat}
                      data-test={s.test ? 'oui' : undefined}
                      class="bande absolute inset-y-1.5 flex items-center overflow-hidden rounded-md px-2 text-petit font-medium text-ellipsis whitespace-nowrap text-foreground hover:brightness-125"
                      style={`left: calc(${ecart(debut, s.arrivee < debut ? debut : s.arrivee)} * 100% / ${JOURS} + 2px); width: calc(${ecart(s.arrivee < debut ? debut : s.arrivee, s.depart > fin ? fin : s.depart) + 1} * 100% / ${JOURS} - 4px)`}
                      title={`${noms(s)} : ${periode(s.arrivee, s.depart)}${s.test ? ' (test)' : ''}`}
                    ><span class={['truncate', s.test && 'barre']}>{noms(s)}</span></a>
                  {/each}
                </div>
              {/each}
            {/each}
          </div>
        </section>
      {/if}

      <section aria-label="Séjours à venir" class="mt-10 max-w-2xl">

        {#if !donnees.sejours.length}
          <!-- 0.6.2 (audit du 12/12/2026) : l'action sur place, plutôt que « va chercher le bouton plus haut » -->
          <Vide titre="Personne n'est attendu pour l'instant." action={{ libelle: 'Noter un séjour', href: '#/nouveau' }} />
        {/if}
        {#if donnees.sejours.length || aVenir.length}
          <!-- Le titre du bloc est celui de la liste (aucun titre répété) ; la flèche n'apparaît qu'au-delà de 5 lignes ;
               les soirées ne replient jamais au départ une liste de 5 séjours ou moins -->
          <Repliable titre="En cours et à venir" nombre={donnees.sejours.length + aVenir.length} pret={soirees !== null}
            ouvert={donnees.sejours.length <= 5 ? true : undefined} class={donnees.sejours.length ? '' : 'mt-4'}>
            <ul class="divide-y">
              {#each melanger(donnees.sejours, aVenir, 1) as l}
                {@render ligne(l)}
              {/each}
            </ul>
          </Repliable>
        {/if}
        {@render motSoirees()}
      </section>
    {:else}
      <section aria-label="Séjours passés" class="max-w-2xl" data-passes>
        <div class="mb-4 flex flex-wrap gap-3">
          <label class="flex flex-col gap-1 text-petit text-muted-foreground">Chambre
            <select bind:value={chambre} onchange={lirePasses} class="h-10 rounded-lg border border-input bg-transparent px-3 text-secondaire text-foreground">
              <option value="">Toutes</option>
              {#each donnees.chambres as c}<option value={c.cle}>{c.nom}</option>{/each}
            </select>
          </label>
          <label class="flex flex-col gap-1 text-petit text-muted-foreground">Année
            <select bind:value={annee} onchange={lirePasses} class="h-10 rounded-lg border border-input bg-transparent px-3 text-secondaire text-foreground">
              <option value="">Toutes</option>
              {#each annees as a}<option value={String(a)}>{a}</option>{/each}
            </select>
          </label>
        </div>
        {#if !passes}
          <Attente forme="liste" nombre={3} libelle="Lecture des séjours passés…" />
        {:else if !passes.sejours.length && !passees.length}
          <Vide titre="Aucun séjour passé ici." ton="calme" />
        {:else}
          <p class="mb-2 text-petit text-muted-foreground">{passes.total} séjour{passes.total > 1 ? 's' : ''}{passes.total > passes.sejours.length ? `, les ${passes.sejours.length} plus récents affichés` : ''}{passees.length ? `, ${passees.length} soirée${passees.length > 1 ? 's' : ''}` : ''}</p>
          <ul class="divide-y rounded-2xl border bg-card">
            {#each melanger(passes.sejours, passees, -1) as l}
              {@render ligne(l)}
            {/each}
          </ul>
        {/if}
        {@render motSoirees()}
      </section>
    {/if}
  {/if}
{/if}

{#snippet ligne(l)}
  {#if l.x}<li><LigneSoiree soiree={l.x} /></li>{:else}{@render ligneSejour(l.s)}{/if}
{/snippet}

{#snippet motSoirees()}
  {#if soirees?.erreur}
    <p class="mt-2 text-petit text-muted-foreground" data-mot-soirees>
      {toutes.length ? 'Soirées pas à jour' : 'Soirées non affichées'} : {soirees.erreur}</p>
  {/if}
{/snippet}

{#snippet ligneSejour(s)}
  <li>
    <a href={'#/sejour/' + s.id} class="flex items-baseline justify-between gap-3 px-4 py-3 hover:bg-secondary/60">
      <span class="min-w-0">
        <span class={['block truncate font-medium', s.test && 'barre']}>{noms(s)}</span>
        <span class="block text-petit text-muted-foreground">{s.chambre_nom}, lit {s.lit}, {periode(s.arrivee, s.depart)}</span>
      </span>
      <span class={['shrink-0 text-right text-petit', s.etat === 'en_cours' ? 'text-app-texte' : 'text-muted-foreground']}>
        {ETATS[s.etat]}{s.test ? ' · test' : ''}
      </span>
    </a>
  </li>
{/snippet}
