"""RC3-01/02: word boundaries, assignment ranges and arithmetic safety."""
from decimal import Decimal
from test_phase2 import Local, gates, numeric
from test_text110 import TextCLI
from rflanguage import compare_text


class QuantityContext(Local):
    def diff(self,a,b):
        return numeric.compare(self.put("left.txt",a),self.put("right.txt",b))

    def test_as_introduces_prose(self):
        for lead in ("as expected","as specified by the protocol","as a reference","as shown in the graph"):
            value="The ratio was set to 1.75"
            for gap in (" ","\t","\u00a0"):
                text=value+gap+lead+"."
                self.assertEqual(numeric.extract(text)[0][2],"")
                r=self.diff(text,lead.capitalize()+", the ratio was set to 1.75.")
                self.assertEqual((r["status"],r["unknown_units"]),("ok",[]),r)
                self.assertEqual(self.diff(text,text.replace("1.75","1.57"))["status"],"blocked")

    def test_as_unit_shapes_stay_protected(self):
        for suffix in ("as"," as"," as/s"," as^-1"," as⁻¹"," as·m"," as s⁻¹"):
            text="12"+suffix
            self.assertTrue(numeric.extract(text)[0][0][2].startswith("unknown:"))
            self.assertTrue(self.diff(text,text)["unknown_units"])
            self.assertEqual(self.diff(text,"12 fs")["status"],"blocked")
            self.assertTrue(compare_text(text,"12")["issues"])

    def test_other_prefixes_and_counts(self):
        for u,v in (("nm","pm"),("ng","pg"),("keV","meV"),("fs","ps"),("ns","µs"),
                    ("µs","ms"),("qs","zs"),("am","pm")):
            a,b=[f"The value was 3 {unit} as predicted." for unit in (u,v)]
            self.assertEqual(self.diff(a,b)["status"],"blocked")
            self.assertTrue(compare_text(a,b)["issues"])
        for value in ("5 cells","120 blades","3 pm","10:30 pm","8 am to 5 pm"):
            r=self.diff(value,value)
            self.assertEqual((r["status"],r["unknown_units"]),("ok",[]))

    def test_assignment_range_both_endpoints(self):
        for sep in ("–","—","~"," ～ ","\t∼\t"):
            for equal in ("="," = "):
                text="τ"+equal+"1.25"+sep+"6.75 ms"
                r=self.diff(text,"τ = 1250 ~ 6750 µs")
                self.assertEqual((r["status"],r["tokens"]),("ok",[2,2]),r)
                self.assertEqual(set(gates._scope_marks(text)),{
                    ("value","time",Decimal("0.00125")),("value","time",Decimal("0.00675"))})
                for alt in ("τ = 1251 ~ 6750 µs","τ = 1250 ~ 6749 µs","τ = 1250 ~ 6750 ns"):
                    self.assertEqual(self.diff(text,alt)["status"],"blocked")

    def test_assignment_anchor_validation(self):
        for sep in ("–","—"):
            text="The setting was T = 2"+sep+"8 ms."
            for value,expected in (("2000 µs","ok"),("8 ms","ok"),("2 µs","review")):
                pair=dict(model="study",metric=value)
                val=dict(checked=pair,claimed=pair,evidence_kind="data",claim_kind="data")
                item=dict(area="methods",priority="minor",line=1,quote=text,
                          problem="Check "+value+".",impact="Boundary unclear.",
                          fix="Specify range.",verify="Read back.",validation=val)
                doc=self.put("check.json",dict(document=self.ref("source.txt",text),findings=[item]))
                self.assertEqual(gates.review(self.tmp,doc)["status"],expected)

    def test_negative_sign_and_subtraction(self):
        for sign in ("-","−"):
            for fmt in ("x = {}5","x={}5 to 10","x = 12{}5 ms","x = 12 {} 5 ms"):
                expr=fmt.format(sign)
                self.assertFalse(list(numeric.intervals(expr,scope=True)))
                self.assertEqual(numeric.range_spelling(expr),expr)
                self.assertIn("-5",[row[1] for row in numeric.extract(expr)])
                self.assertEqual(self.diff(expr,"x = 12–5 ms")["status"],"blocked")
            self.assertEqual(self.diff("x = "+sign+"5","x = 5")["status"],"blocked")
        self.assertEqual(self.diff("T = -4–-2 ms","T = -4000 ~ -2000 µs")["status"],"ok")
        self.assertEqual(self.diff("T = 2e-3—1e-2 s","T = 2 ~ 10 ms")["status"],"ok")


class WordQuantities(TextCLI):
    def test_as_move_keeps_value(self):
        a="The coefficient was 0.36 as expected."
        b="As expected, the coefficient was 0.36."
        src,_,args=self.plan([(a,b)])
        r=self.cli("polish",*args,"--output","pass.docx")
        self.assertEqual((r["written"],r["paragraph_risk_count"],r["issues"]),(True,0,[]))
        self.assertTrue((src.parent/"pass.docx").is_file())
        self.reject([(a,b.replace("0.36","0.63"))])

    def test_assignment_never_masks_arithmetic(self):
        for left,right in (("12-5","12–5"),("12−5","12—5"),("-5","5"),("−5","5"),
                           ("1.0–2.5","1 ~ 2.5"),("1.0—2.5","1.0 ~ 2.6")):
            self.reject([("T = "+left+" ms.","T = "+right+" ms.")])
