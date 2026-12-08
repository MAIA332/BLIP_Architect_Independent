"""Adapter route regressions: encrypted boundary remains explicit."""
import os
import pytest


def test_reference_endpoints_require_bearer(monkeypatch):
    from fastapi.testclient import TestClient
    from blip_architect.server import app
    monkeypatch.setenv('BLIP_ADAPTER_KEY','A'*36)
    client=TestClient(app)
    data={'document':{'flow':{'onboarding':{
      'id':'onboarding','root':True,'$contentActions':[], '$conditionOutputs':[],
      '$defaultOutput':{'stateId':'onboarding'},'$enteringCustomActions':[], '$leavingCustomActions':[]}}}}
    assert client.post('/v1/reference/analyze',json=data).status_code==401
    assert client.post('/v1/reference/analyze',json=data,headers={'Authorization':'Bearer '+('A'*36)}).status_code==200
    assert client.post('/v1/postman/catalog',json=data,headers={'Authorization':'Bearer '+('A'*36)}).status_code==422
    assert client.get('/health').json()['version']=='1.1.0'
