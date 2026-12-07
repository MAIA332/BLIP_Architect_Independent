"""BLIP compiler security: Figma semantics and ProcessHttp approval."""
import copy
import json
import unittest
from pathlib import Path
from blip_architect.builder import compile_solution,validate_builder,AnalysisError
from blip_architect.figma import interpret_file,FigmaAnalysisError

EXAMPLE=json.loads((Path(__file__).parent.parent/'examples/solution.json').read_text())

class FigmaTests(unittest.TestCase):
    def test_screen_labels_reactions_are_evidence_not_authored_rules(self):
        figma={'document':{'children':[{'id':'0:1','name':'Home','children':[{'id':'1:1',
            'name':'Atendimento','type':'FRAME','children':[{'id':'1:2','name':'Título','type':'TEXT',
              'characters':'Escolha o atendimento',
              'reactions':[{'trigger':{'type':'ON_CLICK'},'action':{'type':'NODE','destinationId':'2:1'}}]}]}]}]}}
        res=interpret_file(figma)
        self.assertEqual(res['screens'][0]['labels'][0]['text'],'Escolha o atendimento')
        self.assertEqual(res['screens'][0]['reactions'][0]['destination_id'],'2:1')
        self.assertTrue(res['manual_review_required'])
        self.assertEqual(len(res['sha256']),64)
    def test_malformed_figma_fails_closed(self):
        with self.assertRaises(FigmaAnalysisError):interpret_file({'document':{}})

class HttpActionTests(unittest.TestCase):
    def build(self,method='GET',auth='Bearer {{secret.apiKey}}',approved=False):
        spec=copy.deepcopy(EXAMPLE)
        spec['bots'][1]['states'][0]['actions']=[{'type':'ProcessHttp','when':'enter',
          'approved_external_write':approved,'settings':{'uri':'{{resource.apiConsulta}}',
          'method':method,'headers':{'Authorization':auth},
          'responseStatusVariable':'statusConsulta','responseBodyVariable':'dadosConsulta'}}]
        return spec
    def test_http_get_compiles_with_secret_template(self):
        result=compile_solution(self.build())
        flow=result['flows']['main'];act=flow['hello']['$enteringCustomActions'][0]
        self.assertEqual(act['settings']['method'],'GET')
        self.assertTrue(validate_builder(flow)['valid'])
    def test_mutation_needs_approval(self):
        with self.assertRaisesRegex(AnalysisError,'APPROVAL'):
            compile_solution(self.build(method='POST'))
        result=compile_solution(self.build(method='POST',approved=True))
        self.assertTrue(validate_builder(result['flows']['main'])['valid'])
    def test_hardcoded_credentials_prohibited(self):
        with self.assertRaisesRegex(AnalysisError,'CREDENTIAL'):
            compile_solution(self.build(auth='Bearer hard-coded-value-long'))
    def test_untrusted_http_host_is_prohibited(self):
        spec=self.build()
        spec['bots'][1]['states'][0]['actions'][0]['settings']['uri']='http://localhost:8000/private'
        with self.assertRaises(AnalysisError):compile_solution(spec)

if __name__=='__main__':unittest.main()
