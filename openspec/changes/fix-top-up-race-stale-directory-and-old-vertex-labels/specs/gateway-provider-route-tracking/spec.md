## ADDED Requirements

### Requirement: Older calls take their route from the Gateway ledger
After the route column is added, a full reload of the Gateway ledger SHALL set the route of every call the ledger still holds from the endpoint it recorded, replacing the label the migration derived from the model name. Row count, tokens and cost MUST NOT change.

#### Scenario: Vertex express call made before the migration
- **WHEN** an old successful call used `gemini/gemini-2.5-flash` on the Vertex endpoint and a full reload runs after the migration
- **THEN** its route changes from `ai_studio` to `vertex`
