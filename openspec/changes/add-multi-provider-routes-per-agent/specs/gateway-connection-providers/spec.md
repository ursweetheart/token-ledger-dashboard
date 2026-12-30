# Spec Delta

## ADDED Requirements

### Requirement: Per-model provider credential
A model entry SHALL accept its own authentication type and credential reference, and SHALL use the profile's when it gives none. The same model prefix rules as for a profile-level type apply to the entry. All routes of a profile MUST carry exactly the agent's tag.

#### Scenario: Vertex and AI Studio in one profile
- **WHEN** an admin applies a profile with one entry using a Vertex service account and a `vertex_ai/` model, and one using an API key and a `gemini/` model
- **THEN** both routes are deployed with their own credential and the agent's tag, and one Virtual Key reaches both

#### Scenario: Prefix does not match the entry's type
- **WHEN** an entry uses an API key with a `vertex_ai/` model
- **THEN** the draft is rejected with an error naming that entry

#### Scenario: Existing profile
- **WHEN** a profile saved before this change is previewed
- **THEN** its proposed routes are unchanged

### Requirement: Verification covers every credential
Gateway verification SHALL send one request with a concrete model for each distinct credential of the profile and MUST NOT report success unless all succeed.

#### Scenario: One credential is invalid
- **WHEN** the Vertex entry answers and the AI Studio key is rejected
- **THEN** verification fails and names the failing entry without showing any credential

#### Scenario: A credential used only by a wildcard entry
- **WHEN** verification is started without a concrete test model for that credential
- **THEN** it is rejected before any provider request is sent
