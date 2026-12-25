"""Public synthetic exercises for units, text risk and bibliography handling."""
import json
import subprocess
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

from test_phase2 import Local, SK, co, numeric, refs
from test_word import package, Document, MAIN, OMML
import rfcheck
import rflanguage
from rflanguage import compare_text, range_spelling


class TextCLI(Local):
    def cli(self, action, *args):
        result=subprocess.run([sys.executable,"-IBS" if sys.flags.no_site else "-IB","-X","utf8",str(SK/"scripts/rfcheck.py"),
                               action,"--root",str(self.tmp),*args],
                              cwd=self.tmp,capture_output=True,encoding="utf8",timeout=20)
        self.assertEqual(result.stderr,"")
        data=json.loads(result.stdout)
        self.assertEqual(result.returncode,{"ok":0,"review":1,"blocked":1,"invalid":2}[data["status"]])
        return data

    def plan(self, changes):
        body="".join("<w:p><w:r><w:t>"+escape(old)+"</w:t></w:r></w:p>" for old,_ in changes)
        source=self.put("exercise.docx",package(body))
        edits=[dict(paragraph=i,before=x,after=y,reason="Synthetic exercise")
               for i,(x,y) in enumerate(changes,1)]
        digest=co.sha(source)
        self.put("edits.json",dict(source_sha256=digest,edits=edits))
        return source,digest,[source.name,"--plan","edits.json"]

    def reject(self,changes):
        source,digest,args=self.plan(changes)
        target=self.tmp/"forbidden.docx"
        preview=self.cli("polish",*args)
        write=self.cli("polish",*args,"--output",target.name)
        for result in (preview,write):
            self.assertEqual(result["status"],"blocked",result.get("reason"))
            self.assertIs(result["written"],False)
            self.assertTrue(result["issues"])
        self.assertEqual(preview["changed_paragraphs"],write["changed_paragraphs"])
        self.assertFalse(target.exists())
        self.assertEqual(co.sha(source),digest)
        return write


class F2(Local):
    """Run the whole CLI, including JSON and exit codes, in this interpreter."""
    def invoke(self, action, *args):
        argv=["rfcheck.py",action,"--root",str(self.tmp),*args]
        out,err=StringIO(),StringIO()
        with patch.object(sys,"argv",argv),redirect_stdout(out),redirect_stderr(err):
            code=rfcheck.main()
        self.assertEqual(err.getvalue(),"")
        result=json.loads(out.getvalue())
        self.assertEqual(code,{"ok":0,"review":1,"blocked":1,"invalid":2}[result["status"]])
        return result

    def check_edit(self, old, new, mode, *, mixed=False):
        def sample(text):
            lines=([("The results shows improvement." if text==old else "The results show improvement.")]
                   if mixed else [])+[text]
            if "[1]" in old or "[2]" in old:
                lines+=["References","[2] Example." if "[2]" in old else "[1] Example."]
            body="".join("<w:p><w:r><w:t>"+escape(s)+"</w:t></w:r></w:p>" for s in lines)
            return package(body+OMML)
        source=self.put("source.docx",sample(old))
        other=self.put("manual.docx",sample(new))
        target=self.tmp/("batch.docx" if mixed else "new.docx")
        prior=self.put("prior.docx",package())
        digest=co.sha(source)
        prior_digest=co.sha(prior)
        left,right=Document.read(source),Document.read(other)
        n=2 if mixed else 1
        edits=[dict(paragraph=i+1,before=left.texts[i],after=right.texts[i],reason="Synthetic exercise")
               for i in range(n)]
        self.put("plan.json",dict(source_sha256=digest,edits=edits))
        args=(source.name,"--plan","plan.json")
        if "[1]" in old:self.assertEqual(self.invoke("word",source.name)["status"],"ok")
        # Manufacture the second document independently of the write gate.
        check=self.invoke("word",source.name,other.name)
        files=set(self.tmp.iterdir())
        preview=self.invoke("polish",*args)
        self.assertEqual(set(self.tmp.iterdir()),files)
        self.assertIs(preview["written"],False)
        write=self.invoke("polish",*args,"--output",target.name)
        conflict=self.invoke("polish",*args,"--output",prior.name)
        self.assertEqual((co.sha(source),co.sha(prior)),(digest,prior_digest))
        self.assertEqual(check["changed_paragraphs"],preview["changed_paragraphs"])
        for key in ("status","issues","warnings","changed_paragraphs","changed_parts"):
            self.assertEqual(preview[key],write[key],key)
        change=check["changed_paragraphs"][-1]
        self.assertEqual((change["paragraph"],change["before"],change["after"]),(n,old,new))
        statuses=(check["status"],preview["status"],write["status"],write["written"],target.exists())
        if mode=="allow":
            self.assertEqual(statuses,("review","review","review",True,True),change)
            self.assertEqual(conflict["status"],"invalid")
            self.assertFalse(change["issues"]+change["warnings"])
            reread=Document.read(target)
            self.assertEqual((reread.texts,reread.skeleton,reread.inventory),
                             (right.texts,left.skeleton,left.inventory))
            self.assertEqual([k for k in left.hashes if left.hashes[k]!=reread.hashes[k]],[MAIN])
            self.assertEqual(set(left.hashes),set(reread.hashes))
            self.assertEqual(co.sha(target),write["copy_sha256"])
            self.assertTrue(write["protected_xml_equal"])
            self.assertEqual(write["changed_parts"],[MAIN])
            replay=self.invoke("word",source.name,target.name)
            for key in ("status","issues","warnings","changed_paragraphs","changed_parts","protected_xml_equal"):
                self.assertEqual(replay[key],check[key],key)
        else:
            self.assertEqual(statuses,("review" if mode=="ambiguous" else "blocked",
                                       "blocked","blocked",False,False),change)
            self.assertEqual(set(self.tmp.iterdir()),files)
            self.assertEqual((conflict["status"],conflict["written"]),("blocked",False))
            self.assertEqual(conflict["issues"],write["issues"])
            self.assertTrue(change["warnings"] if mode=="ambiguous" else change["issues"])
            if mode in ("moved","ambiguous"):
                reasons=" ".join(change["issues"]+change["warnings"])
                self.assertIn("[2]" if "[2]" in old else "[1]",reasons)
                self.assertIn("论断",reasons)
                if mode=="moved":
                    self.assertIn("→",reasons)
                else:
                    self.assertIn("无法",reasons)

    def check_connectors(self,rows,ratios):
        """One physical edit in each direction. Compare structured and literal paths."""
        def table(lines):
            return "case,metric,value,unit\n\n"+"".join(
                f"A,q{i},{line.replace(' ',',',1)}\n" for i,line in enumerate(lines))
        for reverse in (False,True):
            left,right=zip(*rows)
            if reverse:left,right=right,left
            expected=[Decimal(1)/n if reverse else Decimal(n) for n in ratios]
            a,b=" and ".join(left)," and ".join(right)
            for suffix,x,y in (("txt",a,b),("csv",table(left),table(right))):
                with self.subTest(action=suffix,before=a,after=b):
                    src=self.put("a."+suffix,x)
                    dst=self.put("b."+suffix,y)
                    result=self.invoke("diff",src.name,dst.name)
                    self.assertEqual(result["status"],"blocked" if expected else "ok")
                    if not expected:continue
                    self.assertIn("unit_changes",result)
                    changes=result["unit_changes"]
                    self.assertEqual([Decimal(c["ratio"]) for c in changes],expected)
                    for i,c in enumerate(changes):
                        for side,text,lines in (("before",a,left),("after",b,right)):
                            pos=c[side]
                            self.assertEqual(pos["raw"],lines[i].split(" ",1)[1])
                            if suffix=="txt":
                                self.assertEqual(text[pos["start"]:pos["end"]],pos["raw"])
                            else:
                                self.assertEqual((pos["record"],pos["line"]),(i+1,i+3))
            for mixed in (False,True):
                with self.subTest(action="docx",before=a,after=b,mixed=mixed):
                    with tempfile.TemporaryDirectory(dir=self.tmp) as root, patch.object(self,"tmp",Path(root)):
                        self.check_edit(a,b,"reject",mixed=mixed)
                        pair=self.invoke("word","source.docx","manual.docx")
                        change=pair["changed_paragraphs"][-1]
                    diagnostics=[Decimal(msg.rsplit("单位倍率 ",1)[1])
                                 for msg in change["issues"] if "单位倍率 " in msg]
                    if expected:self.assertEqual(diagnostics,expected)

    def test_unit_connectors_scales(self):
        for old,new,scale in [
            ("5 kJ／(kg K)","5 kJ／(mg K)",1000000),
            ("5 W／(cm² K)","5 W／(mm² K)",100),
            ("5 W∕(cm² K)","5 W∕(mm² K)",100),
            ("5 W/（cm² K）","5 W/（mm² K）",100),
            ("5 kJ×kg⁻¹×K⁻¹","5 kJ×mg⁻¹×K⁻¹",1000000),
            ("5 kg.cm^-3","5 kg.mm^-3",1000),
            ("5 kg．cm^-3","5 kg．mm^-3",1000),
            ("5 kJ＊kg⁻¹＊K⁻¹","5 kJ＊mg⁻¹＊K⁻¹",1000000),
            ("5 kJ/(kg K)","5 kJ/(mg K)",1000000),
            ("5 W/(cm² K)","5 W/(mm² K)",100),
            ("1.2 kg／m³","1.2 kg／cm³",1000000),
            ("0.6 W⁄(m·K)","0.6 W⁄(mm·K)",1000),
            ("0.6 W∕（cm.K）","0.6 W∕（mm.K）",10),
        ]:
            self.check_connectors([(old,new)],[scale])

    def test_unit_connectors_mixed(self):
        self.check_connectors([("1.2 kg／cm³","1.2 kg／mm³"),
                               ("0.6 W⁄(cm·K)","0.6 W⁄(mm·K)")],[1000,10])

    def test_registered_viscosity_dot(self):
        for dot in (".","．"):
            u="mPa"+dot+"s"
            with self.subTest(unit=u):
                self.assertEqual(numeric.unit_at("5 "+u+". Next",1),(u,2+len(u)))
                for a,b in (("5 "+u,"5"),("5","5 "+u)):
                    self.assertEqual(self.invoke("diff",self.put("a.txt",a).name,
                                                 self.put("b.txt",b).name)["status"],"blocked")
                self.check_connectors([("1 Pa.s","1000 "+u)],[])
                self.check_connectors([("5 "+u,"5 Pa.s")],[1000])
        self.assertEqual(numeric.unit_at("5 cells.s",1),("",1))

    def test_unit_connectors_equivalent(self):
        for old,new in [
            ("5 kJ/(kg·K)","5000 J/(kg K)"),("5 kJ·(kg·K)⁻¹","5000 J/(kg K)"),
            ("1.5×10⁻⁵ m² s⁻¹","15 mm²/s"),("1.2 kg/m³","0.0012 g/cm³"),
            ("0.6 kW／(m·K)","600 W/(m·K)"),("1 Pa.s","1000 mPa·s"),
            ("5 kg.cm^-3","5000000 kg/m³"),("5 kJ×kg⁻¹×K⁻¹","5000 J/(kg K)"),
        ]:
            self.check_connectors([(old,new)],[])
        text="The simulations indicates that the density was 1.2 kg／m³."
        self.check_edit(text,text.replace("indicates","indicate"),"allow")

    def test_unit_connectors_offsets_and_unknowns(self):
        for unit in ("kJ／(kg X)","W／(m² K","W／(cm.K","W×(cm² K","W/(","W/（cm² ?）",
                     "kJ/(K·kg)","N×m","kPa⁄m²"):
            with self.subTest(unit=unit):
                text="1 ㎝; 3 ℃ and 5 "+unit
                src=self.put("a.txt",text)
                result=self.invoke("diff",src.name,src.name)
                if unit == "kJ/(K·kg)":
                    self.assertEqual(result["status"],"ok")
                    self.assertEqual(result["unknown_units"],[])
                    dst=self.put("b.txt",text.replace(unit,"kJ/(kg·K)"))
                    self.assertEqual(self.invoke("diff",src.name,dst.name)["status"],"ok")
                    dst=self.put("b.txt",text.replace(unit,"W"))
                    self.assertEqual(self.invoke("diff",src.name,dst.name)["status"],"blocked")
                    header="case,metric,value,unit\nA,q,"
                    csv=self.put("a.csv",header+"5,"+unit)
                    for rhs,expected in [("5000,J/(kg·K)","ok"),("5,J/(kg·K)","blocked")]:
                        alt=self.put("b.csv",header+rhs)
                        self.assertEqual(self.invoke("diff",csv.name,alt.name)["status"],expected)
                    self.check_edit(text,text.replace(unit,"W"),"reject")
                    continue
                self.assertEqual(result["status"],"review")
                self.assertEqual([p["raw"] for p in result["unknown_units"]],[unit,unit])
                for p in result["unknown_units"]:
                    self.assertEqual(text[p["start"]:p["end"]],unit)
                dst=self.put("b.txt",text.replace(unit,"W"))
                self.assertEqual(self.invoke("diff",src.name,dst.name)["status"],"blocked")
                csv=self.put("a.csv","case,metric,value,unit\nA,q,5,"+unit)
                self.assertEqual(self.invoke("diff",csv.name,csv.name)["status"],"invalid")
                self.check_edit(text,text.replace(unit,"W"),"reject")

    def test_unit_connectors_prose_and_dimensions(self):
        for tail in (".",". Next",".Next","．Next"," × 3 m","×3 m"," ×"," × 0.5 m"," / (3 m)"):
            self.assertEqual(numeric.unit_at("5 m"+tail,1),("m",3),tail)
        for text in ("5 m × 3 m","5 m×3 m","5 m. Next, 3 m."):
            self.assertEqual(numeric.extract(text),numeric.extract("5 m; 3 m"))
        self.assertEqual(numeric.extract("5-10 m × 3-5 m"),numeric.extract("5 m; 10 m; 3 m; 5 m"))
        self.assertEqual(numeric.extract("1.5×10⁻⁵ m² s⁻¹"),numeric.extract("1.5e-5 m²/s"))
        self.assertEqual(numeric.unit_at("5 Pa.s. Next",1),("Pa.s",6))

    def test_factor_changes(self):
        for u,v,factor,magnitude in [("kg cm⁻³","kg mm⁻³","cm",1000),
                                     ("kJ/(kg K)","kJ/(mg K)","kg",1000000),
                                     ("W cm⁻² K⁻¹","W mm⁻² K⁻¹","cm",100)]:
            with self.subTest(u=u):
                a,b="5 "+u,"5 "+v
                x,y=numeric.extract(a),numeric.extract(b)
                self.assertEqual((len(x),len(y)),(1,1))
                self.assertEqual(x[0][0][2],y[0][0][2])
                self.assertEqual(y[0][0][3],magnitude*x[0][0][3])
                data=numeric.compare(self.put("a.txt",a),self.put("b.txt",b))
                self.assertEqual((data["status"],data["tokens"]),("blocked",[1,1]))
                details=data["unit_changes"][0]
                self.assertEqual((details["before"]["raw"],details["after"]["raw"]),(u,v))
                self.assertEqual(details["factor_before"],factor)
                self.assertEqual(int(details["ratio"]),magnitude)

    def test_unknown_spans(self):
        for u in ("kPa/m²","kW/x2","Sm³/h","kJ/(kg X)","W x⁻² K⁻¹","N·m","Pa s²"):
            with self.subTest(unit=u):
                line="① 1.2×10⁻³ m; q = 5 "+u+" in tests."
                a=self.put("a.txt",line)
                row=numeric.compare(a,a)
                self.assertEqual(row["status"],"review")
                self.assertEqual(len(row["unknown_units"]),2)
                for side,x in zip(("before","after"),row["unknown_units"]):
                    self.assertEqual((x["side"],x["line"],x["raw"]),(side,1,u))
                    self.assertEqual(line[x["start"]:x["end"]],u)
                b=self.put("b.txt",line.replace(u,"kW/other"))
                self.assertEqual(numeric.compare(a,b)["status"],"blocked")
                csv=self.put("data.csv","case,metric,value,unit\nA,q,5,"+u)
                self.assertEqual(self.invoke("diff",csv.name,csv.name)["status"],"invalid")
        for u in ("W/(m² K","W/","W/(m² K)^2"):
            with self.subTest(u=u):
                s="5 "+u
                self.assertEqual(numeric.unit_at(s,1),(u,len(s)))
                self.assertEqual(numeric.compare(self.put("a.txt",s),self.put("b.txt","5 W"))["status"],"blocked")
                self.assertTrue(compare_text(s,"5 W")["issues"])

    def test_dimensions_and_powers(self):
        for a,b in [("5 kg m−3","5 kg/m³"),("5 kg·m^-3","5 kg/(m³)"),
                    ("1 g cm⁻³","1000 kg/m³"),("1 mg/mm3","1000 kg/m³"),
                    ("1 J kg^-1 K^-1","0.001 kJ/(kg K)"),("1 J/g/K","1 kJ/(kg·K)"),
                    ("1 W/(cm² K)","10000 W m⁻² K⁻¹"),("1 W/(cm K)","100 W/(m·K)"),
                    ("1 W·mm^-2·K^-1","1000000 W/m²/K"),("1 kW/(m2 K)","1000 W/(m²·K)"),
                    ("1 K/min","60 °C/h"),("1 Nm³/min","60 Nm3/h"),("5 Pa s","5000 mPa s"),
                    ("1 ㎝","10 ㎜"),("1 ℃","1 °C"),("1 kJ (kg K)⁻¹","1 kJ/(kg K)")]:
            with self.subTest(a=a,b=b):
                r=numeric.compare(self.put("a.txt",a),self.put("b.txt",b))
                self.assertEqual((r["status"],r["tokens"]),("ok",[1,1]))
        for u in ("W/(m² K)","W/(cm2 K)","kg cm^-3","kg cm⁻³","kPa/m2","W x⁻² K⁻¹"):
            with self.subTest(u=u):
                s="5 "+u+" in 4 cases"
                self.assertEqual(numeric.unit_at(s,1),(u,2+len(u)))
                self.assertEqual(len(numeric.extract(s)),2)
                self.assertEqual(len(rflanguage._anchors(s)["数值、精度、单位或顺序"]),2)
                self.assertEqual([t for key,t in rflanguage._semantics(s)[1] if key=="number"],["5","4"])
        for word in ("cells","cases","in","at"):
            self.assertEqual(numeric.unit_at("5 "+word,1),("",1))
            self.assertEqual(numeric.unit_at("5 kg "+word,1),("kg",4))
        for number in ("−1.2e−3","1.2 × 10⁻³","1.2×10^−3"):
            with self.subTest(number=number):
                a,b=number+" kg cm⁻³",number+" kg mm⁻³"
                self.assertEqual(len(numeric.extract(a)),1)
                self.assertEqual(len(rflanguage._anchors(a)["数值、精度、单位或顺序"]),1)
                self.assertTrue(compare_text(a,b)["issues"])

    def test_hyphen_variants(self):
        for hy in ("-","\u2010","\u2011","\u2012","\u2013"):
            for left,right in [("over-estimates","under-estimates"),("over-predicts","under-predicts"),
                              ("non-uniform","uniform"),("un-converged","converged"),
                              ("quasi-steady","steady"),("non-isothermal","isothermal"),
                              ("non-Newtonian","Newtonian"),("two-phase","three-phase"),
                              ("two-dimensional","three-dimensional"),("2-D","3-D"),
                              ("5th-order","6th-order"),("first-order","second-order")]:
                with self.subTest(hy=hy,left=left):
                    self.assertTrue(compare_text(left.replace("-",hy),right.replace("-",hy))["issues"])
        for rank in "zeroth first second third fourth fifth sixth seventh eighth ninth tenth".split():
            self.assertTrue(compare_text(rank+"-order scheme","order scheme")["issues"],rank)
        self.assertTrue(compare_text("It over‑estimates drag.","It over‑estimates lift.")["issues"])

    def test_citation_context(self):
        for item in ("Tank B.","Chamber A.","Port C.","Configuration D.","Curve B.","Cases A and B."):
            a="Tests used "+item+" Heating took longer [1]."
            b="Tests used "+item[:-1]+" [1]. Heating took longer."
            self.assertTrue(compare_text(a,b)["issues"],item)
        for join in ("; ","；",", whereas ",", while ",", but ",", although ",", however ",", yet "):
            for cite in ("[1]","[1; 2]","(Smith, 2020; Jones, 2021)"):
                a="Mixing was rapid"+join+"heating took longer "+cite+"."
                b="Mixing was rapid "+cite+join+"heating took longer."
                self.assertTrue(compare_text(a,b)["issues"],(join,cite))
        for a,b in [("J. A. Li reported the trend [1].","J. A. Li reported this trend [1]."),
                    ("Heat caused dilation [1].","Dilation was caused by heat [1]."),
                    ("Mixing (first; next) was rapid [1].","Mixing (first, next) was rapid [1]."),
                    ("Mixing was rapid; heating took longer [1].","Mixing was rapid. Heating took longer [1].")]:
            self.assertEqual(compare_text(a,b),dict(issues=[],warnings=[]),(a,b))


def make_f2(old,new,diff,mode):
    def exercise(self):
        a,b=self.put("before.txt",old),self.put("after.txt",new)
        screen=self.invoke("diff",a.name,b.name)
        with self.subTest(action="diff"):
            self.assertEqual(screen["status"],diff)
            if screen["tokens"] == [0, 0]:
                self.assertEqual(screen["numeric_comparison"], "no_numbers_in_either_side")
                self.assertNotIn("一侧无可比较的数字", screen["warnings"])
                if diff == "review":
                    self.assertTrue(screen["warnings"])
        with self.subTest(action="word and polish"):
            self.check_edit(old,new,mode)
        if mode!="allow":
            with self.subTest(action="mixed plan"):
                self.check_edit(old,new,mode,mixed=True)
    return exercise


for tag,old,new,diff,mode in [
    ("U4","5 kg cm⁻³","5 kg mm⁻³","blocked","reject"),
    ("U0","50 Pa/m","50 Pa","blocked","reject"),
    ("U1","5 kg m⁻³","5 kg cm⁻³","blocked","reject"),
    ("U2","5 kJ/(kg K)","5 kJ/(g K)","blocked","reject"),
    ("U3","1,200 cells","1200 cells","ok","reject"),
    ("U5","5 kJ/(kg K)","5 kJ/(mg K)","blocked","reject"),
    ("U6","5 W cm⁻² K⁻¹","5 W mm⁻² K⁻¹","blocked","reject"),
    ("U7","5 kg/m³","5 kg/cm³","blocked","reject"),
    ("U8","1 kJ/(kg·K)","1000 J/(kg·K)","ok","reject"),
    ("U9","Density was 5 kg cm⁻³ [1].","Density was 5 kg mm⁻³ [1].","blocked","reject"),
    ("U10","10-20 mm","10–20 mm","ok","allow"),
    ("W0","The model overestimates mixing time.","The model underestimates mixing time.","review","reject"),
    ("W1","The model over-estimates mixing time.","The model under-estimates mixing time.","review","reject"),
    ("W2","A first‑order scheme was used.","A second‑order scheme was used.","review","reject"),
    ("W3","The flow was two‑phase.","The flow was three‑phase.","review","reject"),
    ("W4","A first-order scheme was used.","A second-order scheme was used.","review","reject"),
    ("W5","The results shows improvement.","The results show improvement.","ok","allow"),
    ("W6","A first‑order scheme [1].","A second‑order scheme [1].","ok","reject"),
    ("W7","The flow was two-phase.","The flow was three-phase.","review","reject"),
    ("C0","Rapid mixing occurred in Vessel B. Heating took longer [1].",
          "Rapid mixing occurred in Vessel B [1]. Heating took longer.","ok","moved"),
    ("C1","Rapid mixing occurred in Tank B. Heating took longer [1].",
          "Rapid mixing occurred in Tank B [1]. Heating took longer.","ok","moved"),
    ("C2","Mixing was rapid; heating took longer [1].","Mixing was rapid [1]; heating took longer.","ok","moved"),
    ("C3","A. Smith reported the results [1].","A. Smith reported these results [1].","ok","allow"),
    ("C4","Mixing was rapid. Heating took longer [1].","Mixing was rapid [1]. Heating took longer.","ok","moved"),
    ("G1","The flow was non‑uniform.","The flow was uniform.","review","reject"),
    ("G2","The solution was un‑converged.","The solution was converged.","review","reject"),
    ("G3","A quasi‑steady model.","A steady model.","review","reject"),
    ("G4","A non‑isothermal solver.","An isothermal solver.","review","reject"),
    ("G5","A non‑Newtonian fluid.","A Newtonian fluid.","review","reject"),
    ("G6","The model over-predicts drag.","The model under-predicts drag.","review","reject"),
    ("G7","A fifth-order WENO scheme.","A sixth-order WENO scheme.","review","reject"),
    ("G8","Pressure was stable, while oscillation occurred in prior tests [2].",
          "Pressure was stable [2], while oscillation occurred in prior tests.","ok","moved"),
    ("B1","h = 5 W/(m² K).","h = 5 W/(cm² K).","blocked","reject"),
    ("B2","h = 5 W/(m2 K).","h = 5 W/(cm2 K).","blocked","reject"),
    ("B3","5 W/(m·K)","5 W/(cm·K)","blocked","reject"),
    ("B4","5 kg/m³","5 kg m⁻³","ok","reject"),
    ("B5","Cases A and B. Heating took longer [1].","Cases A and B [1]. Heating took longer.","ok","moved"),
    ("B6","Mixing was rapid [1]; heating took longer.","Mixing was rapid [1]. Heating took longer.","ok","allow"),
    ("B7","Heating took longer [1].","Mixing took longer [1].","ok","ambiguous"),
    ("B8","The results shows 5 kJ/(kg X).","The results show 5 kJ/(kg X).","review","allow"),
    ("B9","5 kJ/(kg X)","5 kJ/(kg Z)","blocked","reject"),
]:
    setattr(F2,"test_"+tag,make_f2(old,new,diff,mode))


class Units(TextCLI):
    def diff(self,a,b):
        return numeric.compare(self.put("old.txt",a),self.put("new.txt",b))

    def test_units_both_entrypoints(self):
        for a,b in [("50 Pa/m","50 Pa"),("5 K/s","5 K"),("120 Nm3/h","120 Nm3/min"),
                    ("120 Nm³/h","120 Nm³/min"),("50 W/m2","50 kW/m2"),("50 W/m²","50 kW/m²")]:
            with self.subTest(a=a):
                self.put("old.txt",a)
                self.put("new.txt",b)
                result=self.cli("diff","old.txt","new.txt")
                self.assertEqual((result["status"],result["tokens"]),("blocked",[1,1]))
                self.reject([(a,b)])

    def test_dimensional_families(self):
        for whole,equivalent,wrong,incomplete,unknown in [
            ("1 kW/m²","1000 W/m2","1 W/m²","1 kW","1 kW/x2"),
            ("1 kW","1000 W","1 W","1","1 kW/XYZ"),
            ("1 kPa/m","1000 Pa/m","1 Pa/m","1 kPa","1 kPa/m²"),
            ("1 cP","0.001 Pa·s","1 Pa·s","1 Pa","1 Pa·foo"),
            ("1 g/cm³","1000 kg/m³","1 kg/m³","1 g","1 g/XYZ"),
            ("1 kg/s","3.6 t/h","1 kg/h","1 kg","1 kg/shift"),
            ("1 kJ/(kg·K)","1000 J/(kg·K)","1 J/(kg·K)","1 kJ","1 kJ/(kg·T)"),
            ("1 kW/(m·K)","1000 W/(m·K)","1 W/(m·K)","1 kW/m2","1 kW/(m·u)"),
            ("1 K/s","60 °C/min","1 K/min","1 K","1 K/step"),
            ("120 Nm³/h","2 Nm3/min","120 Nm³/min","120 m3/h","120 Sm³/h")]:
            with self.subTest(whole=whole):
                self.assertEqual(self.diff(whole,equivalent)["status"],"ok")
                for changed in (wrong,incomplete):
                    self.assertEqual(self.diff(whole,changed)["status"],"blocked")
                x=self.diff(unknown,unknown)
                self.assertEqual((x["status"],x["tokens"]),("review",[1,1]))
                self.assertIn(unknown.split(" ",1)[1]," ".join(x["warnings"]))
                self.assertEqual(self.diff(whole,unknown)["status"],"blocked")

    def test_pressure_time_and_exponents(self):
        for a,b in [("1 atm","101325 Pa"),("1 bar","1000 mbar"),("1 h","60 min"),
                    ("1 m/s²","1 m/s^2"),("0.001 m","1e-3 m"),("10 NL/s","0.01 Nm3/s")]:
            self.assertEqual(self.diff(a,b)["status"],"ok",(a,b))

    def test_range_shared_unit(self):
        for b in ("10–20 mm","1–2 cm","0.01-0.02 m"):
            self.assertEqual(self.diff("10-20 mm",b)["status"],"ok")
        self.assertEqual(self.diff("-5--2 mm","-0.5–-0.2 cm")["status"],"ok")
        self.assertEqual(self.diff("10-20 mm","1.1–2 cm")["status"],"blocked")
        self.assertTrue(compare_text("10-20 mm","1–2 cm")["issues"])
        self.assertTrue(compare_text("10-20 mm","10.0–20.0 mm")["issues"])

    def test_range_separator_only(self):
        source,digest,args=self.plan([("10-20 mm","10–20 mm")])
        r=self.cli("polish",*args,"--output","new.docx")
        self.assertTrue(r["written"],r)
        self.assertEqual(co.doc_text(self.tmp/"new.docx"),"10–20 mm")
        self.assertEqual(co.sha(source),digest)

    def test_sign_context_and_prose(self):
        for a in ("−20 mm","- 1 m/s","-1e-3 m"):
            b=a[1:].lstrip()
            self.assertEqual(self.diff(a,b)["status"],"blocked")
            self.assertTrue(compare_text(a,b)["issues"])
        for a in ("2024-05-01","[12-13]","1e-3 m","x = 2-3 mm","2 - 3 mm","2−3 mm"):
            self.assertEqual(range_spelling(a),a)
        for word in ("cells","cases","iterations","runs","points","in","at"):
            self.assertEqual(self.diff("1,200 "+word,"1200 "+word)["status"],"ok")

    def test_unknown_unit_structured(self):
        p=self.put("input.csv","case,metric,value,unit\nexercise,q,4,quux")
        self.assertEqual(self.cli("diff",p.name,p.name)["status"],"invalid")


class Meaning(TextCLI):
    statement="A first-order upwind scheme was used for two-phase steady compressible flow."
    safe=("The results shows improved mixing.","The results show improved mixing.")
    unsafe=("Splash was induced by cavity collapse.","Splash induced cavity collapse.")
    def test_dangerous_edits(self):
        for old,new in [
            ("The RANS model overestimates the channel residence time.",
             "The RANS model underestimates the channel residence time."),
            self.unsafe,
            ("The coarse mesh hardly resolves the boundary layer.",
             "The coarse mesh accurately resolves the boundary layer."),
            (self.statement,"A second-order upwind scheme was used for three-phase transient incompressible flow."),
            ("Rapid mixing occurred in Vessel B. Similar phenomena were reported earlier [12].",
             "Rapid mixing occurred in Vessel B [12]. Similar phenomena were reported earlier.")]:
            with self.subTest(old=old):
                result=self.reject([(old,new)])
                self.assertTrue(result["changed_paragraphs"][0]["issues"])

    def test_separate_factors(self):
        for a,b in [("first","second"),("two","three"),("steady","transient"),
                    ("compressible","incompressible")]:
            with self.subTest(word=a):
                self.reject([(self.statement,self.statement.replace(a,b))])

    def test_mixed_and_existing_output(self):
        result=self.reject([self.safe,self.unsafe])
        self.assertEqual(result["changed_paragraphs"][1]["paragraph"],2)
        existing=self.put("prior.docx",package())
        digest=co.sha(existing)
        source,before,args=self.plan([self.safe,self.unsafe])
        data=self.cli("polish",*args,"--output",existing.name)
        self.assertFalse(data["written"])
        self.assertEqual(data["status"],"blocked")
        self.assertEqual((co.sha(existing),co.sha(source)),(digest,before))

    def test_equivalent_rewrites(self):
        pairs=[self.safe,(self.unsafe[0],"Cavity collapse induced splash."),
               ("CFD results in Fig. 2","CFD findings in Fig. 2"),
               ("As can be seen in Table 2","As shown in Table 2"),
               ("A. Smith reported the results [4].","A. Smith reported these results [4]."),
               ("One may conclude that the method works.","We may conclude that the method works.")]
        for x,y in pairs:
            self.assertEqual(compare_text(x,y),dict(issues=[],warnings=[]),(x,y))
        source,before,args=self.plan(pairs)
        result=self.cli("polish",*args,"--output","safe.docx")
        self.assertTrue(result["written"],result)
        self.assertEqual(co.sha(source),before)
        self.assertEqual(co.doc_text(self.tmp/"safe.docx").splitlines(),[p[1] for p in pairs])

    def test_related_contrasts(self):
        for a,b in [("An overprediction of pressure","An underprediction of pressure"),
                    ("The law overestimates speed.","The law overestimates height."),
                    ("We can resolve the interface.","We resolve the interface."),
                    ("A change results in melting.","A change is associated with melting."),
                    ("The inlet flow is viscous.","The inlet flow is inviscid."),
                    ("One phase was present.","Two phases were present."),
                    ("One-dimensional flow","Two-dimensional flow"),
                    ("The particles barely move.","The particles move."),
                    ("Damping was caused by friction.","Damping caused friction."),
                    ("A pulse resulted from a surge.","A pulse resulted in a surge.")]:
            self.assertTrue(compare_text(a,b)["issues"],(a,b))
        for device in ("Case","Model","Vessel","Nozzle","Probe","Section"):
            self.assertTrue(compare_text(f"Flow in {device} B. Prior work [1].",
                                         f"Flow in {device} B [1]. Prior work.")["issues"])

    def test_multiple_clauses(self):
        base="Heat caused dilation; strain resulted from cooling."
        self.assertEqual(compare_text(base,"Dilation was caused by heat; cooling caused strain."),
                         dict(issues=[],warnings=[]))
        self.assertTrue(compare_text(base,"Dilation was caused by heat; strain caused cooling.")["issues"])


class Records(TextCLI):
    good="@article{ok,title={Model},doi={10.1234/model},year=2022}"
    broken="@article{cut,\ntitle={Not finished\n"
    def audit(self,bib):
        return refs.audit([self.put("exercise.bib",bib)])

    def test_months_and_following_fields(self):
        for month in "jan feb mar apr may jun jul aug sep oct nov dec {jan} FEB".split():
            bib=self.good.replace("title=",f"month={month},title=")
            alone=self.audit(bib)
            item=alone["records"][0]
            self.assertEqual((alone["status"],item["title"],item["doi"],item["year"]),
                             ("ok","Model","10.1234/model","2022"))
            mixed=self.audit(self.broken+bib+"\n"+self.good)
            self.assertEqual((mixed["count"],mixed["candidates"]),(3,[[2,3,"same_doi"]]))

    def test_unknown_macro_keeps_following_fields(self):
        for macro in ("unsupported",'"Jan" # unknown',r'unknown # {a, b}'):
            result=self.audit(self.good.replace("title=","month="+macro+",title="))
            item=result["records"][0]
            self.assertEqual((result["status"],item["title"],item["doi"],item["year"]),
                             ("review","Model","10.1234/model","2022"))
            self.assertEqual(item["field_sources"]["unresolved:month"],[macro])

    def test_at_in_fields_and_comments(self):
        for title in ('{Example\n @Fluent(2024R1)}','"Example\n @Fluent(2024R1)"',
                      '{Example\n @article{nested, title={Inner}}}'):
            bib='@article(key,\n title='+title+',\n % @article{fake,title={X}}\n doi={10.1234/model})'
            result=self.audit(bib)
            self.assertEqual((result["count"],result["status"]),(1,"ok"))
            rec=result["records"][0]
            self.assertEqual((rec["location"],rec["end_location"]),(1,5))
            self.assertIn("@",rec["title"])
            mixed=self.audit(self.broken+bib+self.good)
            self.assertEqual(mixed["candidates"],[[2,3,"doi_title_conflict"]])
            self.assertEqual([r["location"] for r in mixed["records"]],[1,3,7])
            self.assertEqual(mixed["records"][0]["end_location"],2)

    def test_bad_record_recovery(self):
        for invalid in (self.broken,'@article{bad,\ntitle="Open title\n',
                        '@article{bad,\ntitle=\n','@article{bad,\ntitle={Finished},\n'):
            mixed=self.audit(invalid+self.good)
            self.assertEqual(mixed["count"],2)
            self.assertEqual(mixed["records"][0]["end_location"],2)
            self.assertEqual((mixed["records"][1]["key"],mixed["records"][1]["location"]),("ok",3))

    def test_doi_original_and_punctuation_candidates(self):
        for end in ".,;:":
            original="10.1234/Model"+end
            bib=self.good.replace("10.1234/model",original)
            alone=self.audit(bib)
            self.assertEqual(alone["status"],"review")
            item=alone["records"][0]
            self.assertEqual(item["raw_dois"],[original])
            self.assertEqual(item["doi"],original.casefold())
            self.assertEqual(item["doi_candidate"],"10.1234/model")
            for title in ("Model","New title"):
                mixed=self.audit(self.broken+bib+"\n"+self.good.replace("Model",title))
                self.assertEqual(mixed["candidates"],[[2,3,"doi_punctuation_candidate"]])
        valid=self.audit(self.good.replace("10.1234/model","10.2001/test(1)"))
        self.assertEqual(valid["status"],"ok")
        self.assertNotIn("doi_candidate",valid["records"][0])

    def test_header_aliases_and_mixed_files(self):
        for name,doi in (("Document Title","DOI"),("Article Title","DI"),("Item Title","DOI")):
            file=self.put("exercise.csv",f"{name},Authors,Publication Year,{doi}\nModel,Example,2022,doi.org/10.1234/model")
            alone=refs.audit([file])
            self.assertEqual(alone["status"],"ok")
            self.assertEqual(alone["records"][0]["year"],"2022")
            self.assertEqual(alone["records"][0]["field_sources"][name.lower()],["Model"])
            other=self.put("exercise.bib",self.broken+self.good)
            result=self.cli("refs",file.name,other.name)
            self.assertEqual(result["candidates"],[[1,3,"same_doi"]])
            self.assertEqual(result["records"][2]["file"],2)

    def test_field_conflicts(self):
        file=self.put("exercise.csv","Title,Document Title,Year,Publication Year,DOI,DI\n"
                      "Model,Methods,2022,2023,10.1234/model,10.1234/methods")
        result=refs.audit([file])
        item=result["records"][0]
        self.assertEqual(result["status"],"review")
        self.assertEqual(item["title_variants"],["Model","Methods"])
        self.assertEqual(item["year_variants"],["2022","2023"])
        self.assertEqual(item["raw_dois"],["10.1234/model","10.1234/methods"])
        self.assertEqual(item["doi"],"")

    def test_link_classification(self):
        pattern="TY  - JOUR\nTI  - Model\nL3  - {}\nER  -\n"
        for link,expected in [("https://example.org/10.1234/model",""),
                              ("dx.doi.org/10.1234/model","10.1234/model"),
                              ("https://doi.org/10.1234%2Fmodel","10.1234/model")]:
            item=refs.audit([self.put("example.ris",pattern.format(link))])["records"][0]
            self.assertEqual(item["doi"],expected)

