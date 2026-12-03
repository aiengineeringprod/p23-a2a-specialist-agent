// Template sketch for the P23 A2A specialist. NOT deployed or validated in this project.
@description('Azure region for all resources')
param location string = resourceGroup().location

@description('Container image for the API (built from backend/Dockerfile)')
param apiImage string

@description('Container image for the console (built from frontend/Dockerfile)')
param uiImage string

@description('Name of the managed identity that reads secrets and calls Azure OpenAI')
param identityName string = 'p23-a2a-agent-id'

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: identityName
  location: location
}

resource openAi 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: 'p23-a2a-openai'
  location: location
  kind: 'OpenAI'
  sku: { name: 'S0' }
  properties: { customSubDomainName: 'p23-a2a-openai', publicNetworkAccess: 'Enabled' }
}

resource postgres 'Microsoft.DBforPostgreSQL/flexibleServers@2023-12-01-preview' = {
  name: 'p23-a2a-postgres'
  location: location
  sku: { name: 'Standard_B1ms', tier: 'Burstable' }
  properties: {
    version: '16'
    administrativeLogin: 'p23admin'
    administrativePassword: 'set-from-key-vault-not-in-source'
    storage: { storageSizeGB: 32 }
  }
}

resource environment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'p23-a2a-env'
  location: location
  properties: {}
}

output apiIdentityId string = identity.id
output openAiEndpoint string = openAi.properties.endpoint
