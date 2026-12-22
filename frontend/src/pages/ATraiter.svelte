<script>
  // À traiter : tout ce qui attend une décision, en tuiles à nombre (format.md § 1). Une tuile à 0 ne s'affiche pas ; tout à
  // 0 : « Rien à traiter. ». Les nombres sont ceux de l'Anneau (le même calcul) ; une tuile ouvre sa liste, sous la grille.
  // « Annonces en attente de version » n'attend aucune décision (rien à faire ici) : elle est dans Réglages, lignes d'état.
  // L'Anneau ouvre cet écran sur une tuile par « #/a-traiter?tuile=<id> » (AllerALaTuile) : ids à tirets, comme l'Anneau.
  import { onMount } from 'svelte'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import { periode, sansRepere } from '$lib/format.js'
  import { ilYAOuDate } from '$lib/dates.ts'
  import Attente from '$lib/components/Attente.svelte'
  import Vide from '$lib/components/Vide.svelte'
  import Tuile from '$lib/components/Tuile.svelte'
  import MotLivreOr from '$lib/components/MotLivreOr.svelte'
  import AllerALaTuile from '$lib/services/AllerALaTuile.svelte'

  let { session, onmaj = () => {}, ondeconnecte = () => {} } = $props()
  let donnees = $state(null)             // GET /api/a-traiter
  let erreur = $state('')
  let message = $state('')

  // Ce que dit chaque liste : une phrase, jamais un nom de variable ni d'adresse
  const AIDE = {
    annonces: "Ces services n'ont pas accusé réception depuis plus d'une heure. Registre réessaie seul toutes les 10 minutes.",
    jetons: "À supprimer à la main dans Home Assistant (Paramètres, onglet Guest), puis à cocher ici.",
    chambres: "Le fichier des chambres est illisible : corrige-le dans le dossier de données, puis relis-le dans Réglages.",
    evenements: "Évènements de calendrier repris mais douteux : jamais transformés en séjour tout seuls. Note le séjour à la main (Nouveau séjour) si besoin, puis écarte l'évènement.",
    rattacher: "Invités de séjours repris restés en nom libre. Ouvre le séjour, « Relier à carnet » : le nom ne change pas, seule la fiche carnet est rattachée.",
    'jetons-rattacher': "Séjours repris d'un évènement de Home Assistant dont le jeton d'invité existe déjà : Registre ne peut pas le retrouver sans jeton administrateur et n'en crée pas un second. À rattacher à la main, puis à cocher.",
    'ha-a-corriger': "Séjours repris corrigés (dates, ou « n'a pas eu lieu ») dont l'évènement d'origine est une série répétée ou à heure donnée : Registre n'y touche jamais. À corriger ou supprimer à la main dans le calendrier de Home Assistant, puis à cocher.",
    mots: "Mots du livre d'or rattachés à aucun séjour. « Ranger » : rattacher à un séjour, changer le signataire, laisser hors séjour (le mot reste chez carnet) ou supprimer (maître seulement). Rien n'est gardé ici : carnet enregistre chaque geste.",
    donnees: "Le dossier de données refuse l'écriture : les séjours, les réglages et le Journal ne peuvent plus être gardés. À réparer dans la stack (droits du dossier).",
  }
  const PAGE = 30
  let afficher = $state({})              // tuile → nombre d'éléments montrés
  const court = (id) => id.replaceAll('_', '-')

  // Les tuiles qui attendent une décision (ni « version », ni celles à 0), avec leur id d'écran (tirets)
  const tuiles = $derived((donnees?.tuiles ?? []).filter((t) => t.id !== 'version' && t.nombre > 0).map((t) => ({ ...t, id: court(t.id) })))

  async function lire() {
    try {
      donnees = await api.get('/api/a-traiter')
      erreur = ''
      onmaj(tuiles.reduce((n, t) => n + t.nombre, 0))
    } catch (err) {
      if (err.statut === 401) ondeconnecte()
      else erreur = err.message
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


  onMount(() => {
    lire()
    const id = setInterval(lire, 30000)
    return () => clearInterval(id)
  })

  // « #/a-traiter?tuile=<id> » (l'Anneau) ouvre la liste de la tuile ; sans elle, la première tuile
  const voulue = new URLSearchParams(location.hash.split('?')[1] ?? '').get('tuile')
  let choix = $state(voulue)
  const choisie = $derived(tuiles.find((t) => t.id === choix) ?? (voulue && choix === voulue ? null : tuiles[0]))
</script>

<header class="mb-5">
  <h1 class="titre">À traiter</h1>
</header>

{#if message}<p class="mb-4 text-secondaire" role="status">{message}</p>{/if}

{#if erreur && !donnees}
  <Vide titre="Le calcul ne s'est pas fait." texte={erreur} action={{ libelle: 'Vérifier', onclick: lire }} />
{:else if !donnees}
  <Attente nombre={4} libelle="Lecture de ce qui attend…" />
{:else}
  {#if tuiles.length === 0 && !voulue}
    <Vide ton="calme" titre="Rien à traiter." />
  {/if}
  {#if tuiles.length}
    <div class="grid grid-cols-2 gap-3 md:grid-cols-3 md:gap-4" role="group" aria-label="Ce qui attend une décision">
      {#each tuiles as t (t.id)}
        <Button
          id={t.id}
          variant="outline"
          aria-pressed={choisie?.id === t.id}
          data-selection="propre"
          aria-label="{t.nom} : {t.nombre}"
          onclick={() => (choix = t.id)}
          class="h-auto min-w-0 flex-col items-start justify-between gap-3 rounded-2xl border-border bg-card p-4 text-left whitespace-normal hover:bg-secondary aria-pressed:border-app-texte aria-pressed:bg-secondary md:p-5"
        >
          <span class="etiquette break-words">{t.nom}</span>
          <span class="chiffre text-grand tabular-nums">{t.nombre}</span>
        </Button>
      {/each}
    </div>
  {/if}

  {#if choisie}
    {@const t = choisie}
    {@const origine = donnees.tuiles.find((x) => court(x.id) === t.id)}
    <section class="mt-6" aria-label="Liste : {t.nom}">
      <h2 class="text-intertitre font-semibold">{t.nom}</h2>
      {#if AIDE[t.id]}<p class="mt-1 mb-3 text-secondaire text-muted-foreground">{AIDE[t.id]}</p>{/if}
      <ul class="flex flex-col divide-y rounded-2xl border bg-card px-4 text-secondaire">
        {#each t.elements.slice(0, afficher[t.id] ?? PAGE) as e}
          <li class="flex flex-wrap items-center justify-between gap-2 py-3">
            {#if t.id === 'annonces'}
              <span class="min-w-0">
                <a class="font-medium hover:underline" href={'#/sejour/' + e.sejour_id}>{e.libelle}{e.sejour ? ' : ' + e.sejour : ''}</a>
                <span class="block text-petit text-muted-foreground">Depuis {ilYAOuDate(e.depuis)} : {e.derniere_erreur}</span>
              </span>
              <Button size="sm" variant="outline" onclick={() => renvoyer(e)}>Renvoyer</Button>
            {:else if t.id === 'jetons'}
              <a class="min-w-0 truncate hover:underline" href={'#/sejour/' + e.sejour_id}>{sansRepere(e.nom_jeton)}{e.sejour ? ' (' + e.sejour + ')' : ''}</a>
              <Button size="sm" variant="outline" disabled={session.lecture_seule} onclick={() => supprime(e)}>Supprimé dans Home Assistant</Button>
              {#if session.lecture_seule}<span class="w-full text-petit text-muted-foreground">Registre est en lecture seule : rien ne se coche.</span>{/if}
            {:else if t.id === 'evenements'}
              <span class="min-w-0">
                <span class="block break-words font-medium">{e.titre.trim() || '(titre vide)'}</span>
                <span class="block text-petit text-muted-foreground">{e.chambre}{e.debut ? ' · ' + periode(e.debut, e.fin || e.debut) : ''}</span>
                <span class="block text-petit text-muted-foreground">{e.raison}</span>
              </span>
              <Button size="sm" variant="outline" disabled={session.lecture_seule} onclick={() => ecarter(e)}>Écarter</Button>
            {:else if t.id === 'rattacher'}
              <span class="min-w-0">
                <span class="block break-words font-medium">{e.nom}</span>
                <span class="block text-petit text-muted-foreground">{e.chambre_nom} · {periode(e.arrivee, e.depart)}</span>
              </span>
              <span class="flex flex-wrap items-center gap-2">
                <Button size="sm" variant="outline" href={'#/sejour/' + e.sejour_id}>Relier à carnet</Button>
                <Button size="sm" variant="outline" disabled={session.lecture_seule} onclick={() => nomLibre(e)}>Garder en nom libre</Button>
              </span>
            {:else if t.id === 'jetons-rattacher'}
              <span class="min-w-0">
                <a class="block break-words font-medium hover:underline" href={'#/sejour/' + e.sejour_id}>{e.noms}</a>
                <span class="block text-petit text-muted-foreground">{e.chambre_nom} · {periode(e.arrivee, e.depart)}</span>
              </span>
              <Button size="sm" variant="outline" disabled={session.lecture_seule} onclick={() => jetonRattache(e)}>Rattaché à la main</Button>
            {:else if t.id === 'ha-a-corriger'}
              <span class="min-w-0">
                <a class="block break-words font-medium hover:underline" href={'#/sejour/' + e.sejour_id}>{e.noms}</a>
                <span class="block text-petit text-muted-foreground">{e.chambre_nom} · {periode(e.arrivee, e.depart)}</span>
                <span class="block text-petit">{e.raison}</span>
              </span>
              <Button size="sm" variant="outline" disabled={session.lecture_seule} onclick={() => evenementCorrige(e)}>Corrigé à la main</Button>
            {:else if t.id === 'mots'}
              <div class="min-w-0 flex-1">
                <MotLivreOr mot={e} rangement={origine?.rangement} maitre={session.role === 'maitre'}
                  ontermine={(m) => { message = m; lire() }} />
              </div>
            {:else}
              <span>{e.message}</span>
            {/if}
          </li>
        {/each}
      </ul>
      {#if t.elements.length > (afficher[t.id] ?? PAGE)}
        <Button class="mt-2" variant="outline" onclick={() => (afficher[t.id] = (afficher[t.id] ?? PAGE) + PAGE)}>Afficher plus</Button>
      {/if}
      {#if origine?.erreur}<p class="mt-2 text-petit text-muted-foreground" role="status">{origine.erreur}</p>{/if}
      {#if t.id === 'mots' && origine?.rangement && !origine.rangement.possible}
        <p class="mt-2 text-petit text-muted-foreground" role="status" data-mots-lecture-seule>{origine.rangement.message}</p>
      {/if}
    </section>
  {:else if voulue}
    <Vide ton="calme" titre="Plus rien ici." texte="Ce que l'Anneau te montrait n'attend plus rien." class="mt-6" />
  {/if}
{/if}
<AllerALaTuile pret={donnees !== null} />
