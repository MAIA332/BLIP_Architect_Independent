from blip_architect.design_pipeline import run
from blip_architect.sections import lanes
from blip_architect.figma_generate import generate_from_figma


def design():
    def item(i,name,y,text=''):
        return dict(id=i,name=name,box=[0,y,100,40],type='INSTANCE',characters=text)
    a=item('a','Title',0,'Do not deliver this title')
    b=item('b','Message',100,'First')
    c=item('c','Message',145,'Second')
    d=item('d','End',245)
    def edge(i,y):
        return dict(id=i,type='VECTOR',name='arrow',
                    vectorEnds=[[50,y,0,-1,'NONE'],[50,y+60,0,1,'ARROW_LINES']])
    group=dict(id='frame',type='FRAME',children=[a,b,c,d,edge('x',40),edge('y',185)])
    return dict(document=dict(id='doc',type='DOCUMENT',children=[group]),
                graph=dict(edges=[],ambiguous=[dict(kind='geometry',via=x) for x in ['x','y']]))


def test_independent_check_is_not_full_delivery():
    result=run(design(),dict(pipeline='build',scope_id='frame'))
    assert result['metrics']['section_passed']==1
    assert result['metrics']['section_states']==2
    assert result['independent_tests'][0]['messages']==['b','c']
    assert result['diagnostic_only'] and not result['delivery_ready'] and 'documents' not in result


def test_uncertain_endpoint_blocks_independent_checks():
    doc=design()
    doc['document']['children'][0]['children'][-1]['vectorEnds'][1][-1]='NONE'
    assert run(doc,dict(pipeline='build'))['metrics']['section_passed']==0


def test_explicit_nontext_terminal_and_inline_text():
    spec=[dict(id='first',figma_node_id='b',text_node_ids=['b'],input=False,fallback='end'),
          dict(id='end',figma_node_id='d',text_node_ids=[],terminal=True)]
    result=generate_from_figma(design(),dict(bots=[dict(id='main',role='main',start='first',states=spec)]))
    assert result['ok'] and len(result['generated']['flows']['main'])==2
