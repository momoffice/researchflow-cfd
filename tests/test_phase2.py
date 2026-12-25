"""Phase-two regression cases. Temporary inputs only. No source from attached archives is run."""
from pathlib import Path
import json, os, shutil, subprocess, sys, tempfile, unittest
from unittest.mock import patch

DEV=Path(__file__).resolve().parents[1]
SK=DEV/"skills/researchflow-cfd"
sys.path.insert(0,str(SK/"scripts"))
import rfdoctor as doctor
import rfcommon as co
import rfrefs as refs
import rfnumbers as numeric
import rfgates as gates
import rffigure as fg

class Local(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp=Path(d.name).resolve()/"科研 中文 空格"
        self.tmp.mkdir()
    def put(self,name,value):
        p=self.tmp/name
        if isinstance(value,bytes):p.write_bytes(value)
        else:p.write_text(value if isinstance(value,str) else json.dumps(value,ensure_ascii=False),encoding="utf-8")
        return p
    def ref(self,name,value):
        p=self.put(name,value)
        return {"path":name,"sha256":co.sha(p)}

class Runtime(Local):
    def test_running_without_path_python3(self):
        with patch.dict(os.environ,{"PATH":str(self.tmp)}):
            d=doctor.doctor()
            self.assertEqual(d["status"],"ok")
            self.assertIsNone(d["path_hints_unexecuted"]["python3"])
    def test_no_live_exe(self):
        with patch.object(sys,"executable",str(self.tmp/"missing")):
            self.assertEqual(doctor.runtime()["state"],"unavailable")
    def test_uncallable(self):
        with patch.object(subprocess,"run",side_effect=PermissionError):
            self.assertEqual(doctor.runtime()["state"],"unconfirmed")
    def test_timeout(self):
        with patch.object(subprocess,"run",side_effect=subprocess.TimeoutExpired("python",1)):
            self.assertEqual(doctor.runtime()["state"],"unconfirmed")
    def test_version_mismatch(self):
        with patch.object(subprocess,"run",return_value=subprocess.CompletedProcess([],0,"[2,7,1]")):
            self.assertEqual(doctor.runtime()["state"],"unconfirmed")
    def test_local_move(self):
        p=shutil.copytree(SK,self.tmp/"独立副本")
        r=subprocess.run([sys.executable,"-IBS" if sys.flags.no_site else "-IB","-X","utf8",str(p/"scripts/rfcheck.py"),"doctor"],cwd=self.tmp,
                         encoding="utf8",capture_output=True,timeout=12)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertGreater(json.loads(r.stdout)["local_links"],12)
    def test_missing_resource(self):
        p=shutil.copytree(SK,self.tmp/"断链")
        (p/"references/02-literature.md").unlink()
        with self.assertRaises((OSError,ValueError)):co.check_links(p)
    def test_refuse_old_project(self):
        p=self.ref("foo","example");other=self.tmp/"另一个项目";other.mkdir()
        (other/"foo").write_text("different")
        with self.assertRaises(ValueError):co.linked_file(other,p)

class Bibliography(Local):
    a="TY  - JOUR\nTI  - Laminar channel\n  flow study\nAU  - Doe, Jane\nAU  - Reed, J.\nDO  - 10.1234/ABC\nER  -\n"
    b="TY  - JOUR\nDO  - https://doi.org/10.1234/abc\nTI  - Laminar channel flow study\nER  -\n"
    c='@article{key1,title={{Laminar} channel flow study},doi="10.1234/ABC",year=2025}\n'
    def audit(self,*inputs):
        return refs.audit([self.put(str(i)+suffix,raw) for i,(suffix,raw) in enumerate(inputs)])
    def test_ris_multiline(self):
        r=self.audit((".ris","\ufeff"+self.a))["records"][0]
        self.assertEqual(r["authors"],["Doe, Jane","Reed, J."])
        self.assertEqual(r["title"],"Laminar channel flow study")
    def test_ris_change_order(self):
        self.assertEqual(self.audit((".ris",self.a+self.b))["candidates"],[[1,2,"same_doi"]])
    def test_ris_title_aliases(self):
        data=self.b.replace("TI  - Laminar channel flow study","TI  - Paper A\nT1  - Paper B")
        result=self.audit((".ris",data))
        self.assertEqual(result["status"],"review")
        self.assertEqual(result["records"][0]["title_variants"],["Paper A","Paper B"])
        self.assertIn("题名",result["warnings"][0]["reasons"][0])
    def test_ris_matching_title_aliases(self):
        data=self.b.replace("ER  -","T1  - Laminar channel flow study\nER  -")
        self.assertEqual(self.audit((".ris",data))["status"],"ok")
    def test_json_doi_case_collision(self):
        for name in ("DOI"," doI "):
            with self.assertRaisesRegex(ValueError,"重名"):
                self.audit((".json",[{"title":"Paper",name:"10.1234/a","doi":"10.1234/b"}]))
    def test_json_scalar_validation(self):
        for value in (r'"\ud800"',r'["\udc00"]',"1e9999","-1e9999","NaN","Infinity"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.audit((".json",'[{"title":"A","doi":"10.1234/a","x":'+value+'}]'))
    def test_json_valid_surrogates(self):
        result=self.audit((".json",r'[{"title":"Paper \ud83d\udcd8","doi":"10.1234/a"}]'))
        self.assertEqual(result["status"],"ok")
        self.assertEqual(result["records"][0]["title"],"Paper \U0001f4d8")
    def test_bib_key(self):
        self.assertEqual(self.audit((".bib",self.c+self.c.replace("key1","second")))["candidates"],[[1,2,"same_doi"]])
    def test_bib_escape_and_nested(self):
        r=self.audit((".bib",r'@article(foo, title="The {A, B} \"case\"",doi={10.2001/test(1)})'))
        self.assertEqual(r["records"][0]["doi"],"10.2001/test(1)")
        self.assertEqual(r["status"],"ok")
    def test_bib_concatenation(self):
        r=self.audit((".bib",'@article{x,title="Foo "# {Bar},doi={10.2222/a}}'))
        self.assertEqual(r["records"][0]["title"],"Foo Bar")
    def test_bib_multiple_same_line(self):
        r=self.audit((".bib",self.c.strip()+self.c))
        self.assertEqual(r["count"],2)
    def test_bib_missing_closure(self):
        r=self.audit((".bib","@article{a,title={Cut\n"+self.c))
        self.assertEqual((r["count"],r["status"],r["records"][1]["key"]),(2,"review","key1"))
    def test_malformed_prefix(self):
        r=self.audit((".bib","@article broken\n"+self.c))
        self.assertEqual((r["status"],r["records"][-1]["key"]),("review","key1"))
    def test_unknown_macro_preserved(self):
        self.assertEqual(self.audit((".bib","@article{x,title=unknown}"))["status"],"review")
    def test_comment_not_record(self):
        self.assertEqual(self.audit((".bib","@comment{This is a note}\n"+self.c))["count"],1)
    def test_ris_missing_er(self):
        self.assertEqual(self.audit((".ris",self.a.split("ER  -")[0]+self.b))["count"],2)
    def test_missing_title(self):
        self.assertEqual(self.audit((".ris","TY  - JOUR\nDO  - 10.2000/1\nER  -"))["status"],"review")
    def test_doi_conflict(self):
        self.assertEqual(self.audit((".ris",self.a+self.b.replace("flow study","other")))["candidates"][0][2],"doi_title_conflict")
    def test_titles_match_dois_differ(self):
        self.assertEqual(self.audit((".ris",self.a+self.b.replace("/abc","/abcd")))["candidates"][0][2],"title_doi_conflict")
    def test_doi_two_fields(self):
        self.assertEqual(self.audit((".ris",self.a.replace("ER  -","UR  - https://doi.org/10.1222/tt\nER  -")))["status"],"review")
    def test_no_doi(self):
        self.assertEqual(self.audit((".csv","title,author\nLaminar channel flow study,B\n"),(".ris",self.a))["candidates"][0][2],"title_only")
    def test_cross_format(self):
        r=self.audit((".ris",self.a),(".bib",self.c),(".json",[{"title":"Laminar channel flow study","doi":"doi:10.1234/ABC"}]))
        self.assertEqual([x[2] for x in r["candidates"]],["same_doi"]*2)
    def test_long_prefix(self):
        r=self.audit((".ris",self.a.replace("TI  - ","TI  - "+"x"*250+" ")+self.b.replace("TI  - ","TI  - "+"x"*250+" ")))
        self.assertEqual(r["candidates"][0][2],"same_doi")
    def test_bad_doi(self):
        self.assertEqual(self.audit((".ris",self.a.replace("10.1234/ABC","xxx")))["status"],"review")
    def test_uri(self):
        self.assertEqual(refs.doi_key("https://dx.doi.org/10.1006%2Fa(B)?ref=123"),"10.1006/a(b)")
    def test_unsupported(self):
        with self.assertRaises(ValueError):self.audit((".pdf","not a file"))
    def test_duplicate_header(self):
        with self.assertRaises(ValueError):self.audit((".csv","DOI,doi\n1,2"))
    def test_malformed(self):
        self.assertEqual(self.audit((".ris","stray line"))["status"],"review")

class Numbers(Local):
    h="case,metric,value,unit,window,point\n"
    a="a,volume,2.713,m³,w1,p1\n"
    b="b,volume,7.182,m³,w1,p1\n"
    def diff(self,x,y,ext=".txt"):
        return numeric.compare(self.put("a"+ext,x),self.put("b"+ext,y))
    def test_swapped_values(self):
        r=self.diff(self.h+self.a+self.b,self.h+self.a.replace("2.713","7.182")+self.b.replace("7.182","2.713"),".csv")
        self.assertEqual(len(r["issues"]),2)
    def test_reorder(self):
        self.assertEqual(self.diff(self.h+self.a+self.b,self.h+self.b+self.a,".csv")["status"],"ok")
    def test_keys(self):
        for key in ("w1","p1","volume"):
            self.assertEqual(self.diff(self.h+self.a,self.h+self.a.replace(key,"other"),".csv")["status"],"blocked")
    def test_same_case_twice(self):
        with self.assertRaises(ValueError):self.diff(self.h+self.a*2,self.h+self.a,".csv")
    def test_comparator(self):
        h="case,metric,value,unit,op\n"
        self.assertEqual(self.diff(h+"A,p,0.05,,<",h+"A,p,0.05,,>",".csv")["status"],"blocked")
    def test_unknown_unit(self):
        with self.assertRaises(ValueError):self.diff(self.h+self.a,self.h+self.a.replace("m³","quux"),".csv")
    def test_not_finite(self):
        with self.assertRaises(ValueError):self.diff(self.h+self.a,self.h+self.a.replace("2.713","NaN"),".csv")
    def test_missing_row(self):
        with self.assertRaises(ValueError):self.diff(self.h+self.a,self.h,".csv")
    def test_conversion_notice(self):
        r=self.diff("0.752 m","752 mm")
        self.assertEqual(r["status"],"ok")
        self.assertEqual(len(r["equivalent_notation"]),2)
    def test_zero_value_unit_change(self):
        r=self.diff("0 m","0 s")
        self.assertEqual(r["status"],"blocked")

def make_case(x,y,expected):
    def case(self):
        self.assertEqual(self.diff(x,y)["status"],expected,(x,y,self.diff(x,y)))
    return case

for name,x,y,wanted in [
    ("percent_drop","1.19%","1.19","blocked"),("explicit_ratio","1.19%","0.0119 ratio","ok"),
    ("full_percent","1.19％","1.19%","ok"),("percent_point","8%","8个百分点","blocked"),
    ("bare_p","p < 0.05","p > 0.05","blocked"),("p_parentheses","(p ≤ .05)","(p > .05)","blocked"),
    ("operator","p<0.05","p≤0.05","blocked"),("math_equiv","p ≤ .05","p<=0.05","ok"),
    ("unit_changed","0.752 m","0.752 mm","blocked"),("unit_removed","0.752 m","0.752","blocked"),
    ("millisecond","0.005 s","5 ms","ok"),("pressure","1 kPa","1000 Pa","ok"),
    ("area","1 m²","10000 cm²","ok"),("volume","1 m³","1000 L","ok"),
    ("viscosity","1 Pa·s","1000 mPa s","ok"),("speed","1.1 m/s","1100 mm/s","ok"),
    ("density","1 kg/m³","1 kg/m3","ok"),("micro","0.003 mm","3 μm","ok"),
    ("exponent","5e-3 m","5 mm","ok"),("negative","−2.3 m","2.3 m","blocked"),
    ("same_numbers_swapped","1.2 m: 2.713; 1.6 m: 7.182","1.2 m: 7.182; 1.6 m: 2.713","blocked"),
    ("change","0.752 m","0.725 m","blocked"),("missing","1 m and 1 m","1 m","blocked"),
    ("causal","May rise at 3 Hz","Causes effects at 3 Hz","review"),
    ("reverse","increased to 2 m","decreased to 2 m","review"),
    ("semantic","振幅 3","主频 3","review"),("no_data","No data","No data","review"),
    ("thousands","1,200 cells","1200 cells","ok"),
    ("kilohertz","1 kHz","1000 Hz","ok"),("celsius","1200 °C","1200 K","blocked"),
    ("superscript","1.2×10⁻³ m","1.2 mm","ok"),
    ("hour_flow","3.6 m³/h","0.001 m³/s","ok"),
    ("hour_to_second","3.6 m³/h","3.6 m³/s","blocked"),
    ("rpm","15 rpm","15","blocked"),
    ("unicode","1.2×10^-3 m","1.2 mm","ok"),("inch","1 m","1 mm","blocked"),
]:
    setattr(Numbers,"test_"+name,make_case(x,y,wanted))
