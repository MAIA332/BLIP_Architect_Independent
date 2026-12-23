from blip_architect.source_review import review


def test_pages_are_isolated_and_read_only():
    doc=dict(reader='FIG4',document=dict(type='DOCUMENT',id='r',children=[
        dict(type='CANVAS',id='p',name='Primary',children=[dict(type='INSTANCE',id='x',name='Inicio',characters='Inicio',box=[0,0,30,40])]),
        dict(type='CANVAS',id='q',name='Empty',children=[])]),graph=dict(edges=[],ambiguous=[]))
    base=dict(ready_to_compile=False,metrics=dict(scanned_parts=1,spatial_transitions=0),
              blockers={'TEST_REQUIRED':1},artifact_map=dict(issues=[]))
    result=review(doc,base)
    assert result['metrics']['pages_empty']==1
    assert result['metrics']['pages_analyzed']==1
    assert result['analysis_report']['status']=='needs_input'
    assert not result.get('documents')
    assert 'analysis_report' not in review(doc,dict(base,ready_to_compile=True,blockers={}))
