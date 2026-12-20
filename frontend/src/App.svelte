<script>
  // Navigation commune aux applis (0.2.0, revue en 0.17.0) : rail à gauche sur PC, barre d'icônes collée en bas sur iPhone
  // (lib/components/Rail.svelte). Entrées, dans cet ordre (format.md § 1) : « À traiter » en premier, les écrans de travail
  // (Séjours, Chambres, Personnes), puis « Connexion » et « Réglages » en dernier. Registre s'ouvre sur Séjours
  // (ECRAN_PRINCIPAL, lib/config.js) quand l'adresse est vide ; une adresse précise ouvre toujours l'écran demandé.
  // Écrans sans onglet : #/sejour/<id> (fiche), #/nouveau (assistant), #/personne/<clé> (fiche d'une personne).
  import { onMount } from 'svelte'
  import { fly } from 'svelte/transition'
  import ListTodo from '@lucide/svelte/icons/list-todo'
  import CalendarRange from '@lucide/svelte/icons/calendar-range'
  import BedDouble from '@lucide/svelte/icons/bed-double'
  import Users from '@lucide/svelte/icons/users'
  import Network from '@lucide/svelte/icons/network'
  import SlidersHorizontal from '@lucide/svelte/icons/sliders-horizontal'
  import { api } from '$lib/api.js'
  import { NOM_APPLI, ICONE_APPLI, ECRAN_PRINCIPAL } from '$lib/config.js'
  import Rail from '$lib/components/Rail.svelte'
  import Changelog from '$lib/components/Changelog.svelte'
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

  // Menu : À traiter, puis le travail de l'appli, puis Connexion et Réglages
  const onglets = [
    { page: 'a-traiter', nom: 'À traiter', icone: ListTodo },
    { page: 'sejours', nom: 'Séjours', icone: CalendarRange },
    { page: 'chambres', nom: 'Chambres', icone: BedDouble },
    { page: 'personnes', nom: 'Personnes', icone: Users },
    { page: 'connexion', nom: 'Connexion', icone: Network },
    { page: 'reglages', nom: 'Réglages', icone: SlidersHorizontal },
  ]

  let connecte = $state(null)
  let session = $state({ version: '', role: null, nom: '', lecture_seule: false, origine_lecture_seule: '' })
  let route = $state(lireRoute())
  let aTraiter = $state(0)
  let changelog = $state(false)
  let retourFocus = $state(null)
  function ouvrirChangelog() { retourFocus = document.activeElement; changelog = true }

  function lireRoute() {
    const [page, id] = location.hash.replace(/^#\/?/, '').split('?')[0].split('/')
    if (!page) return { page: ECRAN_PRINCIPAL }
    if (page === 'sejour' && id) return { page: 'sejour', id }
    if (page === 'nouveau') return { page: 'nouveau' }
    if (page === 'personne' && id) return { page: 'personne', id: decodeURIComponent(id) }
    if (onglets.some((o) => o.page === page)) return { page }
    // Adresse inconnue : on la réécrit vers l'écran principal, pour que l'adresse affichée dise vrai
    history.replaceState(null, '', '#/' + ECRAN_PRINCIPAL)
    return { page: ECRAN_PRINCIPAL }
  }
  const actif = $derived(route.page === 'sejour' || route.page === 'nouveau' ? 'sejours' : route.page === 'personne' ? 'personnes' : route.page)
  const entrees = $derived(onglets.map((o) => (o.page === 'a-traiter' && aTraiter > 0 ? { ...o, compteur: aTraiter } : o)))

  async function verifier() {
    try {
      session = await api.get('/api/session')
      connecte = session.connecte
      if (connecte) lireATraiter()
    } catch {
      connecte = false
    }
  }

  // Le compteur du rail est celui de l'Anneau (le même calcul : ce qui attend une décision)
  async function lireATraiter() {
    try { aTraiter = (await api.get('/api/maison/a-traiter')).total ?? 0 } catch { /* le compteur se tait */ }
  }

  async function deconnecter() {
    try { await api.post('/api/deconnexion') } catch { /* déjà déconnecté */ }
    connecte = false
  }

  onMount(() => {
    verifier()
    const id = setInterval(() => { if (connecte) lireATraiter() }, 60000)
    return () => clearInterval(id)
  })
</script>

<svelte:window onhashchange={() => { route = lireRoute(); if (connecte) lireATraiter() }} />

{#if connecte === false}
  <Connexion onconnecte={verifier} />
{:else if connecte}
  <!-- Modale ouverte : tout le reste est inerte (ni focus, ni lecteur d'écran, ni clic derrière le panneau) -->
  <div class="md:pl-52" inert={changelog}>
    <Rail nom={NOM_APPLI} icone={ICONE_APPLI} {entrees} page={actif} version={session.version} onversion={ouvrirChangelog} />

    <main
      class="mx-auto max-w-6xl px-[max(1rem,env(safe-area-inset-left))] pt-[calc(1.25rem+env(safe-area-inset-top))] pb-[calc(6rem+env(safe-area-inset-bottom))] md:px-8 md:pt-8 md:pb-10"
    >
      {#if session.lecture_seule}
        <p class="mb-4 rounded-xl border border-app px-4 py-2 text-secondaire" role="status">
          Mode lecture seule : les séjours se gèrent ici, mais rien ne part vers Home Assistant, Gazette, Sillage ni carnet.
        </p>
      {/if}
      {#key route.page + (route.id || '')}
        <div in:fly={{ y: 6, duration: 160 }}>
          {#if route.page === 'sejour'}
            <Fiche id={route.id} {session} onchange={lireATraiter} />
          {:else if route.page === 'nouveau'}
            <Nouveau />
          {:else if route.page === 'chambres'}
            <Chambres />
          {:else if route.page === 'personnes'}
            <Personnes />
          {:else if route.page === 'personne'}
            <Personne cle={route.id} {session} />
          {:else if route.page === 'a-traiter'}
            <ATraiter {session} onmaj={(n) => (aTraiter = n)} ondeconnecte={() => (connecte = false)} />
          {:else if route.page === 'connexion'}
            <Services lectureSeule={session.lecture_seule} ondeconnecte={() => (connecte = false)} />
          {:else if route.page === 'reglages'}
            <Reglages {session} {deconnecter} onversion={ouvrirChangelog} />
          {:else}
            <Sejours />
          {/if}
        </div>
      {/key}
    </main>
  </div>
  <Changelog ouvert={changelog} retour={retourFocus} onferme={() => (changelog = false)} />
{/if}
