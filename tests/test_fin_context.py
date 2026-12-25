"""Synthetic context and arithmetic-role checks for free text and Word edits."""
from test_phase2 import Local, numeric
from rfcontext import differences, mentions
from rflanguage import compare_text as edit_risks


class Context(Local):
    def compare(self, before, after):
        return numeric.compare(self.put("before.txt", before), self.put("after.txt", after))

    def test_independent_modifiers(self):
        for phrase in ("the flow was simulated", "the flow was simulated for 6 s"):
            a = "During transient operation, " + phrase + "."
            b = phrase.capitalize() + " during transient operation."
            with self.subTest(phrase=phrase):
                result = self.compare(a, b)
                self.assertEqual(result["status"], "ok", result)
                self.assertEqual(result["context_changes"], [])

    def test_opposed_labels_retain_order(self):
        for x, y in [("total pressure", "dynamic pressure"), ("absolute pressure", "gauge pressure"),
                     ("shaft frequency", "vane-pass frequency"), ("fixed frame", "rotating frame"),
                     ("steady", "transient"), ("time-averaged", "instantaneous"),
                     ("gas phase", "liquid phase"), ("water", "glycerol"),
                     ("upper surface", "lower surface"), ("experimental", "simulated")]:
            with self.subTest(x=x, y=y):
                a = f"The {x} result exceeded the {y} result by 8%."
                b = f"The {y} result exceeded the {x} result by 8%."
                result = self.compare(a, b)
                self.assertNotEqual(result["status"], "ok")
                self.assertTrue(result["context_changes"])
                self.assertTrue(edit_risks(a, b)["issues"])

    def test_counts_and_substitutions(self):
        a = "Water showed a transient response at 8 s."
        for b in ("Water showed a response at 8 s.", "Air showed a transient response at 8 s.",
                  "Water showed a steady response at 8 s.", "Water and water showed a transient response at 8 s."):
            with self.subTest(after=b):
                result = self.compare(a, b)
                self.assertEqual(result["status"], "review")
                self.assertTrue(result["context_changes"])

    def test_multiple_unbound_values(self):
        a = "Water reached 7% and the simulated value reached 4%."
        b = "The simulated value reached 7% and water reached 4%."
        result = self.compare(a, b)
        self.assertTrue(result["context_changes"])
        self.assertNotEqual(result["status"], "ok")

    def test_same_family_order_among_independent_terms(self):
        a, b = (list(mentions(s, 1)) for s in ("water steady air", "steady water air"))
        self.assertEqual(differences(a, b, ambiguous=False), [])
        self.assertTrue(differences(a, b, ambiguous=True))

    def test_active_amount_vs_endpoint(self):
        for verb, direction in [("increased", "上升"), ("raised", "上升"), ("reduces", "下降"),
                                ("lowered", "下降"), ("decreased", "下降")]:
            with self.subTest(verb=verb):
                a = f"The controller {verb} the mean flow rate by nearly 13%."
                b = a.replace(" by ", " to ")
                for left, right, roles in [(a, b, ("幅度", "终值")), (b, a, ("终值", "幅度"))]:
                    result = self.compare(left, right)
                    self.assertEqual(result["status"], "review", result)
                    change = result["context_changes"][0]
                    self.assertEqual([change[k]["label"] for k in ("before", "after")],
                                     [direction + role for role in roles])
                    self.assertTrue(edit_risks(left, right)["issues"])

    def test_object_concepts_remain_visible(self):
        a = "The regulator raised the time-averaged outlet velocity by 3%."
        b = a.replace("time-averaged", "instantaneous")
        self.assertEqual([m[0] for m in mentions(a, 1)], ["上升幅度", "时均", "速度"])
        self.assertTrue(self.compare(a, b)["context_changes"])
        self.assertTrue(edit_risks(a, b)["issues"])

    def test_stop_at_transitions_and_boundaries(self):
        for text in ("The fraction increased from 16% to 29%.",
                     "The valve reduced the flux from 9 to 4.",
                     "The flow decreased, returning to 5%.",
                     "The reduced rate was set to 5%.",
                     "The fraction increased while the level returned to 7%.",
                     "The fraction increased and the level returned to 7%.",
                     "The fraction increased but the level returned to 7%."):
            with self.subTest(text=text):
                self.assertFalse([x for x in mentions(text, 1) if x[0].endswith(("幅度", "终值"))])
        a = "The controller increased the rate from 8% to 10%."
        self.assertEqual(self.compare(a, a.replace("rate", "flow rate"))["status"], "ok")
        b = "The fraction increased and pressure fell to 10%."
        self.assertEqual([x[0] for x in mentions(b, 1)], ["下降终值"])
