targetScope = 'resourceGroup'

@description('Azure region for the Container App.')
param location string = resourceGroup().location

@description('Container App name.')
@minLength(2)
@maxLength(31)
param appName string

@description('Existing Container Apps environment name.')
param environmentName string

@description('Existing environment storage-link name.')
param environmentStorageName string

@description('Existing Azure Container Registry name.')
param registryName string

@description('Existing user-assigned managed identity name.')
param identityName string

@description('Versionless Key Vault URI ending in a slash.')
param keyVaultUri string

@description('Immutable image reference, preferably including its sha256 digest.')
param imageReference string

@description('Unique lowercase suffix used to force a fresh revision.')
param revisionSuffix string

@description('Only source IPv4 CIDR allowed to reach the public ingress.')
param allowedIPv4Cidr string

@description('Azure Document Intelligence endpoint.')
param documentIntelligenceEndpoint string

@description('Azure OpenAI v1 endpoint.')
param azureOpenAIEndpoint string

@description('Azure OpenAI deployment name.')
param azureOpenAIDeployment string

@description('Microsoft confidential web application client ID.')
param microsoftClientId string

@description('Microsoft personal-account authorization authority.')
param microsoftAuthority string

@description('Exact Microsoft web callback registered for this Container App.')
param microsoftRedirectUri string

@description('Space-delimited delegated Microsoft Graph scopes.')
param microsoftLoginScopes string = 'User.Read Mail.Send'

@description('Comma-separated exact Microsoft account allowlist.')
param microsoftAllowedEmails string

@description('Public frontend origin used for redirects, CORS, and CSRF.')
param frontendBaseUrl string

@description('Whether application and CSRF cookies require HTTPS.')
param sessionCookieSecure bool = true

@description('Application session lifetime in seconds.')
param sessionTtlSeconds int = 28800

@description('Keep legacy password secret references available while the old revision is active.')
param preserveLegacyPasswordSecrets bool = false

resource environment 'Microsoft.App/managedEnvironments@2024-03-01' existing = {
  name: environmentName
}

resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' existing = {
  name: registryName
}

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: identityName
}

resource containerApp 'Microsoft.App/containerApps@2025-01-01' = {
  name: appName
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identity.id}': {}
    }
  }
  properties: {
    managedEnvironmentId: environment.id
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        allowInsecure: false
        external: true
        ipSecurityRestrictions: [
          {
            action: 'Allow'
            description: 'Only the explicitly configured operator network may reach this test app.'
            ipAddressRange: allowedIPv4Cidr
            name: 'operator-network'
          }
        ]
        targetPort: 8000
        traffic: [
          {
            latestRevision: true
            weight: 100
          }
        ]
        transport: 'auto'
      }
      registries: [
        {
          identity: identity.id
          server: registry.properties.loginServer
        }
      ]
      secrets: concat([
          {
            identity: identity.id
            keyVaultUrl: '${keyVaultUri}secrets/document-intelligence-key'
            name: 'document-intelligence-key'
          }
          {
            identity: identity.id
            keyVaultUrl: '${keyVaultUri}secrets/azure-openai-api-key'
            name: 'azure-openai-api-key'
          }
          {
            identity: identity.id
            keyVaultUrl: '${keyVaultUri}secrets/microsoft-client-secret'
            name: 'microsoft-client-secret'
          }
          {
            identity: identity.id
            keyVaultUrl: '${keyVaultUri}secrets/microsoft-token-encryption-key'
            name: 'microsoft-token-encryption-key'
          }
        ], preserveLegacyPasswordSecrets ? [
          {
            identity: identity.id
            keyVaultUrl: '${keyVaultUri}secrets/invoice-review-password'
            name: 'invoice-review-password'
          }
          {
            identity: identity.id
            keyVaultUrl: '${keyVaultUri}secrets/invoice-review-session-secret'
            name: 'invoice-review-session-secret'
          }
        ] : [])
    }
    template: {
      revisionSuffix: revisionSuffix
      containers: [
        {
          name: 'invoice-review'
          image: imageReference
          env: [
            {
              name: 'AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT'
              value: documentIntelligenceEndpoint
            }
            {
              name: 'AZURE_DOCUMENT_INTELLIGENCE_KEY'
              secretRef: 'document-intelligence-key'
            }
            {
              name: 'AZURE_OPENAI_ENDPOINT'
              value: azureOpenAIEndpoint
            }
            {
              name: 'AZURE_OPENAI_DEPLOYMENT'
              value: azureOpenAIDeployment
            }
            {
              name: 'AZURE_OPENAI_API_KEY'
              secretRef: 'azure-openai-api-key'
            }
            {
              name: 'MICROSOFT_CLIENT_ID'
              value: microsoftClientId
            }
            {
              name: 'MICROSOFT_CLIENT_SECRET'
              secretRef: 'microsoft-client-secret'
            }
            {
              name: 'MICROSOFT_AUTHORITY'
              value: microsoftAuthority
            }
            {
              name: 'MICROSOFT_REDIRECT_URI'
              value: microsoftRedirectUri
            }
            {
              name: 'MICROSOFT_LOGIN_SCOPES'
              value: microsoftLoginScopes
            }
            {
              name: 'MICROSOFT_ALLOWED_EMAILS'
              value: microsoftAllowedEmails
            }
            {
              name: 'MICROSOFT_TOKEN_ENCRYPTION_KEY'
              secretRef: 'microsoft-token-encryption-key'
            }
            {
              name: 'FRONTEND_BASE_URL'
              value: frontendBaseUrl
            }
            {
              name: 'SESSION_COOKIE_SECURE'
              value: string(sessionCookieSecure)
            }
            {
              name: 'SESSION_TTL_SECONDS'
              value: string(sessionTtlSeconds)
            }
          ]
          probes: [
            {
              type: 'Startup'
              failureThreshold: 30
              httpGet: {
                path: '/health'
                port: 8000
                scheme: 'HTTP'
              }
              initialDelaySeconds: 1
              periodSeconds: 3
              successThreshold: 1
              timeoutSeconds: 2
            }
            {
              type: 'Readiness'
              failureThreshold: 5
              httpGet: {
                path: '/health'
                port: 8000
                scheme: 'HTTP'
              }
              initialDelaySeconds: 2
              periodSeconds: 10
              successThreshold: 1
              timeoutSeconds: 2
            }
            {
              type: 'Liveness'
              failureThreshold: 3
              httpGet: {
                path: '/health'
                port: 8000
                scheme: 'HTTP'
              }
              initialDelaySeconds: 10
              periodSeconds: 30
              successThreshold: 1
              timeoutSeconds: 2
            }
          ]
          resources: {
            cpu: json('1.0')
            memory: '2Gi'
          }
          volumeMounts: [
            {
              mountPath: '/app/backend/data'
              volumeName: 'invoice-review-data'
            }
          ]
        }
      ]
      scale: {
        maxReplicas: 1
        minReplicas: 1
      }
      volumes: [
        {
          mountOptions: 'dir_mode=0770,file_mode=0660,uid=10001,gid=10001,cache=strict,nobrl'
          name: 'invoice-review-data'
          storageName: environmentStorageName
          storageType: 'AzureFile'
        }
      ]
    }
  }
}

output fqdn string = containerApp.properties.configuration.ingress.fqdn
output latestRevisionName string = containerApp.properties.latestRevisionName
output deployedImageReference string = imageReference
