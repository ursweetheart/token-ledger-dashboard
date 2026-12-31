# Design

## Context

A profile has one `rpm`/`tpm` pair that `render_routes` copies onto each of its routes; hand-written routes carry their own lines. The router uses `usage-based-routing-v2`.

## Goals / Non-Goals

**Goals:** no rate limit set anywhere by this project.

**Non-Goals:** budgets and `quota_hook`, provider-side quota, benchmark configuration.

## Decisions

- **Accept and discard old `rpm`/`tpm` values** in `validate_profile`, so stored drafts and applied profiles need no database migration. Rejecting them would make saved profiles unreadable.
- **Keep the routing strategy unless measurement says otherwise.** Check on a local stack that two deployments under one name both receive traffic without limits; if they do not, change to `simple-shuffle`.
- **Remove the lines from hand-written routes by hand**, without reformatting the file.

## Risks / Trade-offs

- [A looping agent is no longer slowed] → the key budget stops it; a key without a budget is bounded only by provider quota. Check which active keys have none before rolling out.
- [The provider's 429 now reaches agents unfiltered] → existing retries and cooldown apply.
- [A route file with UI-owned routes reports drift if edited by hand] → edit only hand-written routes; UI-owned ones lose the lines on their next apply.

## Migration Plan

Deploy code, then the route file, then recreate the Gateway instances one at a time. Rollback: revert the commit and recreate.
