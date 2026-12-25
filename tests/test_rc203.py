"""Purpose infinitives, causal arguments and the Word write gate."""
import unittest

import test_text110
from rflanguage import suggest


class Purpose(unittest.TestCase):
    def edit(self, before, after, mode):
        case=test_text110.F2()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.check_edit(before,after,mode,mixed=True)

    def test_suggested_contractions_write(self):
        for text,source,target in (
            ("In order to damp ripples, a screen was fitted.","In order to","To"),
            ("We varied the pitch in order to induce swirl.","in order to","to"),
            ("In order to enhance dispersion, we induced mixing.","In order to","To"),
        ):
            with self.subTest(text=text):
                self.assertIn((source,target),[(s["before"],s["after"]) for s in suggest(text)])
                self.edit(text,text.replace(source,target),"allow")

    def test_alternative_purpose_marker(self):
        self.edit("So as to suppress noise, we applied a filter.",
                  "To suppress noise, we applied a filter.","allow")

    def test_purpose_cannot_mask_other_edits(self):
        for verb,change in (
            ("damp","damp peaks"),("promote","promote peaks"),
            ("damp","suppress ripples"),("induce","not induce ripples"),
        ):
            with self.subTest(verb=verb,change=change):
                self.edit(f"In order to {verb} ripples, a screen was fitted.",
                          f"To {change}, a screen was fitted.","reject")
        case=test_text110.TextCLI()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.reject([("In order to suppress noise, a filter was fitted.",
                      "To suppress noise, a sensor was fitted.")])

    def test_purpose_and_independent_grammar(self):
        self.edit("In order to sample the flux, the sensors was reset.",
                  "To sample the flux, the sensors were reset.","allow")

    def test_purpose_preserves_citation_gate(self):
        self.edit("In order to damp ripples [1], a screen was fitted.",
                  "To damp ripples [1], a screen was fitted.","ambiguous")

    def test_unlisted_verb_and_token_boundary(self):
        before="We adjusted the spacing in order to promote diffusion."
        self.edit(before,before.replace("diffusion","mixing"),"reject")
        self.edit(before,before.replace("in order to","into"),"reject")

    def test_roles_and_evidence_strength(self):
        self.edit("Heating enhanced diffusion.","Diffusion enhanced heating.","reject")
        self.edit("Heating was associated with diffusion.","Heating caused diffusion.","reject")


if __name__=="__main__":unittest.main()
