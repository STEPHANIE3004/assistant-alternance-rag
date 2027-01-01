#!/usr/bin/env bash
# À lancer UNE fois, dans Azure Cloud Shell (bash), sur https://shell.azure.com
# Autorise ce dépôt GitHub, et lui seul (branche main), à déployer dans le groupe « altia ».
# Aucun mot de passe n'est créé : GitHub et Azure se reconnaissent par un jeton de courte durée (OIDC).
# Le script peut être relancé sans risque.
set -euo pipefail

GROUPE="altia"
IDENTITE="altia-github"
# Les numéros sont ceux du compte et du dépôt : un dépôt recréé sous le même nom n'aurait pas l'accès.
SUJET="repo:STEPHANIE3004@235051381/assistant-alternance-rag@1495008787:ref:refs/heads/main"

echo "1/4 Recherche d'une région autorisée par l'abonnement..."
AUTORISEES=$(az policy assignment list \
  --query "[].parameters.listOfAllowedLocations.value[]" -o tsv 2>/dev/null | sort -u || true)
REGION="${1:-}"
if [ -z "$REGION" ]; then
  # De la plus proche à la plus lointaine ; à défaut, la première de la liste autorisée.
  for choix in francecentral westeurope spaincentral italynorth germanywestcentral swedencentral uksouth norwayeast; do
    if [ -z "$AUTORISEES" ] || grep -qx "$choix" <<<"$AUTORISEES"; then REGION="$choix"; break; fi
  done
  REGION="${REGION:-$(head -n 1 <<<"$AUTORISEES")}"
fi
echo "    Région : $REGION"

echo "2/4 Activation des services (une à trois minutes)..."
az provider register --namespace Microsoft.App --wait
az provider register --namespace Microsoft.ManagedIdentity --wait

echo "3/4 Groupe de ressources et identité de déploiement..."
az group create --name "$GROUPE" --location "$REGION" -o none
az identity create --name "$IDENTITE" --resource-group "$GROUPE" --location "$REGION" -o none
az identity federated-credential create --name github-main --identity-name "$IDENTITE" \
  --resource-group "$GROUPE" --issuer https://token.actions.githubusercontent.com \
  --subject "$SUJET" --audiences api://AzureADTokenExchange -o none

echo "4/4 Droits limités à ce groupe..."
OBJET=$(az identity show -n "$IDENTITE" -g "$GROUPE" --query principalId -o tsv)
az role assignment create --assignee-object-id "$OBJET" --assignee-principal-type ServicePrincipal \
  --role Contributor --scope "$(az group show -n "$GROUPE" --query id -o tsv)" -o none

cat <<FIN

Terminé. À copier dans GitHub : Settings, Secrets and variables, Actions, onglet Variables.
Ce sont des identifiants, pas des mots de passe.

AZURE_CLIENT_ID        $(az identity show -n "$IDENTITE" -g "$GROUPE" --query clientId -o tsv)
AZURE_TENANT_ID        $(az account show --query tenantId -o tsv)
AZURE_SUBSCRIPTION_ID  $(az account show --query id -o tsv)
FIN
