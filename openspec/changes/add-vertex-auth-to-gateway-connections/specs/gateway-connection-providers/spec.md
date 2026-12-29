# Spec Delta

## MODIFIED Requirements

### Requirement: Provider-neutral connection form
For the API key authentication type, the connection form SHALL label the provider secret and model fields without naming Google, SHALL offer the catalog providers for selection and SHALL describe a shared secret reference as sharing the upstream provider account quota rather than a Google project.

#### Scenario: Admin opens a new profile
- **WHEN** the admin opens the connections tab with a reachable Gateway catalog
- **THEN** the provider list contains the catalog providers and no field label shown for the API key type is specific to Google

#### Scenario: Vertex type chosen
- **WHEN** the admin chooses a Vertex authentication type
- **THEN** labels may name Vertex and Google
