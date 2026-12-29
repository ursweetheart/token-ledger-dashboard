# Spec Delta

## Purpose

Keeps the running Gateway's model catalog and price list current without restarting it.

## ADDED Requirements

### Requirement: Daily reload on every instance
An operator command SHALL schedule the Gateway to reload its model and price list every 24 hours. The schedule SHALL survive restarts and apply to every Gateway instance.

#### Scenario: New model published
- **WHEN** a model is added upstream while the Gateway keeps running
- **THEN** within one interval the connection form offers it and calls to it are priced, on both instances

#### Scenario: Fetch fails
- **WHEN** the price source cannot be reached
- **THEN** the Gateway keeps the list it already has

#### Scenario: Command repeated
- **WHEN** the operator runs the command again
- **THEN** there is still a single 24-hour schedule
