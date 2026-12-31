## MODIFIED Requirements

### Requirement: Provider-scoped model entries
Each model entry SHALL name only an upstream of either `<provider>/*` or `<provider>/<model>`, and the route name SHALL be that upstream. The connection form MUST NOT ask for a separate name. Saving a draft MUST reject a bare `*`, an asterisk anywhere other than the whole segment after the first `/`, and characters outside the existing allowed set. Preview MUST reject a provider absent from the catalog and a concrete model absent from that provider's catalog entries. Routes produced from wildcard entries MUST carry exactly the agent's tag, like concrete routes. A profile applied earlier with a different name SHALL stay readable and keep that name until an admin removes or replaces the entry.

#### Scenario: Provider wildcard accepted
- **WHEN** an admin saves and previews an entry with upstream `anthropic/*`, and `anthropic` has chat models in the catalog
- **THEN** preview proposes a route `model_name: anthropic/*`, `model: anthropic/*` tagged with the agent code

#### Scenario: Bare or misplaced wildcard
- **WHEN** an admin saves an upstream `*` or `gemini/*-flash`
- **THEN** the draft is rejected with a field-specific error and the applied configuration is unchanged

#### Scenario: Misspelled provider
- **WHEN** an admin previews an entry with upstream `antropic/*`
- **THEN** preview rejects it because `antropic` is not a catalog provider

#### Scenario: Profile saved with an alias
- **WHEN** an admin opens an applied profile whose entry is named `tap-flash-lite`
- **THEN** the entry still shows that name, marked as a legacy name, and previewing without edits changes nothing
