# Tasks

## 1. Configuration

- [x] 1.1 Validate an `add_routes` profile and the overlap rule; verify with cases for equal name, wildcard cover, untagged route and a legal new name
- [x] 1.2 Render added routes beside unmanaged ones with the same tag; verify that every unmanaged route is byte-identical and that removing all added routes restores the previous list

## 2. Store and worker

- [x] 2.1 Save, preview and apply the mode without registry changes; verify with a worker case on a legacy agent
- [x] 2.2 Exempt the mode in `guard_legacy`; verify that rebuild is allowed with only such profiles and still refused with a full profile
- [x] 2.3 List an agent's routes and keys, and add a name to a key after confirmation; verify that metadata is unchanged and no key value is returned
- [x] 2.4 Verify every added name with a supplied key; verify with a case where one name is not allowed

## 3. Screen and documentation

- [x] 3.1 Add the mode to the tab: agent list, read-only routes, added routes, key status; verify in `tests/gateway-connections/browser_check.py`
- [ ] 3.2 Document it in `docs/reference/gateway-connection-management.md`; verify by following it on a local stack

## 4. End to end

- [ ] 4.1 On a local stack, add a Vertex route to `dms-feedback`, call old and new names with the existing key, and verify one agent with two provider routes on the dashboard
