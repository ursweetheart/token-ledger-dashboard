"""Pure validation/rendering for managed Gateway connections. No side effects."""
from copy import deepcopy
from datetime import date
import hashlib
import json
import math
import re

import yaml
from db.gateway_registry import parse_config

FIELDS = {'code', 'name', 'user_mode', 'reporting_start_date', 'active', 'secret_ref',
          'models', 'budget', 'quota_response_mode'}
CODE = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*\Z')
REF = re.compile(r'[A-Z][A-Z0-9_]{1,95}\Z')
MODEL_NAME = re.compile(r'[A-Za-z0-9_./:-]+\Z')
# Absent `auth_type` means API key, so profiles stored before Vertex support stay unchanged.
VERTEX_FIELDS = {'auth_type', 'vertex_project', 'vertex_location'}
AUTH_PREFIX = {'vertex_express': 'gemini', 'vertex_sa': 'vertex_ai'}
VERTEX_EXPRESS_BASE = 'https://aiplatform.googleapis.com/v1/publishers/google'
VERTEX_KEY_MOUNT = '/app/vertex-keys'
# A model entry with any of these carries its own credential instead of the profile's.
ENTRY_CREDENTIAL = VERTEX_FIELDS | {'secret_ref'}
# Both end up inside a Google URL: no dots or slashes.
VERTEX_ID = re.compile(r'[a-z0-9-]{1,63}\Z')
# `GET /api/gateway-connections/catalog` shares the shape of `GET /{code}`.
RESERVED_CODES = {'catalog'}


ADD_ROUTES = 'add_routes'


def adds_routes(p):
    """A profile that only adds routes to an agent the tab does not own."""
    return p.get('mode') == ADD_ROUTES


def covers(pattern, name):
    return name.startswith(pattern[:-1]) if pattern.endswith('*') else pattern == name


class Conflict(ValueError):
    pass


class CatalogUnavailable(RuntimeError):
    pass


def is_wildcard(model):
    return model['upstream'].endswith('/*')


def routable_catalog(cost_map, providers):
    """Chat models LiteLLM can route, keyed by routing prefix.

    `litellm_provider` is not a routing prefix (e.g. `vertex_ai-language-models`),
    so the provider comes from the name and must appear in `/public/providers`.
    """
    if not isinstance(cost_map, dict) or not isinstance(providers, list):
        raise ValueError('Gateway catalog has an unexpected shape')
    allowed = {p for p in providers if isinstance(p, str)}
    models = {}
    for key, entry in cost_map.items():
        if not isinstance(entry, dict) or entry.get('mode') != 'chat':
            continue
        name = key if '/' in key else f"{entry.get('litellm_provider')}/{key}"
        provider = name.split('/', 1)[0]
        # Names the form cannot save (e.g. `@` in Vertex versions) are not suggested.
        if provider in allowed and MODEL_NAME.fullmatch(name):
            models.setdefault(provider, set()).add(name)
    return {'providers': sorted(models), 'models': {p: sorted(n) for p, n in sorted(models.items())}}


def concrete_alias(p):
    return next((m['alias'] for m in p['models'] if not is_wildcard(m)), None)


def credential(p, model):
    """(auth_type, secret_ref, vertex_project, vertex_location) that serves a model entry."""
    source = model if ENTRY_CREDENTIAL & set(model) else p
    return (source.get('auth_type', 'api_key'), source.get('secret_ref'),
            source.get('vertex_project'), source.get('vertex_location'))


def verification_plan(p, requested, catalog):
    """One (model to call, alias of the route expected to serve it) per distinct credential.

    `requested` holds comma-separated concrete models for wildcard-only credentials.
    """
    wanted = [w.strip() for w in (requested or '').split(',') if w.strip()]
    groups = {}
    for m in p['models']:
        groups.setdefault(credential(p, m), []).append(m)
    plan = []
    for models in groups.values():
        only = {**p, 'models': models}
        match = next((w for w in wanted if w.split('/', 1)[0] in
                      {m['upstream'].split('/', 1)[0] for m in models}), None)
        plan.append(verification_model(only, match, None if concrete_alias(only) else catalog()))
    return plan


def verification_model(p, requested, catalog):
    """(model to call, alias of the route expected to serve it).

    Verification must name a real model; a wildcard pattern is not callable.
    """
    alias = concrete_alias(p)
    if alias:
        return alias, alias
    routes = {m['upstream'].split('/', 1)[0]: m['alias'] for m in p['models']}
    if not isinstance(requested, str) or not requested:
        raise ValueError('test_model: choose a concrete model for a wildcard-only profile')
    provider = requested.split('/', 1)[0]
    if provider not in routes or requested not in catalog['models'].get(provider, []):
        raise ValueError('test_model: must be a catalog model under one of the profile wildcard providers')
    return requested, routes[provider]


def digest(value):
    raw = value if isinstance(value, bytes) else json.dumps(value, sort_keys=True, default=str).encode()
    return hashlib.sha256(raw).hexdigest()


def deployment_env_digest(content):
    """Dashboard login rotation does not change the deployed Gateway routes."""
    excluded = {'DASHBOARD_KEY', 'CONNECTION_ADMIN_KEY'}
    lines = []
    for line in content.decode('utf-8-sig').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        name = line.partition('=')[0].strip()
        if name not in excluded:
            lines.append(line)
    return digest(lines)


def load_yaml(text):
    class UniqueLoader(yaml.SafeLoader):
        pass
    def mapping(loader, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            key = loader.construct_object(key_node, deep=deep)
            if key in result:
                raise ValueError('Duplicate YAML key')
            result[key] = loader.construct_object(value_node, deep=deep)
        return result
    UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)
    return yaml.load(text, Loader=UniqueLoader)


def registry_row(profile):
    return {k: profile[k] for k in ('code', 'name', 'user_mode', 'reporting_start_date', 'active')}


def validate_budget(value):
    if not isinstance(value, dict) or set(value) - {'mode', 'usd'}:
        raise ValueError('budget: choose finite or unlimited explicitly')
    if value.get('mode') == 'unlimited' and set(value) == {'mode'}:
        return {'mode': 'unlimited'}
    amount = value.get('usd')
    if (value.get('mode') != 'finite' or isinstance(amount, bool) or
            not isinstance(amount, (int, float)) or not math.isfinite(amount) or amount < 0):
        raise ValueError('budget.usd: must be finite and nonnegative')
    return {'mode': 'finite', 'usd': float(amount)}


def check_credential(target, label=''):
    """Validate and normalise the authentication fields of a profile or a model entry."""
    auth = target.get('auth_type', 'api_key')
    if auth not in ('api_key', *AUTH_PREFIX):
        raise ValueError(f'{label}auth_type: choose api_key, vertex_express or vertex_sa')
    if auth == 'api_key':
        target.pop('auth_type', None)
    if auth == 'vertex_sa':
        target['vertex_location'] = target.get('vertex_location') or 'global'
        for field in ('vertex_project', 'vertex_location'):
            if not isinstance(target.get(field), str) or not VERTEX_ID.fullmatch(target[field]):
                raise ValueError(f'{label}{field}: lowercase letters, digits and hyphens only')
    elif 'vertex_project' in target or 'vertex_location' in target:
        raise ValueError(f'{label}vertex_project/vertex_location: only for vertex_sa')
    if not isinstance(target.get('secret_ref'), str) or not REF.fullmatch(target['secret_ref']):
        raise ValueError(f'{label}secret_ref: invalid opaque reference')


def added_plan(p, requested, catalog):
    """(model to call, alias) for every added route; wildcards need a concrete `requested` model."""
    wanted = [w.strip() for w in (requested or '').split(',') if w.strip()]
    plan = []
    for m in p['models']:
        match = next((w for w in wanted if w.split('/', 1)[0] == m['upstream'].split('/', 1)[0]), None)
        plan.append(verification_model({**p, 'models': [m]}, match,
                                       catalog() if is_wildcard(m) else None))
    return plan


def validate_models(p, models):
    aliases = set()
    for model in models:
        if (not isinstance(model, dict) or 'upstream' not in model
                or set(model) - {'alias', 'upstream'} - ENTRY_CREDENTIAL):
            raise ValueError('models: each entry requires upstream')
        # The route is named after its model; only a profile saved earlier carries another name.
        model.setdefault('alias', model['upstream'])
        for field in ('alias', 'upstream'):
            text = model[field]
            if (not isinstance(text, str) or not text or len(text) > 200 or
                    not MODEL_NAME.fullmatch(text.replace('*', ''))):
                raise ValueError(f'models.{field}: model name required')
        provider, _, rest = model['upstream'].partition('/')
        if not provider or not rest or '*' in provider or ('*' in rest and rest != '*'):
            raise ValueError('models.upstream: use <provider>/<model> or <provider>/*')
        if ENTRY_CREDENTIAL & set(model):
            check_credential(model, f'models ({model["alias"]}) ')
        auth = credential(p, model)[0]
        if auth in AUTH_PREFIX and provider != AUTH_PREFIX[auth]:
            raise ValueError(f'models.upstream ({model["alias"]}): {auth} needs {AUTH_PREFIX[auth]}/ models')
        if auth == 'api_key' and provider == 'vertex_ai':
            raise ValueError(f'models.upstream ({model["alias"]}): vertex_ai/ needs the vertex_sa authentication type')
        # How LiteLLM maps `*` between two different patterns is unmeasured on the pinned image.
        if ('*' in model['alias'] or rest == '*') and model['alias'] != model['upstream']:
            raise ValueError('models.alias: a provider wildcard alias must equal its upstream')
        if model['alias'] in aliases:
            raise ValueError('models.alias: duplicate')
        aliases.add(model['alias'])


def check_new_names(p, stored):
    """An agent calls a model by its upstream name. Another name survives only if this exact
    entry was saved before; `stored` is the previous draft and applied profile."""
    kept = {(m['alias'], m['upstream']) for s in stored if s for m in s['models']}
    for model in p['models']:
        if model['alias'] != model['upstream'] and (model['alias'], model['upstream']) not in kept:
            raise ValueError(f'models.alias: "{model["alias"]}" is not the model name; '
                             f'the agent calls "{model["upstream"]}"')


def validate_added_routes(value):
    if set(value) != {'code', 'mode', 'models'}:
        raise ValueError('profile: missing or unknown fields')
    p = deepcopy(value)
    if not isinstance(p['code'], str) or not CODE.fullmatch(p['code']) or p['code'] in RESERVED_CODES:
        raise ValueError('code: choose an existing agent')
    models = p['models']
    # Empty is how the last added route is removed.
    if not isinstance(models, list) or len(models) > 20:
        raise ValueError('models: at most 20 added routes')
    if any(not isinstance(m, dict) or 'secret_ref' not in m for m in models):
        raise ValueError('models: each added route needs its own credential')
    validate_models({}, models)
    return p


def validate_profile(value):
    if isinstance(value, dict) and adds_routes(value):
        return validate_added_routes(value)
    if isinstance(value, dict):  # profiles saved while routes still had rate limits
        value = {k: v for k, v in value.items() if k not in ('rpm', 'tpm')}
    if not isinstance(value, dict) or set(value) - FIELDS - VERTEX_FIELDS or FIELDS - set(value):
        raise ValueError('profile: missing or unknown fields')
    p = deepcopy(value)
    check_credential(p)
    row = registry_row(p)
    parse_config(yaml.safe_dump({'version': 1, 'agents': [row]}))
    if p['code'] in RESERVED_CODES:
        raise ValueError(f'code: "{p["code"]}" is reserved')
    p['name'] = p['name'].strip()
    p['reporting_start_date'] = date.fromisoformat(str(p['reporting_start_date'])).isoformat()
    if p['quota_response_mode'] not in ('chat', 'batch'):
        raise ValueError('quota_response_mode: choose chat or batch')
    models = p['models']
    if not isinstance(models, list) or not models or len(models) > 20:
        raise ValueError('models: choose 1 to 20 explicit routes')
    validate_models(p, models)
    p['budget'] = validate_budget(p['budget'])
    return p


def route_id(code, alias):
    return 'connection-' + digest({'code': code, 'alias': alias})[:24]


def render_routes(original, profiles, ownership):
    """Only replace manifest-owned route IDs; preserve other configuration."""
    candidate = deepcopy(original)
    if candidate.get('router_settings', {}).get('enable_tag_filtering') is not True:
        raise ValueError('router_settings.enable_tag_filtering must be true')
    owned_ids = set(ownership)
    routes = candidate.get('model_list', [])
    actual_ids = [(r.get('model_info') or {}).get('id') for r in routes]
    if any(actual_ids.count(rid) > 1 for rid in owned_ids):
        raise Conflict('Duplicate owned route IDs')
    unmanaged = [r for r in routes if (r.get('model_info') or {}).get('id') not in owned_ids]
    managed_codes = {p['code'] for p in profiles if not adds_routes(p)}
    aliases = candidate.get('router_settings', {}).get('model_group_alias', {}) or {}
    for p in profiles:
        for model in p['models']:
            alias = model['alias']
            if alias in aliases and aliases[alias] != alias:
                raise Conflict('Model alias is redirected by unmanaged router configuration')
    for r in unmanaged:
        tags = (r.get('litellm_params') or {}).get('tags', [])
        if any(tag in managed_codes for tag in tags):
            raise Conflict('An unmanaged route already owns this agent tag; reconcile explicitly')
    # LiteLLM may spread one name over both routes, so an added name must not touch any the agent reaches.
    for p in filter(adds_routes, profiles):
        for r in unmanaged:
            tags = (r.get('litellm_params') or {}).get('tags') or []
            name = str(r.get('model_name'))
            for model in p['models']:
                if (not tags or p['code'] in tags) and (covers(name, model['alias']) or covers(model['alias'], name)):
                    raise Conflict(f'models.alias: "{model["alias"]}" overlaps the existing route "{name}"')
    new_ids = []
    for p in profiles:
        for model in p['models']:
            rid = route_id(p['code'], model['alias'])
            if rid in actual_ids and rid not in owned_ids:
                raise Conflict('Managed route ID collides with unmanaged configuration')
            auth, secret_ref, project, location = credential(p, model)
            if auth == 'vertex_sa':
                params = {'model': model['upstream'], 'vertex_project': project,
                          'vertex_location': location,
                          'vertex_credentials': f"{VERTEX_KEY_MOUNT}/{secret_ref}.json"}
            else:
                params = {'model': model['upstream'], 'api_key': 'os.environ/' + secret_ref}
                if auth == 'vertex_express':
                    params['api_base'] = VERTEX_EXPRESS_BASE
            params['tags'] = [p['code']]
            unmanaged.append({'model_name': model['alias'], 'litellm_params': params,
                              'model_info': {'id': rid}})
            new_ids.append(rid)
    # shortcut: LiteLLM picks an exact name before any wildcard and only then filters by tag, so one
    # agent's `gemini/x` takes `gemini/x` from agents behind their own `gemini/*`. Hand edits of the
    # file are not covered. Remove this once the Gateway router chooses among the caller's routes.
    owners = {}
    for r in unmanaged:
        owners.setdefault(r['model_name'], set()).update((r.get('litellm_params') or {}).get('tags') or [])
    ours = {m['alias'] for p in profiles for m in p['models']}
    for name in owners:
        for wild in owners:
            if ('*' not in name and wild.endswith('/*') and covers(wild, name) and {name, wild} & ours
                    and owners[wild] - owners[name]):
                cut = ', '.join(sorted(owners[wild] - owners[name]))
                raise Conflict(f'models.upstream: route "{name}" would cut off {cut}, who reach that model '
                               f'through "{wild}"; use "{wild}" instead of "{name}"')
    candidate['model_list'] = unmanaged
    return candidate, new_ids


def render_registry(original, profiles):
    # Parse strictly before merging: duplicate keys and schema mistakes are errors.
    rows = parse_config(yaml.safe_dump(original))
    by_code = {row['code']: {**row, 'reporting_start_date': row['reporting_start_date'].isoformat()}
               for row in rows}
    by_code.update({p['code']: registry_row(p) for p in profiles if not adds_routes(p)})
    return {'version': 1, 'agents': [by_code[code] for code in sorted(by_code)]}


def quota_metadata(existing, budget, actor, timestamp):
    """LiteLLM replaces metadata: retain routing tags and unrelated fields."""
    metadata = deepcopy(existing or {})
    before = metadata.get('quota_usd')
    budget = validate_budget(budget)
    if budget['mode'] == 'unlimited':
        metadata.pop('quota_usd', None)
    else:
        metadata['quota_usd'] = budget['usd']
    previous_log = metadata.get('quota_log', [])
    if not isinstance(previous_log,list):
        raise Conflict('Existing quota audit log is malformed; repair explicitly')
    metadata['quota_log'] = [*previous_log, {
        'at': timestamp, 'by': actor, 'from': before, 'to': metadata.get('quota_usd')}]
    return metadata


def integration_template(p, endpoint, network, context):
    identity = 'svc.' + p['code'] if p['user_mode'] == 'single' else '<stable-login-from-agent-server>'
    endpoint = endpoint.rstrip('/').removesuffix('/v1') + '/v1'
    lines = [f'GATEWAY_BASE_URL={endpoint}', 'GATEWAY_API_KEY=<virtual-key>',
             f'GATEWAY_MODEL={concrete_alias(p) or "<provider>/<model>"}', f'X-User: {identity}', '',
             'Apply these values in the agent server; keep the existing fallback.',
             'Avoid retries at both layers. Recreate the agent container after env changes.',
             'Generated instructions do not change the deployed application.']
    if context == 'docker':
        lines += ['', yaml.safe_dump({'services': {'app': {'networks': ['default', 'gateway']}},
                   'networks': {'gateway': {'external': True, 'name': network}}}, sort_keys=False)]
    return '\n'.join(lines)
