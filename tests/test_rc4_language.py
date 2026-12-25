"""Word controls for leading purpose phrases and independent main clauses."""
import test_text110


class PurposeScope(test_text110.TextCLI):
    def test_purpose_and_main_agreement(self):
        for intro,verb,old,new in (
            ("In order to","suppress","was","were"),
            ("So as to","damp","is","are"),
            ("To","enhance","was","were"),
        ):
            with self.subTest(intro=intro):
                case=test_text110.F2()
                case.setUp()
                self.addCleanup(case.doCleanups)
                case.check_edit(f"{intro} {verb} scattering, two shields {old} installed.",
                                f"To {verb} scattering, two shields {new} installed.","allow",mixed=True)

    def test_both_clauses_keep_their_objects(self):
        before="In order to induce rotation, the vanes was tilted."
        for after in ("To induce vibration, the vanes were tilted.",
                      "To induce rotation, the plates were tilted."):
            with self.subTest(after=after):
                self.reject([(before,after)])

    def test_main_causal_reversal(self):
        for predicate in ("caused","led to","resulted in","was observed because of"):
            with self.subTest(predicate=predicate):
                self.reject([(f"In order to enhance transfer, cooling {predicate} expansion.",
                              f"To enhance transfer, expansion {predicate} cooling.")])

        self.reject([("To damp vibration, the load rose because the mount moved.",
                      "To damp vibration, the mount moved because the load rose.")])

    def test_correlation_is_not_causation(self):
        self.reject([("So as to damp vibration, friction was associated with heating.",
                      "To damp vibration, friction caused heating.")])
