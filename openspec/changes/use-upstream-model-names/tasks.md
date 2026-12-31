## 1. Measure before changing

- [ ] 1.1 List, per agent, the names it sends today and the routes and key model lists that serve them; include how an `openrouter/` name appears on the dashboard

## 2. Connections tab

- [x] 2.1 Derive the route name from the upstream; keep reading stored entries with another name; test both
- [x] 2.2 Remove the name box from the new-agent form and add-routes mode; update the browser check
- [x] 2.3 Warn before a stored name is removed, and keep it recoverable from the applied profile; update the browser check
- [ ] 2.4 Fix route shadowing (decide where, see design.md), with tests for the three scenarios in the naming spec
- [ ] 2.5 Run the fixed Gateway on the server before merging or applying profiles that name exact models

## 3. Move agents

- [ ] 3.1 Add the missing `<provider>/*` routes and widen restricted keys
- [ ] 3.2 DMS: offer upstream names only and default to one (DMS repository)
- [ ] 3.3 CRM and DMS TAP: send upstream names (their repositories)

## 4. Retire aliases

- [ ] 4.1 Confirm from the Gateway ledger that no alias was requested during the observation period
- [ ] 4.2 Remove the alias routes and update the four reference documents
