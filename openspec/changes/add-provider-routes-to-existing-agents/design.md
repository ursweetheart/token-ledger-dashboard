# Design

## Context

`connection_store.save` rejects a code that exists in `dim_agent` without a registry row. `render_routes` rejects any unmanaged route carrying a managed tag. `guard_legacy` refuses `rebuild_db.py` and `load_org.py` as soon as one connection profile exists, and data here is still loaded by hand.

## Goals / Non-Goals

**Goals:** add provider paths to a live agent with no change to what it already does.

**Non-Goals:** see proposal.md - Impact.

## Decisions

- **The agent chooses the model.** The tab asks for the model only and uses it as the route name; a route saved with another name keeps its name box.
- **Same profile table, `mode: add_routes` in the stored draft.** Reuses revisions, preview, apply, recovery and audit with no migration. A separate table was rejected: operations are keyed on the profile.
- **Such a profile holds only** `code` and model entries (each with its own credential). No rate limits: see `remove-gateway-rate-limits`. Name comes from `dim_agent`. No registry row, no budget: spend is capped per virtual key, so an added route counts into whatever cap the calling key already has.
- **`guard_legacy` ignores `add_routes` profiles.** They create no identity or agent row, so a bulk load cannot damage them.
- **Tag conflict is allowed only for this mode**, and only manifest-owned route IDs are ever replaced.
- **A new name must not overlap an existing one** of the same tag or of an untagged route: neither equal to it nor matched by its wildcard. Otherwise LiteLLM may spread one name over both paths. So `dms-vertex` is accepted and `gemini/dms-vertex` is refused beside `gemini/*`.
- **Keys are not issued or revoked here.** Adding a name to an existing key is a separate confirmed action that updates its model list only, leaving metadata as it is.

## Risks / Trade-offs

- [Applying recreates the Gateway while the agent is live] → the preview says so; the existing rollback applies.
- [The route file in the repository changes] → the preview names the file, so it is not pushed by accident.
- [Removing an added route breaks an agent still sending that name] → removal warns and names it.
- [The overlap rule is stricter than LiteLLM may need] → relax only after measuring precedence on the pinned image.

## Migration Plan

No schema change. Rollback: remove the added routes through the tab, then revert the code; an older worker does not understand an `add_routes` profile.
