# Spec Delta

## Purpose

Lets an admin connect an agent to Vertex AI from the connection tab, by express API key or by service account file, without editing Gateway configuration.

## ADDED Requirements

### Requirement: Authentication type choice
The connection form SHALL offer API key, Vertex express and Vertex service account, and SHALL show only the inputs of the chosen type. A profile without a stored type MUST behave as API key.

#### Scenario: Switching type
- **WHEN** the admin changes the authentication type
- **THEN** the secret reference and model entries of the previous type are cleared and Apply is disabled

#### Scenario: Profile saved before this change
- **WHEN** an existing profile is loaded and previewed without edits
- **THEN** it shows API key and the preview reports no change

### Requirement: Models match the authentication type
Preview SHALL require `gemini/` upstreams for Vertex express and `vertex_ai/` upstreams for Vertex service account, SHALL reject `vertex_ai/` for API key, and SHALL reject a secret reference of the wrong kind.

#### Scenario: Mismatched model
- **WHEN** a Vertex service account profile names `gemini/gemini-helium`
- **THEN** preview is rejected with a field error and nothing is written

#### Scenario: Mismatched secret
- **WHEN** a Vertex service account profile references an API key secret, or the reverse
- **THEN** preview is rejected and nothing is written

### Requirement: Vertex express routes use a fixed endpoint
Routes of a Vertex express profile SHALL call the Vertex express endpoint. The admin MUST NOT be able to supply an endpoint URL.

#### Scenario: Apply an express profile
- **WHEN** an express profile is previewed
- **THEN** every proposed route carries the Vertex express endpoint and the key reference

### Requirement: Service account file upload
The form SHALL accept one JSON key file by drag-and-drop or file picker. The upload MUST be rejected unless it is at most 16 KB, has type `service_account`, has the required identity fields and uses Google's OAuth token endpoint.

#### Scenario: Valid file
- **WHEN** the admin drops a valid key file
- **THEN** the form shows the account email, project and key id, and fills the project field

#### Scenario: Other credential type
- **WHEN** the file is an `external_account` or user credential, or names another token endpoint
- **THEN** the upload is rejected and nothing is stored

#### Scenario: Insecure page
- **WHEN** the page is served over plain HTTP from a host other than localhost
- **THEN** the form refuses to send the file

### Requirement: Key file confidentiality
The private key MUST NOT be returned by any response, written to logs, audit records, the ledger database or tracked files. Stored key files SHALL be readable only as restrictively as other worker secrets and SHALL be mounted read-only.

#### Scenario: Rejected upload
- **WHEN** an upload fails validation
- **THEN** the error message contains no content from the file

#### Scenario: Replacing a key
- **WHEN** the admin uploads a new file for an applied profile
- **THEN** a new reference is created and the previous file stays available for rollback

### Requirement: Project and location
A Vertex service account profile SHALL carry a project id and a location, location defaulting to `global`. Both MUST be limited to lowercase letters, digits and hyphens.

#### Scenario: Invalid location
- **WHEN** the location contains a dot or slash
- **THEN** the draft is rejected

### Requirement: Rollout confirms the key file
Apply SHALL succeed only when every Gateway instance can read the referenced key file with the same content as the stored one.

#### Scenario: Instance cannot read the file
- **WHEN** an instance does not see the file after restart
- **THEN** the operation fails and the previous configuration is restored
