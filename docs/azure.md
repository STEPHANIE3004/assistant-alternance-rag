# Mettre Altia sur Azure

En ligne : https://altia.orangecoast-f9df8807.spaincentral.azurecontainerapps.io

La page de questions tourne dans un seul conteneur, sur Azure Container Apps. Sans visite, elle s'arrête ; à la visite suivante, elle redémarre, ce qui demande un peu de patience au premier visiteur.

## Mise en ligne

1. **Ouvrir le compte** : [Azure for Students](https://azure.microsoft.com/free/students/), avec l'adresse de l'école. Aucune carte bancaire n'est demandée.
2. **Autoriser ce dépôt** : ouvrir [Cloud Shell](https://shell.azure.com) en mode bash, puis lancer :

   ```bash
   curl -sSO https://raw.githubusercontent.com/STEPHANIE3004/assistant-alternance-rag/main/infra/preparer_azure.sh
   bash preparer_azure.sh
   ```

   Copier les trois identifiants affichés dans GitHub : *Settings*, *Secrets and variables*, *Actions*, onglet *Variables*.
3. **Donner la clé du LLM** : même écran, onglet *Secrets*, nom `LLM_API_KEY`.
4. **Déployer** : onglet *Actions*, « Déployer sur Azure », *Run workflow*. Si l'étape « Vérifier que l'image est publique » échoue, ouvrir *Packages*, `assistant-alternance-rag`, *Package settings*, rendre l'image publique, puis relancer.

L'adresse du site s'affiche à la fin du déploiement.

La démo répond sur les offres fictives. Pour les vraies offres, ajouter la variable `LLM_OFFRES_REELLES` avec la valeur `oui` (onglet *Variables*), puis relancer le déploiement.

## Choix techniques

- **Azure Container Apps** plutôt qu'une machine virtuelle : pas de serveur à entretenir, et rien à payer en calcul quand personne ne visite.
- **Aucun mot de passe Azure dans GitHub** : le dépôt prouve son identité avec un jeton de courte durée (OIDC), valable seulement depuis la branche `main`.
- **Infrastructure écrite en code** ([`infra/altia.bicep`](../infra/altia.bicep)) : tout peut être supprimé puis recréé à l'identique.
- **Un seul conteneur au maximum** : la dépense est bornée et le quota de questions reste commun à tous les visiteurs.

## Tout supprimer

```bash
az group delete --name altia
```
