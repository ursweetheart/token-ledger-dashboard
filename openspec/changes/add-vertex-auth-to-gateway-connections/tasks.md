# Tasks

## 1. Prove the Gateway paths (needs a real express key and service account file from the user)

- [x] 1.1 With the key file kept outside the repo, hand-configure one `vertex_ai/` route on a local Gateway and verify one call returns 200; record the container user and file mode needed. Result 2026-12-29: `vertex_ai/gemini-3.5-flash-lite`, location `global`, HTTP 200, logged cost $0.000004. The container runs as uid 0, so it can read the key file whatever its mode. `gemini-2.5-flash` returned 404 (not available to this project) with the same key.
- [ ] 1.2 Make one express call through `gemini/` with the fixed `api_base`; record the logged cost against the Vertex price. Stop and revise the design if 1.1 or 1.2 fails

## 2. Profile and route rendering

- [x] 2.1 Accept the optional `auth_type`, `vertex_project`, `vertex_location` fields and render express and service account routes; verify in `tests/connection_config_cases.py`, including an old profile rendering unchanged
- [x] 2.2 Reject mismatched model prefix, mismatched secret kind and invalid project or location; verify each rejection in the same file

## 3. Key file upload and rollout

- [x] 3.1 Add the `vertex-secret` worker action and `POST /secrets/vertex` with the validation and rewrite in design 5; test oversize, `external_account`, wrong `token_uri`, and that errors and audit rows hold no file content
- [x] 3.2 Add the read-only mount to the override and compare each instance's file digest in rollout; verify failure restores the previous configuration in `tests/connection_rollout_cases.py`
- [x] 3.3 Document the upload, rotation and key folder in `docs/reference/gateway-connection-management.md`

## 4. Connection form

- [x] 4.1 Add the three-way choice, per-type inputs and clearing on switch; verify by browser that an existing profile previews with no change
- [x] 4.2 Add drag-and-drop and file picker with keyboard access, identity summary and the plain-HTTP refusal; verify by browser with a valid and an invalid file
- [x] 4.3 Update `docs/reference/huong-dan-ket-noi-agent-bang-ui.md` section 8 and verify it matches the form

## 5. Price refresh

- [x] 5.1 Add the worker CLI command that schedules the 24-hour reload; test the request it sends and document it
- [x] 5.2 On a local Gateway with two instances, verify both report the schedule and reload (with `store_model_in_db: false`). Result 2026-12-29, interval 1 h: each instance fetched the price map again one hour after its own last load (09:24:41 and 09:26:08 UTC). An instance that already holds fresh data does not fetch at scheduling time.

## 6. Integration

- [ ] 6.1 For one express and one service account agent: preview, apply, issue key, verify, and confirm model name and cost appear correctly in the dashboard
- [x] 6.2 Run all tests and update `EXPECTED_PY` / `EXPECTED_JS` in `.github/workflows/ci.yml` to the new counts
