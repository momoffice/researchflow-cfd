"""Unseen synthetic controls for fixed slots, dimension IDs and scope ranges."""
from decimal import Decimal
from test_phase2 import Local, numeric, gates
from test_text110 import TextCLI


class Assignment(Local):
    def diff(self, left, right):
        return numeric.compare(self.put("in.txt", left), self.put("out.txt", right))

    def test_fixed_first_and_last(self):
        for fmt in ("At a tolerance below {}, {}.", "{1}, with a threshold of {0}."):
            for a,b in (("k_4 = 6.7 and r_8 = 4.5","r_8 = 4.5 and k_4 = 6.7"),
                        ("P4 recorded 6.7 and P8 recorded 4.5","P8 recorded 4.5 and P4 recorded 6.7")):
                with self.subTest(fmt=fmt,a=a):
                    d=self.diff(fmt.format("10⁻⁷",a),fmt.format("10^-7",b))
                    self.assertEqual(d["status"],"ok",d)
                    self.assertEqual(d["tokens"],[3,3])

    def test_wrong_bindings_and_moved_boundary(self):
        a="Threshold 0.4, x_7 = 0.3 and z_9 = 0.2."
        for b in ("Threshold 0.4, z_9 = 0.3 and x_7 = 0.2.",
                  "Threshold 0.2, z_9 = 0.4 and x_7 = 0.3.",
                  "Threshold 0.4, z_8 = 0.2 and x_7 = 0.3.",
                  "z_9 = 0.2 and x_7 = 0.3, threshold 0.4.",
                  "Threshold 0.4, z_9 = 0.2 and x_7 < 0.3."):
            self.assertEqual(self.diff(a,b)["status"],"blocked",b)

        for first,last in (("below","above"),("at most","at least"),("less than","greater than"),("<",">")):
            self.assertEqual(self.diff(f"For a limit {first} 0.6, r = 2 and s = 3.",
                                       f"For a limit {last} 0.6, s = 3 and r = 2.")["status"],"blocked")

    def test_unbound_and_nonunique(self):
        for a,b in (("Limit 7, 8 and 9.","Limit 7, 9 and 8."),
                    ("Limit 7, 8, r = 9 and t = 4.","Limit 8, 7, t = 4 and r = 9."),
                    ("Limit 7, r = 9 and r = 4.","Limit 7, r = 4 and r = 9."),
                    ("r = 9, limit 7, t = 4.","t = 4, limit 7, r = 9.")):
            self.assertEqual(self.diff(a,b)["status"],"blocked",b)

    def test_dimension_is_not_a_quantity(self):
        for tag in ("1D","2D","3D","1d","2d","3d"):
            text=f"The {tag} solver used 3 kPa."
            d=self.diff(text,text.replace("3 kPa","3000 Pa"))
            self.assertEqual((d["status"],d["tokens"],d["unknown_units"]),("ok",[1,1],[]))
            self.assertEqual(list(gates._scope_marks(tag)),[("id","dimension",tag.upper())])
            self.assertEqual(numeric.unit_at(tag,1),("",1))
            self.assertEqual(self.diff(text,text.replace(tag,"3D" if tag[0]!="3" else "2D"))["status"],"blocked")

    def test_other_unit_shapes_keep_protection(self):
        for value in ("4D","23D","0.3D","-2D","3D/s","1D·m","2D^2","3D²","1e2D"):
            with self.subTest(value=value):
                self.assertFalse(numeric.SPACE_DIM.search(value))
                self.assertTrue(self.diff(value,value)["unknown_units"])

    def review(self,excerpt,problem,model,other=None,metric="stress"):
        info=dict(checked=dict(model=model,metric=metric),claimed=dict(model=other or model,metric=metric),
                  evidence_kind="study",claim_kind="study")
        finding=dict(area="methods",priority="minor",line=1,quote=excerpt,problem=problem,
                     impact="Interpretation is unclear.",verify="Repeat the analysis.",
                     fix="Add supporting data.",validation=info)
        job=self.put("check.json",dict(document=self.ref("doc.txt",excerpt),findings=[finding]))
        return gates.review(self.tmp,job)

    def test_dimension_in_validation(self):
        text="The stress was recorded."
        for model in ("2D", "3d"):
            self.assertEqual(self.review(text,"Check the stated assumptions.",model)["status"],"ok")
            other="3d" if model=="2D" else "2D"
            for quote,problem,claimed in ((text,"Confirm stress.",other),
                                          (other+" study. "+text,"Confirm stress.",model),
                                          (text,"Check the "+other+" results.",model)):
                self.assertEqual(self.review(quote,problem,model,claimed)["status"],"blocked")

    def test_decimal_range_anchors(self):
        for sep in ("-","–","—"):
            for end in ("","."):
                marks=gates._scope_marks("Parameter 0.07"+sep+"3.84"+end)
                self.assertEqual({k[2] for k in marks},{Decimal("0.07"),Decimal("3.84")})
            metric="factor 0.07"+sep+"3.84"
            excerpt="The factor varied between 0.07 and 3.84."
            self.assertEqual(self.review(excerpt,"Check 0.07 to 3.84.","solver",metric=metric)["status"],"ok")
            self.assertEqual(self.review(excerpt,"Check 0.07 to 3.88.","solver",metric=metric)["status"],"review")
            self.assertEqual(self.review(excerpt.replace("3.84","3.88"),"Check bounds.","solver",metric=metric)["status"],"review")

    def test_signs_and_arithmetic_stay_distinct(self):
        for expr in ("x = 1.40-0.14","1.40 -0.14","1.40−0.14","1.40-0.14 = y","-0.14"):
            self.assertIn(("value","scalar",Decimal("-0.14")),gates._scope_marks(expr))
        for expr in ("2025-04-30","[4-8]","1.4e-9","(-1.23)-(-2.40)"):
            self.assertFalse(list(numeric.intervals(expr,scope=True)))


class WordControls(TextCLI):
    def test_dimension_change_never_writes(self):
        for old,new in (("2D","3D"),("3d","2d")):
            self.reject([(f"The {old} approximation was used.",f"The {new} approximation was used.")])

    def test_active_role_change_never_writes(self):
        self.reject([("Refinement lowered the local error by roughly 7%.",
                      "Refinement lowered the local error to roughly 7%.")])
