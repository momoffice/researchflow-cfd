"""Synthetic regression examples. No papers, local paths or network access."""
from test_phase2 import Local, gates, numeric
from unittest.mock import patch
from rfdesign import design
from rflanguage import compare_text
import sys

class Quantities(Local):
    def compare(self,a,b):
        return numeric.compare(self.put("left.txt",a),self.put("right.txt",b))
    def test_equalities(self):
        for a,b in [("2.5 mg/s","0.0025 g/s"),("100 µg/s","0.1 mg/s"),("180 r/min","180 rpm"),
                    ("0.03 T","300 Gs"),("4 St","400 cSt"),("7 cSt","7 mm²/s"),
                    ("1 hPa","100 Pa"),("1 ns","1000 ps"),("2 GPa","2000 MPa"),
                    ("60 mg/min","1 mg/s"),("1 kN","1000 N"),("2 MHz","2000 kHz")]:
            with self.subTest(a=a,b=b):
                self.assertEqual(self.compare(a,b)["status"],"ok")
    def test_unit_swaps(self):
        for a,b in [("mg/s","g/s"),("r/min","Hz"),("mPa","hPa"),("Gs","T"),("µT","mT"),
                    ("mg/min","mg/s"),("cSt","St"),("ns","ps"),("GPa","Pa"),("Hz","kHz")]:
            with self.subTest(a=a,b=b):
                self.assertEqual(self.compare("3 "+a,"3 "+b)["status"],"blocked")
    def test_shaft_is_not_sampling(self):
        self.assertEqual(self.compare("60 rpm","1 Hz")["status"],"blocked")
    def test_scale(self):
        for a,b,k in [("℃/min","°C·s⁻¹","60"),("K/h","K/s","3600"),("g/s","mg/s","0.001")]:
            self.assertEqual(numeric.unit_change(a,b)["ratio"],k)
    def test_context_swap(self):
        for a,b in [("横摇","横摇垂荡"),("两级","单级"),("气相","液相"),("水","甘油"),
                    ("体积占比","流量占比"),("质量分数","摩尔分数"),("峰值","平均值"),
                    ("降至","降低了"),("升至","降至"),("下跌了","上升了"),
                    ("decreased to ", "decreased by "),("roll ","pitch "),("steady ","unsteady ")]:
            with self.subTest(a=a,b=b):
                result=self.compare(a+"8%",b+"8%")
                self.assertEqual(result["status"],"review")
                self.assertTrue(result["context_changes"])
                self.assertTrue(compare_text(a+"8%",b+"8%")["issues"])
    def test_order_preserved(self):
        r=self.compare("记录\n整塔压降为6%，填料压降为2%。","记录\n填料压降为6%，整塔压降为2%。")
        x=r["context_changes"][0]["before"]
        self.assertEqual((x["line"],x["start"],x["end"],x["raw"]),(2,0,4,"整塔压降"))
    def test_ordinary_prose(self):
        self.assertEqual(self.compare("There were 25 cases.","We used 25 cases.")["status"],"ok")
    def test_spelling(self):
        for a,b in [("体积占比为","体积比为"),("降低","下降"),("甘油","丙三醇"),("non-steady ","transient ")]:
            self.assertEqual(self.compare(a+"7%",b+"7%")["status"],"ok")
    def test_context_truncated(self):
        x=self.compare("横摇"*25+" 12","纵摇"*25+" 12")
        self.assertEqual(len(x["context_changes"]),16)
    def test_no_value_no_approval(self):
        self.assertNotEqual(self.compare("速度","速度")["status"],"ok")

class Anchors(Local):
    def setUp(self):
        super().setUp()
        self.item=dict(page=1,quote="边界为恒定流量",area="methods",priority="major",
                       problem="负荷设定需要核对",impact="影响跨组比较",fix="补充入口设定表",verify="固定条件后复验")
        self.req=dict(document=self.ref("逐页.txt","边界为恒定流量\n\n同一压降测点\n末端速度与温度\n"),findings=[self.item])
        self.extra=dict(page=3,quote="同一压降测点",role="limit")
    def check(self):
        return gates.review(self.tmp,self.put('r.json',self.req))
    def test_three_anchors(self):
        self.item.update(secondary_anchors=[self.extra,dict(page=4,quote="末端速度与温度",role="definition")])
        r=self.check()
        self.assertEqual(r["status"],"ok")
        self.assertEqual([x["position"] for x in r["anchors"]],[1,3,4])
        self.assertEqual(r["claim_support"],"not_assessed")
    def test_secondary_mismatch(self):
        self.item.update(secondary_anchors=[dict(self.extra,page=4)])
        self.assertEqual(self.check()["status"],"blocked")
    def test_secondary_duplicate(self):
        self.item.update(secondary_anchors=[self.extra,self.extra])
        self.assertEqual(self.check()["status"],"blocked")
    def test_wrong_role(self):
        self.item.update(secondary_anchors=[dict(self.extra,role="approval")])
        with self.assertRaises(ValueError):self.check()
    def test_no_mixed_position(self):
        self.item["line"]=1
        with self.assertRaises(ValueError):self.check()
    def test_empty_extra(self):
        self.item["secondary_anchors"]=[]
        with self.assertRaises(ValueError):self.check()
    def test_repeated_quote(self):
        self.req["document"]=self.ref("t.txt","边界为恒定流量，边界为恒定流量")
        self.assertEqual(self.check()["status"],"review")
    def test_assertion_gap(self):
        for problem in ["公式证明换热效率提高","The test confirms peak concentration changes."]:
            self.item["problem"]=problem
            self.assertEqual(self.check()["status"],"review")
    def test_no_word_based_approval(self):
        self.item.update(problem="该曲线证明压降稳定",secondary_anchors=[self.extra])
        r=self.check()
        self.assertEqual((r['status'],r["claim_support"]),("ok","not_assessed"))
    def test_negated(self):
        self.item.update(problem="现有证据不能证明压降低于限值")
        self.assertEqual(self.check()["status"],"ok")
    def test_model_metric(self):
        a=dict(model="单管",metric="温度",point="壁面")
        info=dict(evidence_kind="实验",claim_kind="网格",checked=a,claimed=dict(model="管束",metric="流量"))
        self.item.update(validation=info)
        r=self.check()
        self.assertEqual(r["validation_checks"][0]["mismatched"],["kind","metric","model","point"])
        self.assertEqual(r["status"],"review")
        info.update(claim_kind="实验",claimed=a)
        self.assertEqual(self.check()["status"],"ok")
    def test_partial(self):
        self.item.update(validation=dict(evidence_kind="实验",claim_kind="实验",checked={},claimed={}))
        with self.assertRaises(ValueError):self.check()
    def test_missing_reader(self):
        self.req["document"]=self.ref("source.pdf",b"%PDF")
        with patch.dict(sys.modules,{"pymupdf":None}):
            with self.assertRaisesRegex(ValueError,"PyMuPDF"):self.check()
    def test_invalid_pdf(self):
        self.req["document"]=self.ref("source.pdf",b"%PDF-invalid")
        with self.assertRaises(ValueError):self.check()
    def test_layout_candidate(self):
        self.req['document']=self.ref("source.pdf",b"fixture")
        self.item['quote']="流速12.3m/s"
        with patch.object(gates,"_review_lines",return_value=(["流速 １\ue000２．３ m/s"],"pdf_page")):
            r=self.check()
            self.assertEqual((r['status'],r['anchors'][0]['matched'],r['anchors'][0]['layout_candidate']),("review",False,True))
    def test_math_not_folded(self):
        self.req['document']=self.ref("source.pdf",b"fixture")
        self.item['quote']="差值为1.2m2/s"
        for line in ["差值为 1.2m²/s","差值为 −1.2m2/s","差值为 1.3m2/s"]:
            with patch.object(gates,"_review_lines",return_value=([line],"pdf_page")):
                self.assertEqual(self.check()['status'],"blocked")
    def test_text_strict(self):
        self.item['quote']="边界 为恒定流量"
        self.assertEqual(self.check()['status'],"blocked")
    def test_real_pdf_or_missing(self):
        try:import pymupdf
        except ImportError:
            self.req["document"]=self.ref("x.pdf",b"invalid")
            with self.assertRaisesRegex(ValueError,"PyMuPDF"):self.check()
            return
        with pymupdf.open() as doc:
            doc.new_page()
            page=doc.new_page()
            page.insert_text((80,100),"Actual page two")
            self.req["document"]=self.ref("x.pdf",doc.tobytes())
        self.item.update(page=1,quote="Actual page two")
        r=self.check()
        self.assertEqual(r["status"],"blocked")
        self.assertIn("文字层",r["issues"][0]["problem"])
        self.item["page"]=2
        self.assertEqual(self.check()["status"],"ok")
        self.item["page"]=3
        with self.assertRaises(ValueError):self.check()

class Arrays(Local):
    data="case,A,B,C,Y,PDF\n1,a,U,x,2,8\n2,a,V,y,4,8\n3,b,U,y,7,9\n4,b,V,x,2,9\n"
    def check(self,s=None,levels=2):
        return design(self.put("x.csv",s if s is not None else self.data),"Y",levels)
    def test_balanced(self):
        r=self.check()
        self.assertEqual((r["status"],r["pairs_checked"]),("ok",3))
        self.assertEqual(r["min_observed"]["cases"],["1","4"])
        self.assertEqual(r["effects"]["a"]["range"],"1.5")
        self.assertEqual(r["max_observed"]["cases"],["3"])
    def test_duplicate(self):
        r=self.check(self.data+"2,a,V,y,4.0,9\n")
        self.assertEqual((r["rows"],r["unique_cases"],r["basis"],r["status"]),(5,4,"one_per_case_conditional","review"))
        self.assertEqual(r["duplicates"][0]["line"],6)
    def test_conflicting_number(self):
        for row in ["3,a,U,y,7,9","3,b,U,y,9,9"]:
            r=self.check(self.data+row)
            self.assertEqual(r["status"],"blocked")
            self.assertNotIn("effects",r)
    def test_missing_row(self):
        r=self.check(self.data.split("4,b,")[0])
        self.assertEqual(r["status"],"blocked")
        self.assertNotIn("effects",r)
    def test_balanced_columns_unbalanced_pairs(self):
        r=self.check(self.data.replace("b,U,y","b,U,x").replace("b,V,x","b,V,y"))
        self.assertEqual(r["status"],"blocked")
        self.assertEqual(r["issues"][0]["factors"],["b","c"])
    def test_incorrect_levels(self):
        self.assertEqual(self.check(levels=3)["status"],"blocked")
    def test_number_gap(self):
        self.assertEqual(self.check(self.data.replace("2,a,","5,a,"))["status"],"review")
    def test_invalid(self):
        for x in ["NaN","Infinity","3e9999","", "7 Pa"]:
            with self.assertRaises(ValueError):self.check(self.data.replace(",7,9",","+x+",9"))
    def test_precision(self):
        r=self.check(self.data.replace(",7,9",",7.00000000000000000001,9"))
        self.assertEqual(r["effects"]["a"]["range"],"1.5")
