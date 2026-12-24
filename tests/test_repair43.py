from blip_architect.repair import vocabulary,external_settings,triage

def test_learn_lexicon_without_executing_code():
    rule=dict(type="ExecuteScript",settings=dict(source=r"let greetingRegex = /\b(ola+|oi+|bom\s*dia)\b/i;"))
    example={'x':{'$enteringCustomActions':[rule]}}
    assert vocabulary(example,['Olá','bom dia'])==['bom dia','oi','ola']
    assert not vocabulary(example,['missing'])
    rule['settings']['source']=r"let greetingRegex = /\b(ola+|.*)\b/i;"
    assert not vocabulary(example,['Olá'])

def test_external_settings_and_real_blockers():
    account='resource.auth01234567890'
    proof={}
    external_settings({'flow':{'node':{'$enteringCustomActions':[
        dict(type='ProcessHttp',settings=dict(headers={'X':'{{'+account+'}}'},uri='{{resource.unknown}}'))]}}},proof)
    assert proof['deployment_inputs']=={'node':[account]}
    t=dict(reason='invalid',last='x',nodes=['id'])
    a=dict(journeys=[t,t],entry='root',issues=[dict(node='id',reason='missing')])
    assert triage([a],[dict(origin={'x':'id'})])[0]['occurrences']==2
