# Design

## Context

LiteLLM requires a public `model_name` per route but does not require it to differ from the upstream model. Wildcard routes (`gemini/*`) already let some agents send upstream names. The ledger already records the upstream name for successful calls, so reports do not depend on aliases, and the dashboard groups `vertex_ai/x` and `gemini/x` as model `x` with the path in `provider_route`.

## Goals / Non-Goals

**Goals:** one naming rule for every provider; no name to invent; no agent broken during the move.

**Non-Goals:** choosing or rewriting models in the Gateway; automatic failover; a way to tell two credentials of one provider prefix apart; budget handling for models without a price (accepted: the team checks a model, including its price, before choosing it).

## Decisions

- **Route name = upstream name**, derived by the server, so the rule holds for every provider without a list of providers in code.
- **Wildcard per provider per agent**, not `*`: a bare `*` cannot say which credential or provider to use.
- **Keep the provider prefix** in what agents send. It selects the path.
- **Accept old names on read** instead of migrating stored profiles.
- **Remove aliases last**, one by one, using the Gateway ledger's requested-model column as evidence. Alternative: `model_group_alias` from old to new, rejected because it has already hidden a real route once.

## Risks / Trade-offs

- [A key restricted to alias names rejects the new name] → widen the key before the agent switches.
- [A retired model now fails in each agent] → accepted: agents own model choice.
- [OpenRouter names keep a second segment (`openrouter/google/...`), so the dashboard may show them as separate models] → check during task 1.1.

## Migration Plan

Add missing wildcard routes → widen restricted keys → switch agents one at a time → observe → remove alias routes → update documents. Rollback: agents return to the old name while the alias route still exists.
