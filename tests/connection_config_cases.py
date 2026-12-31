"""Opt-in dependency-backed behavioral tests for connection rendering and budgets."""
import copy
import re
import unittest
import pytest
from backend.connection_config import (check_new_names, validate_profile, render_routes, render_registry,
    quota_metadata, integration_template, Conflict, load_yaml, deployment_env_digest,
    routable_catalog, verification_model, verification_plan, route_id)


def profile(code='support-helper'):
    return {'code':code,'name':'Support','user_mode':'single','reporting_start_date':'2026-09-26',
            'active':True,'secret_ref':'KEY_MANAGED_TEST','models':[{'alias':'test','upstream':'gemini/test'}],
            'budget':{'mode':'finite','usd':10},'quota_response_mode':'batch'}


class ConfigTests(unittest.TestCase):
    def test_reject_invalid_fields(self):
        for name,value in [('secret_ref','../../file'),
                           ('quota_response_mode','single'),('budget',{'mode':'finite','usd':float('nan')})]:
            with self.subTest(name=name):
                p=profile(); p[name]=value
                with self.assertRaises(ValueError): validate_profile(p)
        p=profile(); p['models'][0]['alias']='*'
        with self.assertRaises(ValueError): validate_profile(p)

    def test_rate_limits_are_accepted_from_old_profiles_and_never_rendered(self):
        for old in ({}, {'rpm':2000,'tpm':None}):
            with self.subTest(old=old):
                p=validate_profile({**profile(),**old})
                self.assertFalse({'rpm','tpm'} & set(p))
                result,_=render_routes({'model_list':[],'router_settings':{'enable_tag_filtering':True}},[p],[])
                self.assertFalse({'rpm','tpm'} & set(result['model_list'][0]['litellm_params']))

    def test_zero_and_unlimited_are_distinct(self):
        p=profile(); p['budget']['usd']=0
        self.assertEqual(validate_profile(p)['budget']['usd'],0)
        p['budget']={'mode':'unlimited'}
        self.assertEqual(validate_profile(p)['budget'],{'mode':'unlimited'})

    def test_unmanaged_configuration_preserved(self):
        original={'model_list':[{'model_name':'legacy','litellm_params':{'model':'gemini/legacy','tags':['legacy']}}],
                  'router_settings':{'enable_tag_filtering':True,'num_retries':0},
                  'general_settings':{'master_key':'os.environ/LITELLM_MASTER_KEY'}}
        untouched=copy.deepcopy(original)
        result,ids=render_routes(original,[profile()],[])
        self.assertEqual(original,untouched)
        self.assertEqual(result['model_list'][0],original['model_list'][0])
        self.assertEqual(result['general_settings'],original['general_settings'])
        rerender,newids=render_routes(result,[profile()],ids)
        self.assertEqual(rerender,result); self.assertEqual(ids,newids)

    def test_unmanaged_tag_takeover_blocked(self):
        original={'model_list':[{'model_name':'legacy','litellm_params':{'tags':['support-helper']}}],
                  'router_settings':{'enable_tag_filtering':True}}
        with self.assertRaises(Conflict): render_routes(original,[profile()],[])

    def test_registry_retains_other_agents(self):
        old=profile('other'); oldrow={k:old[k] for k in ['code','name','user_mode','reporting_start_date','active']}
        result=render_registry({'version':1,'agents':[oldrow]},[profile()])
        self.assertEqual({r['code'] for r in result['agents']},{'other','support-helper'})

    def test_unlimited_keeps_tags_and_audit(self):
        old={'tags':['support-helper'],'quota_usd':50,'other':'preserve'}
        result=quota_metadata(old,{'mode':'unlimited'},'admin','now')
        self.assertNotIn('quota_usd',result)
        self.assertEqual(result['tags'],old['tags']); self.assertEqual(result['other'],'preserve')
        self.assertEqual(old['quota_usd'],50)
        self.assertEqual(result['quota_log'][0]['from'],50)

    def test_template_two_networks_no_key(self):
        template=integration_template(profile(),'http://gateway-lb:4000','shared-network','docker')
        self.assertIn('- default',template); self.assertIn('- gateway',template)
        self.assertIn('svc.support-helper',template); self.assertIn('<virtual-key>',template)
        self.assertNotIn('KEY_MANAGED_TEST',template)

    def test_template_accepts_base_or_versioned_endpoint(self):
        for endpoint in ('http://gateway-lb:4000', 'http://gateway-lb:4000/',
                         'http://gateway-lb:4000/v1', 'http://gateway-lb:4000/v1/'):
            with self.subTest(endpoint=endpoint):
                text=integration_template(profile(),endpoint,'network','host')
                self.assertEqual(text.splitlines()[0],'GATEWAY_BASE_URL=http://gateway-lb:4000/v1')

    def test_login_rotation_does_not_invalidate_gateway(self):
        old=b'CONNECTION_ADMIN_KEY=old\nDASHBOARD_KEY=old\nKEY_MANAGED_TEST=provider\n'
        new=b'CONNECTION_ADMIN_KEY=new\nDASHBOARD_KEY=new\nKEY_MANAGED_TEST=provider\n'
        self.assertEqual(deployment_env_digest(old),deployment_env_digest(new))
        self.assertNotEqual(deployment_env_digest(old),deployment_env_digest(new.replace(b'provider',b'changed')))
        self.assertNotEqual(deployment_env_digest(old),deployment_env_digest(new+b'LITELLM_MASTER_KEY=changed\n'))

    def test_duplicate_yaml_rejected(self):
        with self.assertRaises(ValueError): load_yaml('version: 1\nversion: 2')


def vertex(auth, **extra):
    provider = {'vertex_express': 'gemini', 'vertex_sa': 'vertex_ai'}[auth]
    p = profile(); p['auth_type'] = auth
    p['models'] = [{'alias': 'test', 'upstream': provider + '/test'}]
    p.update(extra)
    return p


class VertexTests(unittest.TestCase):
    ROUTES = {'model_list': [], 'router_settings': {'enable_tag_filtering': True}}

    def params(self, p):
        return render_routes(self.ROUTES, [validate_profile(p)], [])[0]['model_list'][0]['litellm_params']

    def test_api_key_profile_unchanged(self):
        p = profile()
        self.assertEqual(validate_profile(p), validate_profile({**p, 'auth_type': 'api_key'}))
        self.assertNotIn('auth_type', validate_profile(p))
        self.assertNotIn('api_base', self.params(p))

    def test_express_route_has_fixed_endpoint(self):
        params = self.params(vertex('vertex_express'))
        self.assertEqual(params['api_base'], 'https://aiplatform.googleapis.com/v1/publishers/google')
        self.assertEqual(params['api_key'], 'os.environ/KEY_MANAGED_TEST')

    def test_service_account_route_uses_file(self):
        params = self.params(vertex('vertex_sa', vertex_project='my-project'))
        self.assertNotIn('api_key', params)
        self.assertEqual((params['vertex_project'], params['vertex_location']), ('my-project', 'global'))
        self.assertEqual(params['vertex_credentials'], '/app/vertex-keys/KEY_MANAGED_TEST.json')

    def test_rejections(self):
        wrong = {'alias': 'test', 'upstream': 'gemini/test'}
        cases = [vertex('vertex_sa', vertex_project='p', models=[wrong]),
                 vertex('vertex_express', models=[{'alias': 'test', 'upstream': 'vertex_ai/test'}]),
                 {**profile(), 'models': [{'alias': 'test', 'upstream': 'vertex_ai/test'}]},
                 {**profile(), 'auth_type': 'other'},
                 {**profile(), 'vertex_project': 'p'},
                 {**profile(), 'api_base': 'https://example.com'},
                 vertex('vertex_sa'),
                 vertex('vertex_sa', vertex_project='p', vertex_location='evil.example/x')]
        for case in cases:
            with self.subTest(case=case):
                with self.assertRaises(ValueError): validate_profile(case)


def with_models(*pairs):
    p=profile(); p['models']=[{'alias':a,'upstream':u} for a,u in pairs]
    return p


# Shapes measured from the pinned image's /public/litellm_model_cost_map on 2026-09-28.
COST_MAP={'claude-haiku-4-5':{'litellm_provider':'anthropic','mode':'chat'},
          'gemini/gemini-2.5-flash':{'litellm_provider':'gemini','mode':'chat'},
          'gemini-2.5-flash':{'litellm_provider':'vertex_ai-language-models','mode':'chat'},
          'amazon-nova/nova-micro-v1':{'litellm_provider':'bedrock_converse','mode':'chat'},
          'vertex_ai/claude-3-5-haiku@20241022':{'litellm_provider':'vertex_ai-anthropic_models','mode':'chat'},
          'text-embedding-3-small':{'litellm_provider':'openai','mode':'embedding'},
          'sample_spec':{'mode':'one of: chat, embedding, completion'}}
PROVIDERS=['anthropic','gemini','openai','vertex_ai']


class ProviderTests(unittest.TestCase):
    def test_catalog_uses_routing_prefix_not_provider_label(self):
        c=routable_catalog(COST_MAP,PROVIDERS)
        self.assertEqual(c['providers'],['anthropic','gemini'])
        self.assertEqual(c['models'],{'anthropic':['anthropic/claude-haiku-4-5'],'gemini':['gemini/gemini-2.5-flash']})

    def test_catalog_rejects_unexpected_shape(self):
        for cost_map,providers in [([],PROVIDERS),(COST_MAP,{}),('x',[])]:
            with self.subTest(cost_map=type(cost_map).__name__):
                with self.assertRaises(ValueError): routable_catalog(cost_map,providers)

    def test_any_provider_and_provider_wildcard_saved(self):
        for pairs in [[('anthropic/*','anthropic/*')],[('fast','anthropic/claude-haiku-4-5')],
                      [('gemini/*','gemini/*'),('pro','gemini/gemini-2.5-flash')]]:
            with self.subTest(pairs=pairs):
                validate_profile(with_models(*pairs))

    def test_bad_wildcards_rejected(self):
        for pairs in [[('*','*')],[('x','*')],[('x','gemini/*-flash')],[('foo/*','anthropic/*')],
                      [('any','anthropic/*')],[('*','gemini/test')],[('x','gemini')],[('x','/model')]]:
            with self.subTest(pairs=pairs):
                with self.assertRaises(ValueError): validate_profile(with_models(*pairs))

    def test_catalog_code_reserved(self):
        with self.assertRaises(ValueError): validate_profile(profile('catalog'))

    def test_wildcard_route_rendered_with_one_tag(self):
        p=with_models(('anthropic/*','anthropic/*'))
        result,ids=render_routes({'model_list':[],'router_settings':{'enable_tag_filtering':True}},[p],[])
        route=result['model_list'][0]
        self.assertEqual((route['model_name'],route['litellm_params']['model']),('anthropic/*','anthropic/*'))
        self.assertEqual(route['litellm_params']['tags'],[p['code']])
        self.assertEqual(route['model_info']['id'],route_id(p['code'],'anthropic/*'))

    def test_verification_model_choice(self):
        catalog=routable_catalog(COST_MAP,PROVIDERS)
        self.assertEqual(verification_model(with_models(('anthropic/*','anthropic/*'),('fast','gemini/gemini-2.5-flash')),None,None),('fast','fast'))
        wild=with_models(('anthropic/*','anthropic/*'))
        self.assertEqual(verification_model(wild,'anthropic/claude-haiku-4-5',catalog),('anthropic/claude-haiku-4-5','anthropic/*'))
        for requested in [None,'','gemini/gemini-2.5-flash','anthropic/not-in-catalog']:
            with self.subTest(requested=requested):
                with self.assertRaises(ValueError): verification_model(wild,requested,catalog)

    def test_template_never_shows_wildcard(self):
        text=integration_template(with_models(('anthropic/*','anthropic/*')),'http://gateway-lb:4000','n','host')
        self.assertIn('GATEWAY_MODEL=<provider>/<model>',text); self.assertNotIn('*',text)


def two_route_profile(**entry):
    own = {'auth_type': 'vertex_sa', 'secret_ref': 'VSA_' + 'B' * 16, 'vertex_project': 'demo-project'}
    own.update(entry)
    return {'code': 'two-routes', 'name': 'Two routes', 'user_mode': 'single',
            'reporting_start_date': '2026-12-30', 'active': True, 'secret_ref': 'KEY_MANAGED_' + 'A' * 16,
            'quota_response_mode': 'batch', 'budget': {'mode': 'unlimited'},
            'models': [{'alias': 'studio', 'upstream': 'gemini/gemini-3.5-flash-lite'},
                       {'alias': 'vertex', 'upstream': 'vertex_ai/gemini-3.5-flash-lite', **own}]}


def test_each_entry_is_routed_with_its_own_credential_under_one_tag():
    p = validate_profile(two_route_profile())
    routes, _ = render_routes({'router_settings': {'enable_tag_filtering': True}}, [p], {})
    studio, vertex = [r['litellm_params'] for r in routes['model_list']]
    assert studio['api_key'] == 'os.environ/KEY_MANAGED_' + 'A' * 16 and 'vertex_credentials' not in studio
    assert vertex['vertex_credentials'].endswith('VSA_' + 'B' * 16 + '.json') and 'api_key' not in vertex
    assert studio['tags'] == vertex['tags'] == ['two-routes']
    assert [alias for _, alias in verification_plan(p, None, None)] == ['studio', 'vertex']


def test_entry_prefix_must_match_the_entry_credential():
    profile = two_route_profile()
    profile['models'][1] = {'alias': 'vertex', 'upstream': 'vertex_ai/x', 'secret_ref': 'KEY_MANAGED_' + 'C' * 16}
    with pytest.raises(ValueError, match=r'models.upstream \(vertex\)'):
        validate_profile(profile)


def test_wildcard_only_credentials_each_need_a_test_model():
    profile = two_route_profile()
    profile['models'] = [{'alias': 'gemini/*', 'upstream': 'gemini/*'},
                         {**profile['models'][1], 'alias': 'vertex_ai/*', 'upstream': 'vertex_ai/*'}]
    p = validate_profile(profile)
    catalog = lambda: {'models': {'gemini': ['gemini/a'], 'vertex_ai': ['vertex_ai/b']}}
    with pytest.raises(ValueError, match='test_model'):
        verification_plan(p, 'gemini/a', catalog)
    assert verification_plan(p, 'gemini/a, vertex_ai/b', catalog) == [
        ('gemini/a', 'gemini/*'), ('vertex_ai/b', 'vertex_ai/*')]

class AddedRoutesTests(unittest.TestCase):
    ENTRY = {'alias': 'dms-vertex', 'upstream': 'vertex_ai/m', 'auth_type': 'vertex_sa',
             'secret_ref': 'VSA_' + 'B' * 16, 'vertex_project': 'demo-project'}
    BASE = {'router_settings': {'enable_tag_filtering': True}, 'model_list': [
        {'model_name': 'gemini/*', 'litellm_params': {'model': 'gemini/*', 'tags': ['dms-feedback']}},
        {'model_name': 'shared', 'litellm_params': {'model': 'gemini/s'}},
        {'model_name': 'other', 'litellm_params': {'model': 'gemini/o', 'tags': ['crm']}}]}

    def added(self, **entry):
        return validate_profile({'code': 'dms-feedback', 'mode': 'add_routes', 'models': [{**self.ENTRY, **entry}]})

    def test_each_added_route_needs_its_own_credential(self):
        for models in ([{'alias': 'a', 'upstream': 'gemini/m'}], [{**self.ENTRY, 'upstream': 'gemini/m'}]):
            with self.assertRaises(ValueError):
                validate_profile({'code': 'dms-feedback', 'mode': 'add_routes', 'models': models})

    def test_names_that_touch_a_reachable_route_are_refused(self):
        for alias, upstream, hit in [('gemini/dms-vertex', 'vertex_ai/m', 'gemini/*'),
                                     ('shared', 'vertex_ai/m', 'shared')]:
            with self.subTest(alias=alias):
                with self.assertRaisesRegex(Conflict, 'overlaps.*' + re.escape(hit)):
                    render_routes(self.BASE, [self.added(alias=alias, upstream=upstream)], [])
        render_routes(self.BASE, [self.added(alias='other')], [])  # another agent's name is separated by tag

    def test_add_and_remove_leave_hand_written_routes_alone(self):
        result, owned = render_routes(self.BASE, [self.added()], [])
        self.assertEqual(result['model_list'][:3], self.BASE['model_list'])
        self.assertEqual(result['model_list'][3]['litellm_params']['tags'], ['dms-feedback'])
        removed, _ = render_routes(result, [validate_profile(
            {'code': 'dms-feedback', 'mode': 'add_routes', 'models': []})], owned)
        self.assertEqual(removed['model_list'], self.BASE['model_list'])

    def test_registry_is_not_touched(self):
        registry = {'version': 1, 'agents': []}
        self.assertEqual(render_registry(registry, [self.added()])['agents'], [])



class ShadowingTests(unittest.TestCase):
    def test_an_exact_name_must_not_cut_off_agents_using_the_wildcard(self):
        def live(name):
            return {'router_settings': {'enable_tag_filtering': True}, 'model_list': [
                {'model_name': name, 'litellm_params': {'model': name, 'tags': ['old-agent']}}]}
        def added(upstream):
            p = profile()
            p['models'] = [{'upstream': upstream}]
            return validate_profile(p)
        with self.assertRaisesRegex(Conflict, 'old-agent'):
            render_routes(live('gemini/*'), [added('gemini/test')], [])
        for allowed in ('gemini/*', 'anthropic/test'):
            render_routes(live('gemini/*'), [added(allowed)], [])
        # The other way round: the exact name is there first, the new wildcard agent would not get it.
        with self.assertRaisesRegex(Conflict, 'support-helper'):
            render_routes(live('gemini/test'), [added('gemini/*')], [])


class UpstreamNameTests(unittest.TestCase):
    def named(self, *models):
        p = profile()
        p['models'] = [dict(m) for m in models]
        return p

    def test_a_route_is_named_after_its_model_for_any_provider(self):
        for upstream in ('gemini/test', 'anthropic/*', 'openrouter/google/test', 'brand-new/model-1'):
            self.assertEqual(validate_profile(self.named({'upstream': upstream}))['models'][0]['alias'], upstream)

    def test_an_invented_name_is_refused_and_a_saved_one_survives(self):
        old = self.named({'alias': 'tap-flash-lite', 'upstream': 'gemini/test'})
        with self.assertRaisesRegex(ValueError, 'the agent calls "gemini/test"'):
            check_new_names(validate_profile(old), [None, None])
        check_new_names(validate_profile(old), [None, old])
        moved = self.named({'alias': 'tap-flash-lite', 'upstream': 'gemini/other'})
        with self.assertRaisesRegex(ValueError, 'models.alias'):
            check_new_names(validate_profile(moved), [old, old])
