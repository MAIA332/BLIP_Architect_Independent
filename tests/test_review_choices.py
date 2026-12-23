import pytest
from blip_architect.review_choices import form
from blip_architect.semantics import analyze


def test_review_routes_stay_inside_group():
    f={'p':dict(name='Test'),'a':dict(name='Start',characters='start',box=[0,0,10,10]),
       'b':dict(name='Redirect',characters='not specified',box=[0,20,10,10]),
       'c':dict(name='End',box=[50,20,10,10])}
    m=analyze(f,{'a':'p','b':'p','c':'p'},dict(edges=[]))
    g=form(dict(id='p',name='Page'),f,m,[dict(node='b',reason='exit',status='review',basis='REDIRECT_TARGET_REQUIRED')])
    assert g['items'][0]['suggestions']==['c']
    assert not g['items'][0]['suggestion']
    assert 'p' not in g['pools']['nodes']


@pytest.mark.asyncio
async def test_review_dispatch(monkeypatch):
    from blip_architect import portable,review_choices
    call=portable.dispatch
    monkeypatch.setattr(review_choices,'compile_review',lambda doc,payload:dict(group=payload['group']))
    result=await call('figma/generate',{},dict(_server_review=dict(group='test')),{'document':{}})
    assert result==dict(group='test')
