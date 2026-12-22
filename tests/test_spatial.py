import unittest
from blip_architect.spatial import resolve


class SpatialTests(unittest.TestCase):
    def setUp(self):
        self.nodes = {"a":dict(type="FRAME",name="Mensagem",box=[0,0,100,50]),
                      "b":dict(type="FRAME",name="Fim",box=[0,150,100,50]),
                      "k":dict(type="INSTANCE",vectorEnds=[[50,52,0,-1,"NONE"],[50,148,0,1,"ARROW_LINES"]])}
        self.graph = dict(edges=[],ambiguous=[dict(kind="geometry",via="k")])

    def plan(self,**args):
        return resolve(self.graph,self.nodes,{i:"page" for i in self.nodes},self.nodes,args)

    def test_direction(self):
        g,r=self.plan()
        self.assertTrue(g["edges"][0]["sequential"])
        self.assertEqual(r[0]["endpoints"],[["a"],"b"])
        p,q=self.nodes["k"]["vectorEnds"]
        p[-1],q[-1]=q[-1],p[-1]
        self.assertEqual(self.plan()[1][0]["endpoints"],[["b"],"a"])

    def test_branch(self):
        self.nodes["c"]=dict(type="FRAME",name="Mensagem",box=[150,0,100,50])
        self.nodes["k"]["vectorEnds"].append([200,51,0,-1,"NONE"])
        self.assertEqual(len(self.plan()[0]["edges"]),2)

    def test_tie_and_override(self):
        self.nodes["c"]=self.nodes["a"]
        self.assertEqual(self.plan()[1][0]["reason"],"TIE")
        self.assertEqual(self.plan(edges={"k":dict(source="a",target="b")})[1][0]["status"],"manual")
        self.assertFalse(self.plan(links={"k":dict(source="a",target="b")})[0]["ambiguous"])

    def test_missing(self):
        del self.nodes["k"]["vectorEnds"]
        self.assertEqual(self.plan()[1][0]["reason"],"NO_VECTOR")

    def test_question_requires_condition(self):
        self.nodes["a"]["characters"]="Qual sua escolha?"
        self.assertNotIn("sequential",self.plan()[0]["edges"][0])
