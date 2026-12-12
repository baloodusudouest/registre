<script>
  // Séjours : la page du registre. Une ligne par lit, les jours en colonnes (hier → quatre semaines),
  // chaque séjour en bande portant le nom des invités. Toucher une bande ouvre la fiche.
  // Sous la frise, la même chose en liste (plus commode au pouce).
  import { onMount } from 'svelte'
  import Plus from '@lucide/svelte/icons/plus'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import Vide from '$lib/components/Vide.svelte'
  import { ajouter, ecart, nomJour, numero, mois, periode, ETATS, noms } from '$lib/format.js'

  const JOURS = 29

  let donnees = $state(null)
  let erreur = $state('')

  const debut = $derived(donnees ? ajouter(donnees.aujourdhui, -1) : '')
  const fin = $derived(donnees ? ajouter(debut, JOURS - 1) : '')
  const jours = $derived(donnees ? Array.from({ length: JOURS }, (_, i) => ajouter(debut, i)) : [])

  function lignes(ch) {
    return Array.from({ length: ch.lits }, (_, i) => ({
      lit: i + 1,
      sejours: donnees.sejours.filter((s) => s.chambre === ch.cle && s.lit === i + 1 && s.depart >= debut && s.arrivee <= fin),
    }))
  }

  async function lire() {
    try {
      donnees = await api.get('/api/sejours')
    } catch (err) {
      erreur = err.message
    }
  }
  onMount(lire)
</script>

<header class="mb-6 flex flex-wrap items-end justify-between gap-3">
  <h1 class="titre">Séjours</h1>
  <Button href="#/nouveau" size="lg"><Plus class="size-4" aria-hidden="true" /> Nouveau séjour</Button>
</header>

{#if erreur}
  <p class="text-sm text-destructive" role="alert">{erreur}</p>
{:else if !donnees}
  <p class="text-sm text-muted-foreground">Lecture du registre…</p>
{:else if !donnees.chambres.length}
  <p class="max-w-prose text-sm text-muted-foreground">
    Aucune chambre n'est déclarée. {donnees.erreur} Pose le fichier <code>chambres.json</code> dans le dossier de données,
    puis recharge-le depuis Réglages.
  </p>
{:else}
  <section aria-label="Frise des quatre prochaines semaines" class="-mx-4 overflow-x-auto px-4 pb-2 md:mx-0 md:px-0">
    <div class="frise w-max text-sm" style={`--n:${JOURS}`}>
      <div></div>
      {#each jours as j, i}
        <div class={['flex flex-col items-center pb-2 text-xs tabular-nums text-muted-foreground', j === donnees.aujourdhui && 'aujourdhui rounded-t-lg text-foreground']}>
          <span class="h-4 leading-4">{numero(j) === 1 || i === 0 ? mois(j) : ''}</span>
          <span>{nomJour(j)}</span>
          <span class={['text-sm', j === donnees.aujourdhui ? 'font-semibold text-primary' : 'text-foreground/80']}>{numero(j)}</span>
        </div>
      {/each}

      {#each donnees.chambres as ch}
        <div class="sticky left-0 mt-3 w-max pb-1 text-[0.8rem] font-medium" style="grid-column: 1 / -1">
          {ch.nom}
        </div>
        {#each lignes(ch) as l}
          <div class="sticky left-0 z-10 flex h-11 items-center bg-background pr-2 text-xs text-muted-foreground">
            Lit {l.lit}
          </div>
          <div class="relative grid h-11" style={`grid-column: 2 / -1; grid-template-columns: repeat(${JOURS}, var(--jour))`}>
            {#each jours as j}
              <span class={['border-l border-border/40', j === donnees.aujourdhui && 'aujourdhui']} aria-hidden="true"></span>
            {/each}
            {#each l.sejours as s}
              <a
                href={'#/sejour/' + s.id}
                data-etat={s.etat}
                class="bande absolute inset-y-1.5 flex items-center overflow-hidden rounded-md px-2 text-[0.8rem] font-medium text-ellipsis whitespace-nowrap text-foreground hover:brightness-125"
                style={`left: calc((${ecart(debut, s.arrivee < debut ? debut : s.arrivee)}) * var(--jour) + 2px); width: calc((${ecart(s.arrivee < debut ? debut : s.arrivee, s.depart > fin ? fin : s.depart) + 1}) * var(--jour) - 4px)`}
                title={`${noms(s)} : ${periode(s.arrivee, s.depart)}`}
              ><span class="truncate">{noms(s)}</span></a>
            {/each}
          </div>
        {/each}
      {/each}
    </div>
  </section>

  <section aria-label="Séjours à venir" class="mt-10 max-w-2xl">
    <h2 class="mb-3 text-base font-medium">En cours et à venir</h2>
    {#if !donnees.sejours.length}
      <!-- 0.6.2 (audit du 12/12/2026) : l'action sur place, plutôt que « va chercher le bouton plus haut » -->
      <Vide titre="Personne n'est attendu pour l'instant." action={{ libelle: 'Noter un séjour', href: '#/nouveau' }} />
    {:else}
      <ul class="divide-y rounded-2xl border bg-card">
        {#each donnees.sejours as s}
          <li>
            <a href={'#/sejour/' + s.id} class="flex items-baseline justify-between gap-3 px-4 py-3 hover:bg-secondary/60">
              <span class="min-w-0">
                <span class="block truncate font-medium">{noms(s)}</span>
                <span class="block text-xs text-muted-foreground">{s.chambre_nom}, lit {s.lit}, {periode(s.arrivee, s.depart)}</span>
              </span>
              <span class={['shrink-0 text-xs', s.etat === 'en_cours' ? 'text-primary' : 'text-muted-foreground']}>{ETATS[s.etat]}</span>
            </a>
          </li>
        {/each}
      </ul>
    {/if}
  </section>
{/if}
