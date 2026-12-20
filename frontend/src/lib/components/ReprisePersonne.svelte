<script>
  // 0.11.0 — Reprise des séjours d'une personne (fiche Personne) : résumé (séjours, nuits, mots, photos, premier et
  // dernier séjour ; les séjours test ne comptent pas), puis une carte par séjour, du plus récent au plus ancien :
  // tous les mots du livre d'or du séjour (lecture seule : ranger un mot se fait depuis le séjour) et ses 6 premières
  // photos (vignettes relayées par Registre, jamais d'adresse de Sillage ni d'Immich). Une source en panne n'éteint
  // que son bloc ; lectures gardées 10 minutes, « Rafraîchir » relit tout.
  import Repliable from '$lib/components/Repliable.svelte'
  import { onMount } from 'svelte'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import { periode, ETATS } from '$lib/format.js'
  import { dateCourte } from '$lib/dates.ts'

  let { cle } = $props()

  let r = $state(null)
  let erreur = $state('')
  let attente = $state(false)

  async function lire(rafraichir = false) {
    attente = true
    try {
      r = await api.get('/api/annuaire/souvenirs?cle=' + encodeURIComponent(cle) + (rafraichir ? '&rafraichir=true' : ''))
      erreur = ''
    } catch (err) {
      erreur = err.message
    }
    attente = false
  }

  const GROUPES = [['en_cours', 'En cours'], ['a_venir', 'À venir'], ['passe', 'Passés']]
  const noms = (m) => m.signataires.map((x) => x.nom).filter(Boolean).join(', ') || 'Sans signataire'
  const pluriel = (n, mot) => `${n} ${mot}${n > 1 ? 's' : ''}`
  const alt = (p) => `Photo du ${dateCourte(p.date)}${p.personnes.length ? ' avec ' + p.personnes.join(', ') : ''}`

  onMount(() => lire())
</script>

<section class="min-w-0 rounded-2xl border bg-card p-5 lg:col-span-2" aria-labelledby="p-sejours" data-sejours data-reprise>
  <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
    <h2 id="p-sejours" class="font-medium">Séjours et souvenirs</h2>
    <Button variant="outline" size="sm" disabled={attente} onclick={() => lire(true)}>Rafraîchir</Button>
  </div>

  {#if erreur}
    <p class="text-secondaire text-destructive" role="alert">{erreur}</p>
  {:else if !r}
    <p class="text-secondaire text-muted-foreground">Lecture des séjours, du livre d'or et des photos…</p>
  {:else}
    <dl class="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4" data-resume>
      {#each [['Séjours', r.resume.sejours], ['Nuits', r.resume.nuits], ['Mots', r.resume.mots],
              ['Photos', r.resume.photos + (r.resume.photos_plus ? '+' : '')]] as [nom, n]}
        <div class="rounded-xl border bg-background/40 p-3">
          <dt class="etiquette">{nom}</dt>
          <dd class="mt-1 text-grand font-light tabular-nums">{n}</dd>
        </div>
      {/each}
    </dl>
    {#if r.resume.premier}
      <p class="mb-4 flex flex-wrap gap-x-4 gap-y-1 text-secondaire text-muted-foreground" data-dates>
        <span>Premier séjour : <span class="text-foreground">{dateCourte(r.resume.premier)}</span></span>
        {#if r.resume.dernier}<span>Dernier : <span class="text-foreground">{dateCourte(r.resume.dernier)}</span></span>{/if}
        {#if r.resume.prochain}<span>Prochain : <span class="text-foreground">{dateCourte(r.resume.prochain)}</span></span>{/if}
      </p>
    {/if}
    {#if r.carnet_erreur}<p class="mb-2 text-petit text-muted-foreground" role="status">{r.carnet_erreur}</p>{/if}
    {#if r.sillage_erreur}<p class="mb-2 text-petit text-muted-foreground" role="status">{r.sillage_erreur}</p>{/if}

    {#each GROUPES as [quand, nom]}
      {@const liste = r.sejours.filter((s) => s.quand === quand)}
      {#if liste.length}
        <h3 class="sr-only">{nom}</h3>
        {#if quand === 'a_venir'}
          <Repliable titre={nom} nombre={liste.length}>
          <ul class="divide-y text-secondaire">
            {#each liste as s (s.id)}
              <li>
                <a href={'#/sejour/' + s.id} class="flex flex-wrap items-baseline justify-between gap-x-3 py-2 hover:bg-secondary/40">
                  <span class={['min-w-0', s.test && 'barre']}>{s.chambre_nom} · {periode(s.arrivee, s.depart)}</span>
                  <span class="text-petit text-muted-foreground">{ETATS[s.etat]}{s.test ? ' · test' : ''}</span>
                </a>
              </li>
            {/each}
          </ul>
          </Repliable>
        {:else}
          <Repliable titre={nom} nombre={liste.length}>
          <ul class="flex flex-col gap-3">
            {#each liste as s (s.id)}
              <li class="min-w-0 rounded-xl border bg-background/40 p-4" data-carte-sejour={s.id}>
                <a href={'#/sejour/' + s.id} class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 hover:text-foreground">
                  <span class={['min-w-0 font-medium', s.test && 'barre']}>{s.chambre_nom} · {periode(s.arrivee, s.depart)}</span>
                  <span class="text-petit text-muted-foreground">{ETATS[s.etat]}{s.test ? ' · test' : ''}{s.repris ? ' · repris' : ''}</span>
                </a>

                <div class="mt-3" data-mots>
                  {#if s.mots.length}
                    <ul class="flex flex-col gap-2 text-secondaire">
                      {#each s.mots as m (m.cle)}
                        <li class="min-w-0 border-l-2 border-primary/40 pl-3">
                          <p class="whitespace-pre-line break-words">{m.message}</p>
                          <p class="mt-0.5 text-petit text-muted-foreground"><span class="break-words">{noms(m)}</span>{m.le ? ' · ' + dateCourte(m.le) : ''}</p>
                        </li>
                      {/each}
                    </ul>
                  {:else if s.livre_erreur && !r.carnet_erreur}
                    <p class="text-petit text-muted-foreground" role="status">Livre d'or : {s.livre_erreur}</p>
                  {:else if !s.livre_erreur}
                    <p class="text-petit text-muted-foreground">Aucun mot dans le livre d'or.</p>
                  {/if}
                </div>

                <div class="mt-3" data-photos-sejour>
                  {#if s.photos.length}
                    <ul class="grid grid-cols-3 gap-2 sm:grid-cols-6">
                      {#each s.photos as p (p.id)}
                        <li class="min-w-0">
                          <a href={`/api/photos/${encodeURIComponent(p.id)}/immich`} target="_blank" rel="noopener noreferrer" aria-label={`${alt(p)} : ouvrir dans Immich`}>
                            <img src={p.miniature} alt={alt(p)} loading="lazy" class="aspect-square w-full rounded-lg object-cover" />
                          </a>
                        </li>
                      {/each}
                    </ul>
                    {#if s.photos_total > s.photos.length}
                      <a href={'#/sejour/' + s.id + '?onglet=souvenirs'} class="mt-2 inline-block text-secondaire text-app-texte underline-offset-4 hover:underline">
                        Voir les autres photos ({s.photos_total - s.photos.length}{s.photos_plus ? '+' : ''})
                      </a>
                    {/if}
                  {:else if s.photos_erreur && !r.sillage_erreur}
                    <p class="text-petit text-muted-foreground" role="status">Photos : {s.photos_erreur}</p>
                  {:else if !s.photos_erreur}
                    <p class="text-petit text-muted-foreground">Aucune photo.</p>
                  {/if}
                </div>
                {#if s.mots.length}
                  <p class="mt-3 text-petit text-muted-foreground">{pluriel(s.mots.length, 'mot')} · ranger un mot se fait depuis le séjour.</p>
                {/if}
              </li>
            {/each}
          </ul>
          </Repliable>
        {/if}
      {/if}
    {/each}
  {/if}
</section>
