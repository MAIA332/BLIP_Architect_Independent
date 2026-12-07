import json
import zipfile
import io
from pathlib import Path
import pytest
from blip_architect import (compile_solution, validate_builder, import_builder,
                             simulate, create_package, AnalysisError)
BASE=Path(__file__).parent.parent
SPEC=json.loads((BASE/'examples/solution.json').read_text())

def test_build_and_verify():
    result=compile_solution(SPEC)
    assert set(result['flows'])=={'router','main','human','exceptions'}
    assert all(validate_builder(flow)['valid'] for flow in result['flows'].values())
    assert import_builder(result['flows']['main'])['states'][0]['id']=='hello'
    assert simulate(result['flows']['main'],['sair'])['final_state']=='goodbye'

def test_deterministic_archive_contents():
    a=create_package(SPEC);b=create_package(SPEC)
    assert a==b
    with zipfile.ZipFile(io.BytesIO(a)) as z:
        assert 'builder/router.json' in z.namelist()
        assert z.read('README.txt')

def test_fails_closed_on_unknown_action():
    spec=json.loads(json.dumps(SPEC))
    spec['bots'][1]['states'][0]['actions']=[{'type':'ExecuteScript','source':'eval(1)'}]
    with pytest.raises(AnalysisError,match='UNSUPPORTED'):compile_solution(spec)

def test_fails_closed_on_bad_target():
    spec=json.loads(json.dumps(SPEC));spec['bots'][0]['states'][0]['fallback']='rogue'
    with pytest.raises(AnalysisError,match='FALLBACK'):compile_solution(spec)

def test_blocks_missing_router():
    spec=json.loads(json.dumps(SPEC));spec['bots'][0]['role']='custom'
    with pytest.raises(AnalysisError,match='ROUTER'):compile_solution(spec)

def test_simulator_no_external_calls():
    result=compile_solution(SPEC)
    assert simulate(result['flows']['main'],['?', 'sair'])['final_state']=='goodbye'

def test_import_rejects_arbitrary_json():
    with pytest.raises(AnalysisError,match='SHAPE'):import_builder({'main':{'id':'main'}})
