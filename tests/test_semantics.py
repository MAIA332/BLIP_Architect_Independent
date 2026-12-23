import pytest
from blip_architect.semantics import analyze,exercise,reconcile,norm
from blip_architect.builder import AnalysisError


def sample():
    def n(name,text,x,y,w=100):
        return dict(name=name,characters=text,box=[x,y,w,40])
    found={'page':{'name':'Teste'},'a':n('Start','Start',50,0),
           'b':n('Decision','OK?',0,70,200),'c':n('End','',-40,140),'d':n('End','',140,140)}
    found['b']['textRuns']=[dict(name='Option',axis=.8,text='OK'),dict(name='Option',axis=.2,text='No')]
    return found,{k:'page' for k in found if k!='page'},{'edges':[]}


def test_ports_and_real_journeys():
    found,parents,graph=sample()
    m=analyze(found,parents,graph)
    assert not m['pending']
    assert {e['case']:e['to'] for e in m['arcs']['b']}=={'OK':'d','No':'c'}
    trial,=exercise(found,m)
    assert trial['validation']['ok'] and len(trial['tests'])==7
    assert sum(t['kind']=='exit_end' for t in trial['tests'])==2
    assert trial['validation']['warning_count']==0
    from blip_architect.builder import validate_builder
    assert len(validate_builder(trial['document'])['warnings'])==2
    assert all(t['passed'] for t in trial['tests'])


def test_ambiguous_and_review():
    f,p,g=sample()
    f['b']['textRuns']=[]
    m=analyze(f,p,g)
    assert m['pending']['b']=='DECISION_PORTS_REQUIRED'
    assert reconcile(m,[dict(node='b',reason='TERMINAL_OR_EXIT_REQUIRED')])[0]['status']=='review'
    reviewed=analyze(f,p,g,{'b':[dict(to='d',case='Y'),dict(to='c',case='N')]})
    assert not reviewed['pending'] and m['pending']


@pytest.mark.parametrize('links',[[dict(to='missing')],[dict(to='b')],[dict(to='d'),dict(to='c')],
                                   [dict(to='c',case='a'),dict(to='d',case='a')]])
def test_invalid_override(links):
    with pytest.raises(AnalysisError):
        analyze(*sample(),{'b':links})


def test_separators():
    assert norm('1.0.0 Pós\u2028Venda')=='pos venda'
