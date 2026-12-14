import copy,json,os
from datetime import datetime
import pytest
from blip_architect.portable import (validate_command,command_host,simulate_desk,faithful_edit,
    validate_layout,stage_working_flow,rollback_working_flow,dispatch,AnalysisError)
from blip_architect.figma_generate import generate_from_figma

ROOT='/mnt/data'

def builder():
    return {'flow':{'onboarding':{'id':'onboarding','root':True,'$title':'Welcome',
       '$contentActions':[],'$enteringCustomActions':[],'$leavingCustomActions':[],
       '$conditionOutputs':[],'$defaultOutput':{'stateId':'onboarding'}}}}


def test_command_broker_effects_and_ssrf():
    assert validate_command({'method':'get','uri':'/attendance-queues','to':'postmaster@desk.msging.net'},False)['method']=='get'
    with pytest.raises(AnalysisError,match='EFFECT_FORBIDDEN'):
        validate_command({'method':'delete','uri':'/buckets/private'},False)
    with pytest.raises(AnalysisError,match='DESTINATION'):
        validate_command({'method':'get','uri':'/hello','to':'evil.example'},False)
    with pytest.raises(AnalysisError,match='URI'):
        validate_command({'method':'get','uri':'/../../admin'},False)
    with pytest.raises(AnalysisError,match='INVALID'):
        command_host({'contract_id':'tenant.evil.com'})
    assert command_host({'contract_id':'tenant-01'})=='https://tenant-01.http.msging.net/commands'


def test_write_command_requires_resource():
    with pytest.raises(AnalysisError,match='RESOURCE'):
        validate_command({'method':'set','uri':'/buckets/example'},True)
    assert validate_command({'method':'set','uri':'/buckets/example','type':'application/json','resource':{}},True)['method']=='set'


def test_desk_simulation_open_close_holiday_overnight():
    base={'at':'2026-12-07T14:30:00Z','timezone':'America/Sao_Paulo','queue':'team-a',
          'schedule':[{'day':'monday','start':'09:00','end':'18:00'}],
          'agents':[{'id':'a','teams':['team-a'],'status':'Online'}]}
    assert simulate_desk(base)['state']=='available'
    assert simulate_desk({**base,'agents':[]})['state']=='no_agents'
    assert simulate_desk({**base,'at':'2026-12-07T23:30:00Z'})['state']=='closed_schedule'
    assert simulate_desk({**base,'closures':[{'start':'2026-12-07T00:00:00Z','end':'2026-12-08T00:00:00Z'}]})['state']=='closed_holiday'
    assert simulate_desk({**base,'schedule':[{'day':'monday','start':'21:00','end':'04:00'}],
                 'at':'2026-12-08T02:00:00Z'})['state']=='available'


def test_lossless_edit_preserves_opaque_extensions():
    src=builder();src['flow']['onboarding']['custom_extension']={'opaque':'PRESERVE'}
    before=copy.deepcopy(src)
    result=faithful_edit(src,[{'state_id':'onboarding','field':'$title','value':'Updated'}])
    assert result['document']['flow']['onboarding']['custom_extension']=={'opaque':'PRESERVE'}
    assert src==before
    with pytest.raises(AnalysisError,match='FORBIDDEN'):
        faithful_edit(src,[{'state_id':'onboarding','field':'custom_extension','value':'evil'}])


def test_figma_strict_mapping_compiles_single_bot():
    doc={'document':{'id':'0:0','type':'DOCUMENT','children':[{'id':'1:1','type':'FRAME','name':'inicio',
      'children':[{'id':'1:2','type':'TEXT','characters':'Ola!'}]}]}}
    mapping={'bots':[{'id':'main','role':'main','start':'welcome','states':[{
      'id':'welcome','figma_node_id':'1:1','terminal':True}]}]}
    res=generate_from_figma(doc,mapping)
    assert res['ok'] and len(res['mapping_evidence'])==1
    assert res['publication_ready'] is False
    with pytest.raises(AnalysisError,match='NOT_FOUND'):
        generate_from_figma(doc,{'bots':[{'id':'main','role':'main','start':'w','states':[{'id':'w','figma_node_id':'missing','terminal':True}]}]})

@pytest.mark.asyncio
async def test_draft_stage_and_rollback_are_verified(monkeypatch):
    state={'value':builder()};original=copy.deepcopy(state['value'])
    async def fake_send(conf,command):
        assert command['uri']=='/buckets/blip_portal:builder_working_flow'
        if command['method']=='get':return {'status':'success','resource':copy.deepcopy(state['value'])}
        state['value']=copy.deepcopy(command['resource']);return {'status':'success'}
    monkeypatch.setattr('blip_architect.portable._send',fake_send)
    changed=copy.deepcopy(original);changed['flow']['onboarding']['$title']='v2'
    from blip_architect.portable import _hash
    conf={'contract_id':'test','builder_bot_id':'demo'}
    monkeypatch.setenv('BLIP_WRITE_TARGETS','test/demo')
    receipt=await stage_working_flow(conf,changed,_hash(original),_hash(changed))
    assert receipt['ok'] and receipt['published'] is False
    assert receipt['before_snapshot']==original
    rollback=await rollback_working_flow(conf, {'_server_verified_snapshot':receipt['before_snapshot'],
          '_server_expected_current_sha256':receipt['after_sha256']})
    assert rollback['ok'] and state['value']==original
    with pytest.raises(AnalysisError,match='CONFLICT'):
        await rollback_working_flow(conf, {'_server_verified_snapshot':receipt['before_snapshot'],
          '_server_expected_current_sha256':receipt['after_sha256']})

@pytest.mark.asyncio
async def test_live_main_publish_is_fail_closed():
    with pytest.raises(AnalysisError,match='NOT_DOCUMENTED'):
        await dispatch('publish/live',{}, {},builder())

def test_postman_blueprint_never_copies_secrets():
    from blip_architect.api_blueprint import postman_to_action
    fixture={'item':[{'name':'Create','request':{'method':'POST','header':[{'key':'Authorization','value':'Key LITERAL_SHOULD_NOT_PASS_123456'}],
         'body':{'mode':'raw','raw':json.dumps({'method':'set','to':'postmaster@analytics.msging.net',
            'type':'application/json','uri':'/event-track','resource':{'password':'INLINE_SECRET'}})}}}]}
    result=postman_to_action(fixture,0)
    assert result['ok'] and result['publication_ready'] is False
    assert result['logical_effect']=='external_write_requires_approval'
    assert 'INLINE_SECRET' not in json.dumps(result)
    assert 'SHOULD_NOT_PASS' not in json.dumps(result)
    assert '{{resource.pluginRequestBody}}' in result['builder_action']['settings']['body']
