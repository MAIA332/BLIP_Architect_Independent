"""Synthetic fixtures only: never publish customer flows or credentials in CI."""
import copy
import json
import pytest
from blip_architect import analyze_builder_reference, catalog_postman, validate_builder, simulate, AnalysisError


def builder_example():
    return {'flow': {
        'onboarding': {'id':'onboarding','root':True, '$title':'start',
          '$contentActions':[{'action':{'type':'SendMessage','settings':{'type':'text/plain','content':'hello'}}}],
          '$conditionOutputs':[{'stateId':'{{redirectFlow}}','typeOfStateId':'variable','conditions':[{'source':'context','variable':'flow','comparison':'equals','values':['other']}]}],
          '$defaultOutput':{'stateId':'done'},'$enteringCustomActions':[
             {'type':'ProcessHttp','settings':{'method':'POST','headers':{'Authorization':'{{resource.key}}'}}},
             {'type':'ExecuteScript','settings':{'source':'function run(a){ return a; }'}}],
          '$leavingCustomActions':[]},
        'done':{'id':'done','root':False,'$title':'end','$contentActions':[], '$conditionOutputs':[],
                '$defaultOutput':{'stateId':'done'},'$enteringCustomActions':[], '$leavingCustomActions':[]}},
       'globalActions':{'$enteringCustomActions':[{'type':'TrackEvent','settings':{'category':'success'}}]}}


def test_dynamic_states_are_preserved_as_runtime_requirements():
    report=validate_builder(builder_example())
    assert report['valid']
    assert any('DYNAMIC_TARGET_REQUIRES_RUNTIME_BINDING' in x for x in report['warnings'])


def test_unknown_literal_state_fails():
    data=builder_example()
    data['flow']['onboarding']['$conditionOutputs'][0]['stateId']='really_missing'
    assert any('EDGE_TARGET_MISSING' in x for x in validate_builder(data)['errors'])


def test_analyzer_reports_structure_without_private_strings():
    d=builder_example()
    d['flow']['onboarding']['$contentActions'][0]['action']['settings']['content']='PESSOA_SEGREDO_TESTE'
    d['flow']['onboarding']['$enteringCustomActions'][0]['settings']['headers']['Authorization']='Key SECRETPLACEHOLDER123456789'
    r=analyze_builder_reference(d)
    assert r['static_valid'] and r['dynamic_routes']==1
    assert r['global_actions']==1 and r['scripts_reviewed_as_data']==1
    assert r['finding_totals']['critical']>=1
    assert 'PESSOA_SEGREDO_TESTE' not in json.dumps(r)
    assert 'SECRETPLACEHOLDER' not in json.dumps(r)
    assert 'Key SECRET' not in json.dumps(r)


def test_analyzer_rejects_too_many_states():
    d=builder_example()
    d['flow'].update({f's{i}':copy.deepcopy(d['flow']['done']) for i in range(2002)})
    with pytest.raises(AnalysisError,match='FLOW_INVALID'):analyze_builder_reference(d)


def test_simulation_never_assumes_context_is_false():
    r=simulate(builder_example(), ['hi'])
    assert r['reason']=='context_conditions_not_simulated'


def postman_example():
    return {'info':{'schema':'https://schema.getpostman.com/json/collection/v2.1.0/collection.json'},
      'item':[{'name':'Desk','item':[
        {'name':'Read queues','request':{'method':'POST','url':'https://tenant.http.msging.net/commands',
         'header':[{'key':'Authorization','value':'Key MYACTUALSECRET01234567890'}],
         'body':{'mode':'raw','raw':json.dumps({'method':'get','to':'postmaster@desk.msging.net','uri':'/attendance-queues?$take=1000'})}}},
        {'name':'Delete ticket','request':{'method':'POST','url':'https://tenant.http.msging.net/commands',
         'header':[{'key':'Authorization','value':'{{Authorization}}'}],
         'body':{'mode':'raw','raw':json.dumps({'method':'delete','to':'postmaster@desk.msging.net','uri':'/tickets/aa000000-0000-0000-0000-000000000001'})}}}] }]}


def test_postman_command_method_not_transport_method():
    d=postman_example();r=catalog_postman(d)
    assert r['operations']==2 and r['inline_credential_fields']==1
    assert r['effects']['read']==1
    assert r['effects']['write_review_required']==1
    assert r['requests'][0]['transport_method']=='POST'
    assert r['requests'][0]['command_method']=='get'
    assert r['requests'][0]['command_path']=='/attendance-queues'
    assert '/tickets/{id}'==r['requests'][1]['command_path']
    s=json.dumps(r)
    assert 'MYACTUALSECRET' not in s and 'tenant.http' not in s


def test_postman_invalid_input():
    with pytest.raises(AnalysisError,match='INVALID'):catalog_postman({'abc':123})

def test_js_checker_is_syntax_only_and_does_not_leak_script():
    import shutil
    if not shutil.which('node'):pytest.skip('node unavailable')
    from blip_architect.js_static import audit_js_syntax
    d=builder_example()
    d['flow']['onboarding']['$enteringCustomActions'][1]['settings']['source']='function run(){a return "PRIVATE_SENTINEL"; }'
    result=audit_js_syntax(d)
    assert result['checked']==1 and result['invalid_count']==1
    assert result['execution']=='NEVER'
    assert 'PRIVATE_SENTINEL' not in json.dumps(result)
