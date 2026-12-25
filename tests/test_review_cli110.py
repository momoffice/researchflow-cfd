"""Public checks of review anchors and CLI behavior without paper materials."""
import json
import shutil
import subprocess
import sys
import zipfile
from test_phase2 import Local, SK, gates, co

class Review(Local):
    def setUp(self):
        super().setUp()
        self.item=dict(area="methods",line=2,quote="Grid Verification",priority="major",
                       problem="Missing grid data",impact="No discretization estimate",
                       fix="Provide refinement table",verify="Recalculate the differences")
        self.req={"document":self.ref("text.md","Title\nGrid Verification\nResults"),"findings":[self.item]}
    def run_it(self):return gates.review(self.tmp,self.put("review.json",self.req))
    def test_valid(self):self.assertEqual(self.run_it()["status"],"ok")
    def test_unchecked(self):self.assertEqual(self.run_it()["editorial_decision"],"not_assessed")
    def test_keywords(self):
        with self.assertRaises(ValueError):gates.review(self.tmp,self.put("review.md","CONTRIBUTION METHODS COMMUNICATION BLOCKER readiness"))
    def test_wrong_line(self):
        self.item["line"]=1
        self.assertEqual(self.run_it()["status"],"blocked")
    def test_wrong_quote(self):
        self.item["quote"]="Time-step study"
        self.assertEqual(self.run_it()["status"],"blocked")
    def test_reused(self):
        self.req["findings"].append(self.item)
        self.assertEqual(self.run_it()["status"],"blocked")
    def test_lost_evidence(self):
        self.put("text.md","new text")
        with self.assertRaises(ValueError):self.run_it()
    def test_no_substance(self):
        self.item["fix"]="TODO"
        self.assertEqual(self.run_it()["status"],"blocked")
    def test_missing_fix(self):
        del self.item["fix"]
        with self.assertRaises(ValueError):self.run_it()

class CLI(Local):
    def check_invalid(self,script,*args,export=False):
        r=subprocess.run([sys.executable,"-IBS" if sys.flags.no_site else "-IB","-X","utf8",str(script),*args],cwd=self.tmp,
                         capture_output=True,timeout=15,encoding="utf8")
        self.assertEqual(r.returncode,2,r.stderr)
        self.assertEqual(r.stdout if export else r.stderr,"")
        msg=r.stderr if export else r.stdout
        self.assertEqual(json.loads(msg)["status"],"invalid")
        self.assertNotIn("private-marker",msg)
    def test_missing_module(self):
        scripts=shutil.copytree(SK,self.tmp/"独立包")/"scripts"
        (scripts/"rfgates.py").unlink()
        self.put("x.csv","fact\nprivate-marker")
        self.check_invalid(scripts/"rfcheck.py","doctor")
        self.check_invalid(scripts/"rfcheck.py","journal","--root",".","x.csv")
    def test_missing_startup_module(self):
        scripts=shutil.copytree(SK,self.tmp/"独立包")/"scripts"
        (scripts/"rfcommon.py").unlink()
        self.check_invalid(scripts/"rfcheck.py","doctor")
        for option in (["--format=csv"],["--format","csv"]):
            self.check_invalid(scripts/"rfcheck.py","grid","--root",".","x.csv","--purpose","exercise",*option,export=True)
    def test_xml_encoding(self):
        with zipfile.ZipFile(self.tmp/"invalid.docx","w") as z:
            z.writestr("word/document.xml",b'<?xml version="1.0" encoding="private-marker"?><doc/>')
        self.check_invalid(SK/"scripts/rfcheck.py","word","--root",".","invalid.docx")
        self.check_invalid(SK/"scripts/rfcheck.py","diff","--root",".","invalid.docx","invalid.docx")
    def test_json_invalid_surrogate(self):
        self.put("bad.json",r'[{"title":"private-marker\ud800","doi":"10.1234/a"}]')
        self.check_invalid(SK/"scripts/rfcheck.py","refs","--root",".","bad.json")
    def run_cli(self,name,file,data):
        p=self.put(file,data)
        result=subprocess.run([sys.executable,"-IBS" if sys.flags.no_site else "-IB","-X","utf8",str(SK/"scripts/rfcheck.py"),name,
                               "--root",str(self.tmp),p.name],capture_output=True,timeout=10,encoding="utf8")
        self.assertEqual(result.stderr,"")
        return result.returncode,json.loads(result.stdout)["status"]
    def test_empty(self):self.assertEqual(self.run_cli("refs","empty.ris",""),(2,"invalid"))
    def test_bad_input(self):self.assertEqual(self.run_cli("review","f.json","{"),(2,"invalid"))
    def test_block(self):self.assertEqual(self.run_cli("journal","f.csv","fact\nJIF 6.4"),(1,"blocked"))
    def test_json_duplicates(self):self.assertEqual(self.run_cli("plan","p.json",'{"operation":1,"operation":2}'),(2,"invalid"))
    def test_plain_if(self):self.assertEqual(self.run_cli("journal","f.csv","fact\ncheck if suitable"),(0,"ok"))


class ReviewEntry(Local):
    def test_review_cli_paths(self):
        data={"document":self.ref("source.md","Title\nGrid verification\nResults"),
              "findings":[dict(area="methods",priority="major",line=2,
                   quote="Grid verification",problem="Missing scale",impact="Ambiguous resolution",
                   fix="Provide dimensions",verify="Compare cell counts")]}
        def run():
            spec=self.put("request.json",data)
            proc=subprocess.run([sys.executable,"-IBS" if sys.flags.no_site else "-IB","-X","utf8",str(SK/"scripts/rfcheck.py"),
                       "review","--root",str(self.tmp),spec.name],encoding="utf8",timeout=20,capture_output=True)
            self.assertFalse(proc.stderr)
            return proc.returncode,json.loads(proc.stdout)
        code,doc=run()
        self.assertEqual((code,doc["status"],doc["findings"],doc["areas"]),(0,"ok",1,["methods"]))
        data["findings"][0]["line"]=3
        code,doc=run()
        self.assertEqual((code,doc["status"],doc["issues"][0]["record"]),(1,"blocked",1))
        data["findings"][0]["line"]=0
        code,doc=run()
        self.assertEqual((code,doc["status"]),(2,"invalid"))

    def test_interpreter_isolation(self):
        probe=subprocess.run([sys.executable,"-IBS" if sys.flags.no_site else "-IB","-X","utf8",str(SK/"scripts/rfcheck.py"),"doctor"],
                             capture_output=True,encoding="utf8",check=True,timeout=20)
        self.assertEqual(json.loads(probe.stdout)["active"]["no_site"],bool(sys.flags.no_site))
