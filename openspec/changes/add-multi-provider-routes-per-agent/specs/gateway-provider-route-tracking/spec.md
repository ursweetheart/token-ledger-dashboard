# Spec Delta

## Purpose

Records which provider path each Gateway call took, so usage of one agent can be told apart between Vertex and Google AI Studio.

## ADDED Requirements

### Requirement: Route stored per Gateway call
Each Gateway call loaded into the ledger SHALL record its provider route: `vertex`, `ai_studio`, or the provider's name. A call whose provider is unknown MUST be left empty, never guessed from the alias.

#### Scenario: Vertex express
- **WHEN** a call used the `gemini` provider against the Vertex endpoint
- **THEN** its route is `vertex`

#### Scenario: Failed before routing
- **WHEN** a call has no provider and its model name is the alias `gemini/dms-vertex`
- **THEN** its route is empty

### Requirement: Usage reported by route
The dashboard SHALL show calls, tokens and cost per agent and route for the selected date range and agent filter, state that only traffic through the Gateway is counted, and show rows without a route as unknown.

#### Scenario: Agent used both routes
- **WHEN** an agent made calls through Vertex and AI Studio in the range
- **THEN** it has one line per route, and their sum equals its Gateway total
