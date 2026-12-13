<script>
  // Navigation commune (socle) : rail à gauche sur PC, barre d'icônes collée en bas sur iPhone.
  // Entrées de Registre : Séjours (écran de travail), Chambres, Personnes, À traiter, Connexion (services), Réglages.
  // Écrans sans onglet : #/sejour/<id> (fiche), #/nouveau (assistant).
  import { onMount } from 'svelte'
  import { fly } from 'svelte/transition'
  import CalendarRange from '@lucide/svelte/icons/calendar-range'
  import BedDouble from '@lucide/svelte/icons/bed-double'
  import Users from '@lucide/svelte/icons/users'
  import Inbox from '@lucide/svelte/icons/inbox'
  import Network from '@lucide/svelte/icons/network'
  import SlidersHorizontal from '@lucide/svelte/icons/sliders-horizontal'
  import { api } from '$lib/api.js'
  import Connexion from './pages/Connexion.svelte'
  import Sejours from './pages/Sejours.svelte'
  import Fiche from './pages/Fiche.svelte'
  import Nouveau from './pages/Nouveau.svelte'
  import ATraiter from './pages/ATraiter.svelte'
  import Services from '$lib/services/Services.svelte'
  import Reglages from './pages/Reglages.svelte'
  import Chambres from './pages/Chambres.svelte'
  import Personnes from './pages/Personnes.svelte'
  import Personne from './pages/Personne.svelte'

  const onglets = [
    { page: 'sejours', nom: 'Séjours', icone: CalendarRange },
    { page: 'chambres', nom: 'Chambres', icone: BedDouble },
    { page: 'personnes', nom: 'Personnes', icone: Users },
    { page: 'a-traiter', nom: 'À traiter', icone: Inbox },
    { page: 'connexion', nom: 'Connexion', icone: Network },
    { page: 'reglages', nom: 'Réglages', icone: SlidersHorizontal },
  ]

  let connecte = $state(null)
  let session = $state({ version: '', role: null, nom: '', lecture_seule: false, origine_lecture_seule: '' })
  let route = $state(lireRoute())
  let aTraiter = $state(0)

  function lireRoute() {
    const [page, id] = location.hash.replace(/^#\/?/, '').split('?')[0].split('/')
    if (page === 'sejour' && id) return { page: 'sejour', id }
    if (page === 'nouveau') return { page: 'nouveau' }
    if (page === 'personne' && id) return { page: 'personne', id: decodeURIComponent(id) }
    return { page: onglets.some((o) => o.page === page) ? page : 'sejours' }
  }
  const actif = $derived(route.page === 'sejour' || route.page === 'nouveau' ? 'sejours' : route.page === 'personne' ? 'personnes' : route.page)

  async function verifier() {
    try {
      session = await api.get('/api/session')
      connecte = session.connecte
      if (connecte) compter()
    } catch {
      connecte = false
    }
  }

  async function compter() {
    try {
      const t = (await api.get('/api/a-traiter?rapide=1')).tuiles.filter((x) => !x.hors_badge)
      aTraiter = t.reduce((n, x) => n + x.nombre, 0)
    } catch { /* l'écran le dira */ }
  }

  async function deconnecter() {
    try { await api.post('/api/deconnexion') } catch { /* déjà déconnecté */ }
    connecte = false
  }

  onMount(verifier)
</script>

<svelte:window onhashchange={() => { route = lireRoute(); if (connecte) compter() }} />

{#if connecte === false}
  <Connexion onconnecte={verifier} />
{:else if connecte}
  <div class="md:pl-52">
    <nav
      aria-label="Sections"
      class="fixed inset-x-0 bottom-0 z-20 flex items-center justify-around gap-1 border-t bg-card/95 px-2 pt-1.5 pb-[calc(0.375rem+env(safe-area-inset-bottom))] backdrop-blur-md
             md:inset-y-0 md:left-0 md:right-auto md:justify-start md:w-52 md:flex-col md:items-stretch md:gap-1 md:border-0 md:border-r md:bg-transparent md:p-4 md:backdrop-blur-none"
    >
      <span class="mb-4 hidden px-2 text-xl font-light tracking-tight md:block">Registre</span>
      {#each onglets as o}
        {@const Icone = o.icone}
        <a
          href={'#/' + o.page}
          aria-label={o.nom}
          aria-current={actif === o.page ? 'page' : undefined}
          class="relative flex h-11 items-center gap-2 rounded-full px-4 text-sm font-medium text-muted-foreground transition-colors
                 hover:text-foreground aria-[current=page]:bg-foreground aria-[current=page]:text-background
                 md:h-10 md:rounded-lg md:px-3 md:aria-[current=page]:bg-secondary md:aria-[current=page]:text-foreground"
        >
          <Icone class="size-[1.15rem]" aria-hidden="true" />
          <span class="sr-only md:not-sr-only">{o.nom}</span>
          {#if o.page === 'a-traiter' && aTraiter > 0}
            <span class="absolute top-1 right-2 grid min-w-4 place-items-center rounded-full bg-primary px-1 text-[0.65rem] font-semibold text-primary-foreground md:static md:ml-auto"
              aria-label={`${aTraiter} à traiter`}>{aTraiter}</span>
          {/if}
        </a>
      {/each}
      <span class="mt-auto hidden px-3 text-xs text-muted-foreground md:block">{session.nom}</span>
    </nav>

    <main
      class="mx-auto max-w-6xl px-[max(1rem,env(safe-area-inset-left))] pt-[calc(1.25rem+env(safe-area-inset-top))] pb-[calc(6rem+env(safe-area-inset-bottom))] md:px-8 md:pt-8 md:pb-10"
    >
      {#if session.lecture_seule}
        <p class="mb-4 rounded-xl border border-primary/50 px-4 py-2 text-sm" role="status">
          Mode lecture seule : les séjours se gèrent ici, mais rien ne part vers Home Assistant, Gazette, Sillage ni carnet
          ({session.origine_lecture_seule === 'appli' ? 'REGISTRE_LECTURE_SEULE' : 'MAISON_LECTURE_SEULE'}).
        </p>
      {/if}
      {#key route.page + (route.id || '')}
        <div in:fly={{ y: 6, duration: 160 }}>
          {#if route.page === 'sejour'}
            <Fiche id={route.id} {session} onchange={compter} />
          {:else if route.page === 'nouveau'}
            <Nouveau />
          {:else if route.page === 'chambres'}
            <Chambres />
          {:else if route.page === 'personnes'}
            <Personnes />
          {:else if route.page === 'personne'}
            <Personne cle={route.id} {session} />
          {:else if route.page === 'a-traiter'}
            <ATraiter {session} onchange={compter} />
          {:else if route.page === 'connexion'}
            <Services etiquette="Registre" lectureSeule={session.lecture_seule} ondeconnecte={() => (connecte = false)} />
          {:else if route.page === 'reglages'}
            <Reglages {session} {deconnecter} />
          {:else}
            <Sejours />
          {/if}
        </div>
      {/key}
    </main>
  </div>
{/if}
