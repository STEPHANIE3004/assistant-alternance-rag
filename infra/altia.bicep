// Altia sur Azure Container Apps : un seul conteneur, l'interface en mode démo (MODE_DEMO=1).
// Sans visite, l'application descend à zéro conteneur : aucun calcul n'est alors facturé.
@description('Région Azure. Un abonnement étudiant n\'en autorise que quelques-unes.')
param region string = resourceGroup().location

@description('Image à déployer, par exemple ghcr.io/stephanie3004/assistant-alternance-rag:<commit>')
param image string

@description('Fournisseur du LLM : groq, mistral ou openai')
param llmFournisseur string = 'groq'

@description('Nom du modèle chez ce fournisseur')
param llmModele string = 'openai/gpt-oss-120b'

@secure()
@description('Clé du LLM. Vide : la page s\'affiche, mais ne répond pas aux questions.')
param llmApiKey string = ''

@allowed(['oui', 'non'])
@description('Envoyer les vraies offres au LLM ? Voir docs/autorisation_lba.md')
param offresReelles string = 'non'

var avecCle = !empty(llmApiKey)

resource environnement 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'altia-env'
  location: region
  properties: {} // pas de Log Analytics, qui est facturé à part : les journaux se lisent en direct
}

resource altia 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'altia'
  location: region
  properties: {
    managedEnvironmentId: environnement.id
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8501
        allowInsecure: false // http est redirigé vers https
      }
      secrets: avecCle ? [{ name: 'llm-api-key', value: llmApiKey }] : []
    }
    template: {
      containers: [
        {
          name: 'interface'
          image: image
          // « args » remplace la commande de l'image ; « command » s'y ajouterait, et l'application planterait.
          args: [
            'python', '-m', 'streamlit', 'run', 'interface.py'
            '--server.port', '8501', '--server.address', '0.0.0.0', '--server.headless', 'true'
          ]
          resources: { cpu: json('1.0'), memory: '2Gi' }
          env: concat([
            { name: 'MODE_DEMO', value: '1' }
            { name: 'LLM_FOURNISSEUR', value: llmFournisseur }
            { name: 'LLM_MODELE', value: llmModele }
            { name: 'LLM_OFFRES_REELLES', value: offresReelles }
          ], avecCle ? [{ name: 'LLM_API_KEY', secretRef: 'llm-api-key' }] : [])
          probes: [
            {
              type: 'Startup'
              httpGet: { path: '/_stcore/health', port: 8501 }
              periodSeconds: 5
              failureThreshold: 24 // deux minutes pour démarrer
            }
          ]
        }
      ]
      scale: {
        minReplicas: 0
        maxReplicas: 1 // un seul conteneur : le quota de questions reste commun, et la dépense bornée
      }
    }
  }
}

output adresse string = 'https://${altia.properties.configuration.ingress.fqdn}'
