<script>
  // Une soirée de Douze points dans une liste (0.15.0) : pour information. Toucher la ligne l'ouvre dans Douze points.
  import MicVocal from '@lucide/svelte/icons/mic-vocal'
  import { quandSoiree } from '$lib/soirees.js'
  let { soiree } = $props()
  const invites = $derived(soiree.nombre ? `${soiree.nombre} invité${soiree.nombre > 1 ? 's' : ''}` : 'aucun invité pour l\'instant')
</script>

<a href={`/api/soirees/${soiree.id}/ouvrir`} target="_blank" rel="noopener noreferrer" data-soiree={soiree.id}
  class="flex items-start gap-3 px-4 py-3 hover:bg-secondary/60">
  <span class="min-w-0 flex-1">
    <span class="block font-medium break-words">{soiree.nom}</span>
    <span class="block text-petit text-muted-foreground">{quandSoiree(soiree)}, {invites}</span>
    {#if soiree.prenoms.length}<span class="block text-petit text-muted-foreground">{soiree.prenoms.join(', ')}</span>{/if}
    {#if soiree.dorment.length}
      <span class="mt-0.5 block text-petit" data-dorment>Dorment à la maison : {soiree.dorment.map((x) => `${x.prenom} (${x.chambre})`).join(', ')}</span>
    {/if}
  </span>
  <span class="flex shrink-0 items-center gap-1.5 text-petit text-app-texte">
    <MicVocal class="size-4" aria-hidden="true" /> Soirée<span class="sr-only">, ouvrir dans Douze points</span>
  </span>
</a>
