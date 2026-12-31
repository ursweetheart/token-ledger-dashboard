## ADDED Requirements

### Requirement: Agents call models by upstream name
The Gateway SHALL accept from an agent the name `<provider>/<model>` for every provider configured for that agent, and SHALL call exactly that model on that provider. Using a model of an already configured provider MUST NOT require a configuration change.

#### Scenario: New model of a configured provider
- **WHEN** an agent with an `anthropic/*` route sends `anthropic/<a model never named in the configuration>`
- **THEN** the request reaches Anthropic with that model, under the agent's tag

#### Scenario: Provider not configured for the agent
- **WHEN** the same agent sends `openai/<model>` and has no OpenAI route
- **THEN** the request is refused and no provider is called

### Requirement: One name, one path
An agent MUST NOT have two routes that can serve the same name. Two credentials that share a provider prefix (such as Vertex express and AI Studio, both `gemini/`) MUST NOT both be configured for one agent under that prefix.

#### Scenario: Second credential for the same prefix
- **WHEN** an admin adds a Vertex express `gemini/*` route to an agent that already has an AI Studio `gemini/*` route
- **THEN** the change is refused with the name of the route it overlaps

### Requirement: One agent's route never takes a model away from another agent
Which route serves a request SHALL be chosen among the routes of the calling agent. A route belonging only to other agents, whether an exact name or a narrower wildcard, MUST NOT make the Gateway refuse a model the calling agent's own wildcard route covers.

#### Scenario: Another agent configures one exact model
- **WHEN** agent A has a route `gemini/gemini-2.5-flash` and agent B has only `gemini/*`
- **THEN** B can still call `gemini/gemini-2.5-flash`, with B's own credential

#### Scenario: Narrower wildcard of another agent
- **WHEN** agent A has `gemini/*` and agent B has only `*`
- **THEN** B can still call `gemini/<model>`

#### Scenario: Model the agent has no route for
- **WHEN** an agent has a route for one exact model only
- **THEN** other models are still refused for that agent

### Requirement: Alias names are retired only when unused
An existing alias route SHALL stay until the Gateway records no request for that name from any agent over an agreed observation period.

#### Scenario: An agent still sends the alias
- **WHEN** the Gateway ledger shows a request for `gemini-flash-lite` within the observation period
- **THEN** that alias route is not removed
