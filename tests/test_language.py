"""English copyediting exercises. No manuscript, private details or network dependencies."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/researchflow-cfd/scripts"))
from rflanguage import compare_text, suggest
from test_phase2 import Local, co
from test_word import BEG, SEP, END, package, Document
from test_word110 import para, run
from test_citations import cite
from xml.sax.saxutils import escape


class ClaimOrder(Local):
    """Keep citation numbers and fields fixed while changing the surrounding text."""
    def check_pair(self, old, new, mode, *, fields=False, mixed=False):
        from test_text110 import F2
        count=len(list(self.tmp.glob("*.json")))
        source,other,out,prior,plan=(str(count)+suffix for suffix in
                                     ("-a.docx","-b.docx","-out.docx","-old.docx",".json"))
        def sample(items,verb):
            body=""
            for n,claim in enumerate(items,1):
                mark=run(f"[{n}]")
                if fields:
                    code=escape(cite((n*101,),f"[{n}]"))
                    mark=BEG+"<w:r><w:instrText>"+code+"</w:instrText></w:r>"+SEP+mark+END
                body+=run(claim+" ")+mark+run(". " if n<len(items) else ".")
            text=para(body)+(para(run("The findings "+verb+" that heating occurred.")) if mixed else "")
            return package(text+para(run("References"))+
                           "".join(para(run(f"[{i}] Test {i*101}.")) for i in range(1,len(items)+1)))
        a=self.put(source,sample(old,"indicates"))
        b=self.put(other,sample(new,"indicate"))
        previous=self.put(prior,package())
        hashes=co.sha(a),co.sha(previous)
        edits=[dict(paragraph=1,before=x,after=y,reason="Synthetic edit") for x,y in zip(old,new)]
        if mixed:edits.append(dict(paragraph=2,before="indicates",after="indicate",reason="Agreement"))
        self.put(plan,dict(source_sha256=hashes[0],edits=edits))
        if fields:
            self.assertEqual(F2.invoke(self,"word",source)["citations"]["endnote_records"],len(old))
        compare=F2.invoke(self,"word",source,other)
        preview=F2.invoke(self,"polish",source,"--plan",plan)
        self.assertFalse(preview["written"] or (self.tmp/out).exists())
        actual=F2.invoke(self,"polish",source,"--plan",plan,"--output",out)
        conflict=F2.invoke(self,"polish",source,"--plan",plan,"--output",prior)
        self.assertEqual(hashes,(co.sha(a),co.sha(previous)))
        self.assertEqual(compare["changed_paragraphs"],preview["changed_paragraphs"])
        self.assertEqual(preview["changed_paragraphs"],actual["changed_paragraphs"])
        self.assertEqual(preview["status"],actual["status"])
        change=actual["changed_paragraphs"][0]
        allow=mode=="allow"
        self.assertEqual((compare["status"],actual["status"],actual["written"],(self.tmp/out).exists()),
                         ("review" if allow else "blocked","review" if allow else "blocked",allow,allow),change)
        if allow:
            self.assertFalse(change["warnings"]+change["issues"])
            self.assertEqual(conflict["status"],"invalid")
            result=Document.read(self.tmp/out)
            self.assertEqual(result.texts,Document.read(b).texts)
            self.assertEqual(result.skeleton,Document.read(a).skeleton)
            self.assertEqual(result.inventory,Document.read(a).inventory)
            self.assertTrue(actual["protected_xml_equal"])
        else:
            self.assertEqual((conflict["status"],conflict["written"]),("blocked",False))
            self.assertTrue(any("[1]" in msg and mode in msg for msg in change["issues"]),change)

    def test_swap_plain_and_closed_fields(self):
        for a,b in [("Oil displaced water","Water displaced oil"),
                    ("Hydrogen was injected into nitrogen","Nitrogen was injected into hydrogen"),
                    ("Swirling flow stabilized the flame","The flame stabilized swirling flow"),
                    ("Buoyancy damped turbulence","Turbulence damped buoyancy"),
                    ("Argon displaced helium","Helium displaced argon")]:
            for fields,mixed in [(False,False),(False,True),(True,True)]:
                for x,y in [(a,b),(b,a)]:
                    with self.subTest(x=x,fields=fields,mixed=mixed):
                        self.check_pair([x,y],[y,x],"跨论断移引",fields=fields,mixed=mixed)

    def test_direction_with_equal_word_counts(self):
        for a,b in [("Oil displaced water","Water displaced oil"),
                    ("Oil was displaced by water","Water was displaced by oil"),
                    ("Hydrogen was injected into nitrogen","Nitrogen was injected into hydrogen"),
                    ("Heat flowed from copper to brass","Heat flowed from brass to copper"),
                    ("Swirling flow stabilized the flame","The flame stabilized swirling flow")]:
            for x,y in [(a,b),(b,a)]:
                with self.subTest(x=x):
                    self.check_pair([x],[y],"反转",fields=True,mixed=True)

    def test_voice_with_trailing_conditions(self):
        for verb in ("displaced","governed","dominated","suppressed","damped","enhanced"):
            for suffix in (""," in the chamber"," during injection"):
                a="Buoyancy "+verb+" turbulence"+suffix
                b="Turbulence was "+verb+" by buoyancy"+suffix
                for x,y in [(a,b),(b,a)]:
                    with self.subTest(x=x):
                        self.check_pair([x],[y],"allow",fields=True,mixed=True)
        for a,b in [("Argon displaced helium","Helium was displaced by argon"),
                    ("We attributed heating to friction","Heating was attributed to friction"),
                    ("We attribute heating to friction","Heating is attributed to friction"),
                    ("We obtained the results in the tank","The results were obtained in the tank")]:
            for x,y in [(a,b),(b,a)]:
                with self.subTest(x=x):
                    self.check_pair([x],[y],"allow",fields=True,mixed=True)

    def test_causal_direction_without_citations(self):
        for verb in ("governed","dominated","suppressed","damped","enhanced"):
            with self.subTest(verb=verb):
                self.assertTrue(compare_text("Friction "+verb+" heating.",
                                             "Heating "+verb+" friction.")["issues"])
        base="We attributed heating to friction."
        self.assertTrue(compare_text(base,"Friction was attributed to heating.")["issues"])
        self.assertEqual(compare_text(base,"Heating was attributed to friction."),dict(issues=[],warnings=[]))
        self.assertEqual(compare_text("The enhanced model shows improvement.",
                                      "The enhanced model shows an improvement."),dict(issues=[],warnings=[]))

    def test_finite_voice_and_modifier(self):
        for active,passive in [("governs","governed"),("dominates","dominated"),
                               ("suppresses","suppressed"),("damps","damped"),("enhances","enhanced")]:
            with self.subTest(verb=active):
                self.check_pair(["Buoyancy "+active+" turbulence"],
                                ["Turbulence is "+passive+" by buoyancy"],"allow")
        self.check_pair(["Buoyancy strongly damped turbulence"],
                        ["Turbulence was strongly damped by buoyancy"],"allow")
        self.check_pair(["The investigators attribute heating to friction"],
                        ["Heating is attributed to friction by the investigators"],"allow",fields=True)

    def test_modifier_is_not_active_cause(self):
        for prefix in ("A damped mode","The enhanced model","An enhanced formulation"):
            with self.subTest(prefix=prefix):
                self.assertEqual(compare_text(prefix+" was analyzed.",prefix+" was examined."),
                                 dict(issues=[],warnings=[]))

    def test_ambiguous_reordering_or_unsupported_paraphrase(self):
        for a,b in [("We measured drag and lift [1].","We measured lift and drag [1]."),
                    ("See Sec. B. Heating took longer [1].","See Sec. B [1]. Heating took longer."),
                    ("A probe was utilized to measure drag [1].","A probe was used to measure drag [1].")]:
            with self.subTest(a=a):
                risk=compare_text(a,b)
                self.assertFalse(risk["issues"])
                self.assertIn("无法唯一确认引文归属"," ".join(risk["warnings"]))


class Protection(unittest.TestCase):
    def test_non_text(self):
        with self.assertRaises(ValueError):compare_text(None,"Text")
        with self.assertRaises(ValueError):suggest(1)

    def test_identical(self):
        self.assertEqual(compare_text("A B 5 m [1]","A B 5 m [1]"),dict(issues=[],warnings=[]))

    def test_deletion(self):
        self.assertTrue(compare_text("This is the first paragraph.","")["issues"])

    def test_severe_shortening(self):
        r=compare_text("This part describes how the system was set up in detail.","Setup.")
        self.assertTrue(r["warnings"])

    def test_citation_scope(self):
        for a,b in [
            ("Instability was observed [1]. Mixing was studied.",
             "Instability was observed. Mixing was studied [1]."),
            ("The delay was 2.5 ms [1]. The test was repeated.",
             "The delay was 2.5 ms. The test was repeated [1]."),
            ("The jet was studied [1–3]. Other reports [4] concur.",
             "The jet was studied. Other reports [1–3] [4] concur."),
            ("Mixing was enhanced (Smith, 2021). The jet was bent.",
             "Mixing was enhanced. The jet was bent (Smith, 2021)."),
            ("Is this expected [2]? We investigate.",
             "Is this expected? We investigate [2]."),
            ("The volume increased [1]. It oscillated in case A.",
             "The volume increased. It oscillated in case A [1]."),
            ("A volume of 1.5 m³ was obtained [7]. The data agree.",
             "A volume of 1.5 m³ was obtained. The data agree [7]."),
            ("试验结果见文献［1］。后文描述方法。","试验结果见文献。后文描述方法［1］。")
        ]:
            with self.subTest(a=a):self.assertTrue(compare_text(a,b)["issues"])

    def test_no_abbreviation_split(self):
        for a,b in [
            ("Fig. 2 shows the flow [1].","Figure 2 shows the flow [1]."),
            ("Eqs. (4) and (6) give the flux [1].","Equations (4) and (6) give the flux [1]."),
            ("The result, e.g., 0.5, is expected [9].","The result, for example, 0.5, is expected [9]."),
            ("The inlet (i.e. the opening) is shown [2].","The inlet (that is, the opening) is shown [2]."),
            ("Finch et al. [1] reported this.","Finch and colleagues [1] reported this."),
            ("Dr. Smith reported a value of 1.23 [3].","Smith reported a value of 1.23 [3]."),
            ("This was found by J. Smith [4].","J. Smith found this [4]."),
            ("Smith et al. reported this [1].","Smith and colleagues reported this [1]."),
        ]:
            with self.subTest(a=a):self.assertEqual(compare_text(a,b),dict(issues=[],warnings=[]))

    def test_controls_insert_delete(self):
        for c in ("\u2028","\u2029","\u200c","\u2060","\ufeff","\u00ad","\u202e","\x85","\x00","\n","\t"):
            s="Results: text."
            t=s.replace(" ",c)
            with self.subTest(c=repr(c)):
                self.assertTrue(compare_text(s,t)["issues"])
                self.assertTrue(compare_text(t,s)["issues"])

    def test_control_moved(self):
        self.assertTrue(compare_text("The re\u00adsult.","The res\u00adult.")["issues"])

    def test_unchanged_soft_hyphen(self):
        self.assertFalse(compare_text("These re\u00adsults shows that.","These re\u00adsults show that.")["issues"])

    def test_minor_reorder(self):
        r=compare_text("A 5% increase was observed.","An increase of 5% was observed.")
        self.assertFalse(r["issues"])
        self.assertTrue(r["warnings"])

    def test_grammar(self):
        for x,y in [
                ("At most 5 iterations were needed.","Up to 5 iterations were needed."),
                ("The findings agrees with observations.","The findings agree with observations."),
                ("The data was fitted.","The data were fitted."),
                ("The results shows an increase of 3 mm.","The results show an increase of 3 mm."),
                ("Fig. 8 illustrates the effect.","Figure 8 shows the effect."),
                ("The pressure was 50kPa.","The pressure was 50 kPa."),
                ("Eq. (5) gives the pressure.","Equation (5) gives the pressure."),
                ("The gas volume increased by 5%.","The gas volume rose by 5%."),
                ("The gas velocity decreased.","The gas velocity declined."),
                ("The liquid volume may decrease.","The liquid volume might decrease."),
                ("The pressure increased due to the fact that the gas was hot.",
                 "The pressure increased because the gas was hot."),
                ("We used a VOF model in order to track the interface.",
                 "We used a VOF model to track the interface."),
                ("The results were obtained in 2021 [1, 5–8].","We obtained the results in 2021 [1, 5–8].")]:
            with self.subTest(x=x):
                self.assertEqual(compare_text(x,y),dict(issues=[],warnings=[]))


def block(a,b):
    def test(self):
        r=compare_text(a,b)
        self.assertTrue(r["issues"],(a,b,r))
        json.dumps(r,ensure_ascii=False,allow_nan=False)
    return test


for name,a,b in [
    ("bound_reversal","Velocity was at least 5 m/s.","Velocity was at most 5 m/s."),
    ("bound_approximation","A delay of up to 3 s.","A delay of about 3 s."),
    ("stability","The solution was stable.","The solution was unstable."),
    ("convergence","The model converged.","The model diverged."),
    ("unconverged","The solution was converged.","The solution was unconverged."),
    ("independence","The result was grid-independent.","The result was grid-dependent."),
    ("agreement","The model agrees with data.","The model disagrees with data."),
    ("uniform","The trend is uniform.","The trend is nonuniform."),
    ("precision","0.8520 m","0.852 m"),
    ("digits","3.48%","3.84%"),
    ("percent","3.48%","3.48"),
    ("percent_points","3 percent","3 percentage points"),
    ("per_mille","3‰","3%"),
    ("unit","0.852 mm","0.852 m"),
    ("conversion","852 mm","0.852 m"),
    ("viscosity_unit","0.5 Pa·s","0.5 mPa·s"),
    ("speed_unit","5 m/s","5 m"),
    ("dimension","3 m²","3 m³"),
    ("sign","−2.3 m","2.3 m"),
    ("spaced_minus","- 1 m/s","1 m/s"),
    ("greek","μ = 1","ρ = 1"),
    ("exponent","2×10⁻³ m","2×10³ m"),
    ("statistic","p < 0.05","p > 0.05"),
    ("statistic_equal","p < 0.05","p ≤ 0.05"),
    ("uncertainty_bound","1 ± 0.2","1 + 0.2"),
    ("citation","This was observed [5, 6].","This was observed [5–6]."),
    ("author_year","This was observed (Smith, 2020).","This was observed (Jones, 2020)."),
    ("noun_verb","Changes result in splashing.","Changes are associated with splashing."),
    ("citation_loss","The results [1]","The results 1"),
    ("equation","Equation (1)","Equation (2)"),
    ("reference_object","Figure 3","Table 3"),
    ("panel","Figure 3(a)","Figure 3(b)"),
    ("comparison","A was greater than B.","B was greater than A."),
    ("cases","Case A: 5 m. Case B: 6 m.","Case B: 5 m. Case A: 6 m."),
    ("swapped","1.2 m: 3.15; 2.4 m: 7.21","1.2 m: 7.21; 2.4 m: 3.15"),
    ("relation","The depth rose by 2 m.","The depth rose to 2 m."),
    ("negation","The results did not agree.","The results did agree."),
    ("negative_contraction","The results didn't agree.","The results did agree."),
    ("uncertainty","It may induce instability.","It induces instability."),
    ("extrapolation","It typically rises.","It always rises."),
    ("causality","It is associated with turbulence.","It causes turbulence."),
    ("certainty","The result suggests a correlation.","The result proves a causal link."),
    ("magnitude","The gas velocity was high.","The gas velocity was low."),
    ("trend","The cavity depth rose.","The cavity depth fell."),
    ("reversal","Pressure increased and velocity decreased.","Pressure decreased and velocity increased."),
    ("definition","The average was 15.","The median was 15."),
    ("scope","All cases were tested.","Cases were tested."),
    ("source","The simulation showed a maximum.","The experiment showed a maximum."),
    ("measurement","The value was measured.","The value was predicted."),
    ("kinematic","Kinematic viscosity was used.","Dynamic viscosity was used."),
    ("phase","The gas velocity increased.","The liquid velocity increased."),
    ("physical","The amplitude increased.","The frequency increased."),
    ("formula","The SST k-ω model.","The SST k-ε model."),
    ("model","A VOF model was used.","A LES model was used."),
    ("linkage","Pressure and velocity increased by 3% and 7%.","Velocity and pressure increased by 3% and 7%."),
    ("assignment","Cases A and B were tested.","Cases B and A were tested."),
    ("significant","The depth decreased significantly.","The depth decreased."),
    ("respectively","The values were 3 and 4, respectively.","The values were 3 and 4."),
]:
    setattr(Protection,"test_"+name,block(a,b))


class Candidates(unittest.TestCase):
    def test_unique(self):
        self.assertEqual(suggest("Use X in order to fit A and Y in order to fit B."),[])

    def test_empty(self):
        self.assertEqual(suggest(""),[])

    def test_correct(self):
        self.assertEqual(suggest("The results show that the fan vibrates."),[])

    def test_compound_subject(self):
        self.assertEqual(suggest("Figure 2 and Figure 3 show that the level changes."),[])
        self.assertEqual(suggest("Both p and q indicate the cost."),[])
        self.assertEqual(suggest("We present Fig. 3 strain field data."),[])

    def test_plain_language(self):
        for x,y in [
            ("It should be noted that the surface oscillates at the same frequency in all cases.","The"),
            ("As can be seen in Figure 8, the surface oscillates.","As shown in Figure 8,"),
            ("The model was utilized to calculate the velocity.","was used to"),
            ("The results were found to be equal to 8 m.","were equal to")]:
            with self.subTest(x=x):self.assertEqual(suggest(x)[0]["after"],y)

    def test_severe_compression_not_suggested(self):
        self.assertEqual(suggest("It should be noted that the surface oscillates."),[])

    def test_separate_clause(self):
        s="Here x denotes the mass, and y indicate the force."
        self.assertEqual(suggest(s)[0]["after"],"y indicates")

    def test_fragment(self):
        paragraph="Using a micrometer. We collected the readings."
        self.assertEqual(suggest(paragraph)[0]["after"],"Using a micrometer, we")

    def test_subject(self):
        p="Several sensor were tested in the laboratory."
        self.assertEqual("Several sensors",suggest(p)[0]["after"])

    def test_non_overlapping(self):
        p="The results shows that the doppler shift was used in order to estimate the speed."
        changes=suggest(p)
        self.assertEqual(len(changes),3)
        new=p
        for item in changes:
            self.assertEqual(set(item),{"before","after","reason"})
            self.assertEqual(new.count(item["before"]),1)
            self.assertNotEqual(item["before"],item["after"])
            self.assertGreater(len(item["reason"]),5)
            new=new.replace(item["before"],item["after"])
        self.assertEqual(compare_text(p,new),dict(issues=[],warnings=[]))
        self.assertEqual(suggest(new),[])

    def test_context(self):
        for old,new in [
                ("Figure 6 show that the cavity contracts.","Figure 6 shows that"),
                ("Fig. 3 strain field near the base.","Fig. 3 Strain"),
                ("The purpose of this study is to evaluate the flow.","This study aims to"),
                ("These results indicates that the cavity exists.","These results indicate that"),
                ("The value of k indicate the slope.","k indicates"),
                ("The rise occurred due to the fact that the jet moved.","because"),
                ("In order to study immersion, we used CFD.","To"),
                ("We tested a time dependent model.","time-dependent")]:
            with self.subTest(old=old):
                self.assertEqual(suggest(old)[0]["after"],new)


class PhysicalTerms(unittest.TestCase):
    def check_pair(self,left,right,allowed):
        for old,new in ((left,right),(right,left)):
            with self.subTest(old=old,new=new):
                result=compare_text("The model is "+old+".","The model is "+new+".")
                if allowed:
                    self.assertEqual(result,dict(issues=[],warnings=[]))
                else:
                    self.assertTrue(result["issues"],result)

    def test_assumption_polarity(self):
        for stem in ("adiabatic","isotropic","homogeneous","monotonic","monotone",
                     "axisymmetric","symmetric","laminar","turbulent","linear","linearity",
                     "equilibrium","hydrostatic"):
            for link in ("","-","－"):
                self.check_pair(stem,"non"+link+stem,False)
        self.check_pair("non-axisymmetric","non-symmetric",False)
        self.check_pair("non-axisymmetric","asymmetric",False)
        self.check_pair("adiabatic","diabatic",False)
        self.check_pair("none","nonlinear",False)

    def test_lexical_equivalence(self):
        for stem in ("uniform","dimensional","adiabatic","turbulent","hydrostatic","equilibrium"):
            self.check_pair("non-"+stem,"non"+stem,True)
        for left,right in (("non-steady","transient"),("non-compressible","incompressible"),
                           ("non-adiabatic","diabatic"),("non-isotropic","anisotropic"),
                           ("non-homogeneous","heterogeneous"),("non-convergent","unconverged")):
            self.check_pair(left,right,True)

    def test_non_prefix_order(self):
        from test_text110 import F2
        for stem in ("hydrostatic","isobaric"):
            a=f"{stem.capitalize()} flow was observed upstream. Non-{stem} flow was observed downstream."
            b=f"Non-{stem} flow was observed upstream. {stem.capitalize()} flow was observed downstream."
            for old,new in ((a,b),(b,a)):
                with self.subTest(old=old):
                    case=F2()
                    case.setUp()
                    self.addCleanup(case.doCleanups)
                    case.check_edit(old,new,"reject",mixed=True)
            self.check_pair(a,a.replace("Non-","Non"),True)
        self.check_pair("nonetheless valid","nevertheless valid",True)

    def test_sonic_ranges_and_hyphens(self):
        for link in "-‐‑‒–—－":
            self.check_pair("adiabatic","non"+link+"adiabatic",False)
            self.check_pair("sub"+link+"sonic","super"+link+"sonic",False)
            self.check_pair("trans"+link+"sonic","hyper"+link+"sonic",False)
            for prefix in ("sub","super","trans","hyper"):
                joined="transonic" if prefix=="trans" else prefix+"sonic"
                self.check_pair(prefix+link+"sonic",joined,True)
        self.check_pair("transonic","sonic",False)
        self.check_pair("transonic","turbulent",False)
        self.check_pair("transonic","hydrostatic",False)

    def test_assumption_edit_batch(self):
        from test_text110 import F2
        for left,right,mode in (("adiabatic","non－adiabatic","reject"),
                                ("sub—sonic","super—sonic","reject"),
                                ("hydrostatic","non-hydrostatic","reject"),
                                ("non-uniform","nonuniform","allow"),
                                ("non-dimensional","nondimensional","allow")):
            for old,new in ((left,right),(right,left)):
                with self.subTest(old=old,new=new):
                    case=F2()
                    case.setUp()
                    self.addCleanup(case.doCleanups)
                    case.check_edit("The model is "+old+".","The model is "+new+".",mode,mixed=True)


if __name__=="__main__":unittest.main()
