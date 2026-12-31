# Spec Delta

## ADDED Requirements

### Requirement: Connections carry no rate limit
The connections tab SHALL NOT ask for, and rendered routes SHALL NOT contain, a request-per-minute or token-per-minute limit. A profile saved earlier with such values MUST still load, preview and apply.

#### Scenario: New connection
- **WHEN** an admin applies a new profile
- **THEN** its routes have no `rpm` or `tpm`

#### Scenario: Profile saved before the change
- **WHEN** a stored profile holds `rpm` 2000 and the admin previews and applies it
- **THEN** it succeeds and its routes have no `rpm` or `tpm`

## MODIFIED Requirements

### Requirement: Preview summarises changes against the applied profile
Every preview SHALL show, above the full configuration, a summary of the admin-editable fields that differ between the previewed draft and the last applied profile of the same agent, one line per field with the old and new value. The summary MUST state explicitly when nothing differs and when the agent has never been applied, and MUST state that changes made outside the UI are reviewed through reconciliation, not in this summary.

#### Scenario: One field changed
- **WHEN** the applied profile has a budget of 10 USD and the previewed draft has 20 USD
- **THEN** the summary shows a single line for the budget from 10 to 20

#### Scenario: Nothing changed
- **WHEN** the previewed draft equals the applied profile
- **THEN** the summary states that there is no change against the running configuration

#### Scenario: Never applied
- **WHEN** the agent has no applied profile
- **THEN** the summary states that the whole configuration is new
