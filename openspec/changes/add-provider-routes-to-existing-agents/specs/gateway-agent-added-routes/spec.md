# Spec Delta

## Purpose

Lets an admin give a running agent an additional provider path from the connections tab while the routes that already serve it stay untouched.

## ADDED Requirements

### Requirement: Choose an existing agent and see its routes
The tab SHALL list agents it does not own by display name and, for the chosen one, SHALL show each route carrying its tag with name, upstream model and provider path. Those routes MUST be read-only and no credential value may be shown.

#### Scenario: DMS is chosen
- **WHEN** the admin chooses the agent with code `dms-feedback`
- **THEN** its current routes are listed and none of them can be edited or removed

### Requirement: Add routes under the agent's tag
An added route SHALL have its own authentication type and credential and SHALL carry exactly the agent's tag. Applying MUST leave every other route unchanged.

#### Scenario: Vertex beside AI Studio
- **WHEN** the admin applies `vertex_ai/*` with a service account file
- **THEN** the agent may call any Vertex model by its own name, the old names behave as before, and both count to the same agent

#### Scenario: No name to invent
- **WHEN** the admin adds a route
- **THEN** the tab asks only for the model, and the agent calls it by that name

#### Scenario: Preview before apply
- **WHEN** the admin previews
- **THEN** only additions, changes and removals of routes added here are shown, with the file that will change

### Requirement: New names must not overlap
A new route name MUST be refused when it equals, or is matched by the wildcard of, a route carrying the same tag or a route without tags.

#### Scenario: Name covered by a wildcard
- **WHEN** the agent has `gemini/*` and the admin enters `gemini/dms-vertex`
- **THEN** the draft is rejected naming the route it overlaps

### Requirement: Edit and remove added routes
The admin SHALL be able to reopen an agent and change or remove routes added here.

#### Scenario: Remove the last added route
- **WHEN** the admin removes it and applies
- **THEN** the route file holds what it held for that agent before any route was added

### Requirement: Existing keys
The tab SHALL show which active keys of the agent may call each added name, without showing key values, and MUST NOT change a key without an explicit confirmation.

#### Scenario: Key limited to certain names
- **WHEN** a key does not allow `dms-vertex` and the admin confirms adding it
- **THEN** that name is added to the key and its tag and other settings are unchanged

### Requirement: No effect on data loading or ownership
Added routes MUST NOT register the agent, change its figures' source, or cause a bulk rebuild or directory load to be refused.

#### Scenario: Rebuild after adding a route
- **WHEN** only added-route profiles exist and `rebuild_db.py` runs
- **THEN** it is not refused because of them

### Requirement: Verify an added route
Verification SHALL send a request with a key the admin supplies to each added name and MUST succeed only when every one is served by its added route.

#### Scenario: Key not allowed
- **WHEN** the supplied key may not call an added name
- **THEN** verification fails and says which name
