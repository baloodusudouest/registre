<script>
  // Choix d'un invité : nom tapé librement, ou personne de carnet proposée pendant la frappe (liste du navigateur).
  // Le nom choisi exactement dans la liste relie l'invité à carnet (personne_id) ; sinon c'est un nom libre.
  let { invite = $bindable(), personnes = [], libelle = 'Invité', requis = false, id } = $props()

  const champ = 'h-10 rounded-lg border border-input bg-transparent px-3 text-courant'
  const liste = `personnes-${id}`

  const cherche = (nom) =>
    personnes.find((p) => p.nom.toLocaleLowerCase('fr') === nom.trim().toLocaleLowerCase('fr'))

  function saisir(e) {
    const nom = e.currentTarget.value
    const trouve = cherche(nom)
    invite = { nom, personne_id: trouve ? trouve.personne_id : '' }
  }

  // La liste de carnet arrive après coup (lecture au serveur) : un nom déjà tapé, ou déjà là, doit s'y relier
  // quand elle arrive. Sans cela, taper avant la fin de la lecture laissait « Nom libre » pour toujours.
  $effect(() => {
    if (personnes.length && invite.nom.trim() && !invite.personne_id) {
      const trouve = cherche(invite.nom)
      if (trouve) invite = { nom: invite.nom, personne_id: trouve.personne_id }
    }
  })
</script>

<label class="flex flex-col gap-1 text-secondaire">{libelle}
  <input value={invite.nom} oninput={saisir} maxlength="80" required={requis} autocomplete="off"
    list={liste} class={champ} placeholder="Prénom Nom" data-choix-personne />
  <datalist id={liste}>
    {#each personnes as p (p.personne_id)}<option value={p.nom}></option>{/each}
  </datalist>
  {#if invite.nom.trim()}
    <span class="text-petit text-muted-foreground" data-lien-carnet={invite.personne_id ? 'oui' : 'non'}>
      {invite.personne_id ? 'Relié à carnet' : 'Nom libre : pas de fiche carnet (allergies non vérifiées)'}</span>
  {/if}
</label>
