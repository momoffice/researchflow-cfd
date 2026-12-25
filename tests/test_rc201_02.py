"""RC2-01/02: engineering quantities and separators, across public entry points."""
from decimal import Decimal
from test_phase2 import Local, numeric, gates
from test_text110 import TextCLI
from rflanguage import compare_text


class Measurements(Local):
    def diff(self,left,right,ext="txt"):
        return numeric.compare(self.put("a."+ext,left),self.put("b."+ext,right))

    def review(self,quote,metric):
        info=dict(checked=dict(model="solver",metric=metric),
                  claimed=dict(model="solver",metric=metric),evidence_kind="data",claim_kind="data")
        item=dict(area="methods",priority="minor",line=1,quote=quote,
                  problem="Check the reported value of "+metric+".",impact="The comparison is unclear.",
                  fix="State the settings.",verify="Repeat the analysis.",validation=info)
        job=self.put("check.json",dict(document=self.ref("source.txt",quote),findings=[item]))
        return gates.review(self.tmp,job)

    def test_length_powers_and_rates(self):
        for unit,e in (("fm",-15),("pm",-12),("nm",-9),("µm",-6),("mm",-3),
                       ("cm",-2),("dm",-1),("m",0),("km",3)):
            for power,symbol in enumerate(("","²","³"),1):
                for rate in ("","/s"):
                    u=unit+symbol+rate
                    with self.subTest(unit=u):
                        [(key,_,_)]=numeric.extract("7 "+u)
                        self.assertEqual(key,("","","length"+str(power)+rate,Decimal(7).scaleb(power*e)))
                        self.assertEqual(self.diff("7 "+u,f"7e{power*e} m{power if power>1 else ''}{rate}")["status"],"ok")

    def test_mass_flux_power_energy_and_time(self):
        for prefix,e in (("f",-15),("p",-12),("n",-9)):
            for unit in ("g","g/s","g/min","g/h","J","W","s"):
                with self.subTest(prefix=prefix,unit=unit):
                    left="9 "+prefix+unit
                    self.assertEqual(self.diff(left,f"9e{e} "+unit)["status"],"ok")
                    self.assertEqual(self.diff(left,"9 "+unit)["status"],"blocked")
        self.assertEqual(self.diff("60 pg/min","1 pg/s")["status"],"ok")
        self.assertEqual(self.diff("3.6 ng/h","1 pg/s")["status"],"ok")

    def test_electron_volt_prefixes(self):
        for u,e in (("meV",-3),("eV",0),("keV",3),("MeV",6),("GeV",9),("TeV",12)):
            result=self.diff("1 "+u,f"1e{e} eV")
            self.assertEqual((result["status"],result["unknown_units"]),("ok",[]))
            self.assertEqual(self.diff("1 "+u,"1 J")["status"],"blocked")
        self.assertEqual(numeric.unit_change("MeV","meV")["ratio"],"0.000000001")

    def test_clock_identity_and_small_lengths(self):
        for value in ("3 pm","10:30 pm","at 3 pm","at 10:30 pm","8 am to 5 pm"):
            r=self.diff(value,value)
            self.assertEqual((r["status"],r["unknown_units"]),("ok",[]))
        for n in ("5","150","0.5","12","13"):
            for suffix in ("","2","³","/s"):
                left=n+" nm"+suffix
                right=n+" pm"+suffix
                r=self.diff(left,right)
                self.assertEqual((r["status"],r["unknown_units"]),("blocked",[]))
                self.assertIn("length",r["added"][0])
                self.assertTrue(compare_text(left,right)["issues"])

    def test_unknown_prefix_never_scalar(self):
        for base in ("m","g","s","mol","rad","sr","cd","lm","lx","bar","kat","eV","l"):
            for p in ("q","z","Y","Q","da"):
                u=p+base
                [(key,_,unit)]=numeric.extract("6 "+u)
                self.assertEqual(unit,u)
                self.assertNotEqual(key[2],"scalar")
                if u not in numeric.UNITS:self.assertEqual(key[2],"unknown:"+u)
            self.assertEqual(self.diff("6 q"+base,"6 z"+base)["status"],"blocked")
        for noun in ("cells","blades","points","samples","elements","cycles","cases","times"):
            self.assertEqual(numeric.extract("9 "+noun)[0][2],"")

    def test_csv_and_review(self):
        for unit,other in (("nm","pm"),("ng","pg"),("pg/h","fg/h"),("ps","fs"),
                           ("nJ","pJ"),("pW","fW"),("MeV","keV")):
            with self.subTest(unit=unit):
                row="case,metric,value,unit\nA,total,"
                left=row+"8,"+unit
                self.assertEqual(self.diff(left,row+"8000,"+other,"csv")["status"],"ok")
                self.assertEqual(self.diff(left,row+"8,"+other,"csv")["status"],"blocked")
                quote="The value was 8 "+unit+"."
                self.assertEqual(self.review(quote,"8000 "+other)["status"],"ok")
                self.assertEqual(self.review(quote,"8 "+other)["status"],"review")

    def test_wave_rates_and_signed_endpoints(self):
        for wave in "~～∼":
            for sep in (wave," "+wave,wave+" ","  "+wave+" ","\t"+wave+"\t"):
                with self.subTest(sep=sep):
                    left="0.25"+sep+"0.75 m/s"
                    r=self.diff(left,"25–75 cm/s")
                    self.assertEqual((r["status"],r["tokens"]),("ok",[2,2]))
                    self.assertEqual(self.diff(left,"26–75 cm/s")["status"],"blocked")
                    self.assertEqual(self.diff("-1e-3"+sep+"2.5e-3 s","-1–2.5 ms")["status"],"ok")
                    self.assertEqual([i[2] for i in numeric.extract("x = "+left)],["m/s","m/s"])
                    self.assertEqual(self.review("Speed: "+left+".","25 cm/s")["status"],"ok")
                    self.assertEqual(self.review("Speed: "+left+".","26 cm/s")["status"],"review")

    def test_wave_scope_and_precision(self):
        for wave in "~～∼":
            interval="Re 0.5 "+wave+" 2.5."
            self.assertEqual([q[0][1] for q in numeric.extract(interval)],["",""])
            marks=gates._scope_marks(interval)
            self.assertEqual(set(marks),{("value","scalar",Decimal(x)) for x in ("0.5","2.5")})
            text="6.0 "+wave+" 8.2 ms"
            self.assertEqual(numeric.range_spelling(text),"6.0–8.2 ms")
            self.assertFalse(any(compare_text(text,"6.0–8.2 ms").values()))
            for modified in ("6–8.2 ms","6.0–8.2 fs","6.0–8.3 ms","6.0–-8.2 ms"):
                self.assertTrue(compare_text(text,modified)["issues"])

    def test_approximation_not_range(self):
        for wave in "~～∼":
            for value in ("5 ms","0.2 m/s","-1e-3 s"):
                text=wave+value
                self.assertEqual(numeric.range_spelling(text),text)
                self.assertFalse(list(numeric.intervals(text,scope=True)))
                [(key,_,unit)]=numeric.extract(text)
                self.assertEqual(key[1],"~")
                self.assertEqual(unit,value.split()[1])
                self.assertEqual(self.diff(text,value)["status"],"blocked")
                self.assertTrue(compare_text(text,value)["issues"])

    def test_minus_stays_arithmetic(self):
        for expr in ("10 - 2 ms","10- 2 ms","10 -2 ms","10−2 ms","x = 10-2 ms","1e-2 ms"):
            self.assertFalse(list(numeric.intervals(expr,scope=True)))
            self.assertEqual(numeric.range_spelling(expr),expr)
            self.assertEqual(self.diff(expr,"10 ~ 2 ms")["status"],"blocked")


class WordQuantities(TextCLI):
    def test_prefix_changes_never_write(self):
        for a,b in (("5 nm","5 pm"),("150 nm","150 pm"),("0.8 nm²/s","0.8 pm²/s"),
                    ("7 ng/min","7 pg/min"),("1 fs","1 ps"),("6 pW","6 fW"),
                    ("4 nJ","4 pJ"),("9 GeV","9 MeV"),("7 qrad","7 zrad")):
            with self.subTest(a=a):
                self.reject([("The reading was "+a+".","The reading was "+b+".")])

    def test_wave_does_not_release_edits(self):
        for a,b in (("～7 ms","7 ms"),("9 - 7 ms","9 ~ 7 ms"),("9 ∼ 17 ms","9 ∼ 17 µs")):
            self.reject([(a,b)])
