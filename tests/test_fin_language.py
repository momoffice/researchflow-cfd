"""Synthetic edit pairs for source compression and independent modifier order."""
import unittest

import test_text110


class LanguageGate(unittest.TestCase):
    def edit(self, before, after, mode):
        # Existing harness compares preview/write, original SHA, copy, OOXML
        # and prior-target safety. Every example gets an empty workspace.
        case=test_text110.F2()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.check_edit(before,after,mode,mixed=True)

    def test_bare_source_and_agreement(self):
        self.edit("The numerical analysis examined predicted force curves that was noisy.",
                  "The numerical analysis examined force curves that were noisy.","allow")

    def test_retained_source_in_paragraph(self):
        self.edit("The experiment ran overnight. These measured values was stable.",
                  "The experiment ran overnight. These values were stable.","allow")

    def test_method_acronym_anchor(self):
        self.edit("In CFD, simulated profiles are available.",
                  "In CFD, profiles are available.","allow")

    def test_source_loss_and_mixed_comparison(self):
        for before,after in (
            ("Predicted force was low.","Force was low."),
            ("The simulation predicted pressure increases.","The simulation pressure increases."),
            ("The experiment compared measured force with predicted force.",
             "The experiment compared force with predicted force."),
            ("The simulation compared simulated drag with analytical drag.",
             "The simulation compared drag with analytical drag."),
            ("The numerical model was checked. We simulated mixing.",
             "The numerical model was checked. We mixing."),
        ):
            with self.subTest(before=before):
                self.edit(before,after,"reject")

    def test_compression_cannot_mask_another_change(self):
        before="In the experiment, measured pressure in air was 8 Pa."
        for after in ("In the experiment, pressure in water was 8 Pa.",
                      "In the experiment, pressure in air was 9 Pa.",
                      "In the experiment, pressure in air was not 8 Pa."):
            with self.subTest(after=after):
                self.edit(before,after,"reject")

    def test_independent_axes(self):
        for before,after in (
            ("Under low inflow, the pressure rose by 5%.",
             "The pressure rose by 5% under low inflow."),
            ("During unsteady forcing, the viscous term was retained.",
             "The viscous term was retained during unsteady forcing."),
            ("With laminar inflow, an implicit scheme ran for 7 s.",
             "An implicit scheme ran for 7 s with laminar inflow."),
        ):
            with self.subTest(before=before):
                self.edit(before,after,"allow")
                self.edit(after,before,"allow")

    def test_contrast_reversals(self):
        for x,y in (("steady","transient"),("compressible","incompressible"),
                    ("laminar","turbulent"),("gas","liquid"),("inlet","outlet"),
                    ("increased","decreased"),("measured","predicted"),
                    ("up","down"),("over","under"),("upper","lower")):
            with self.subTest(x=x,y=y):
                self.edit(f"The first term was {x} while the last was {y}.",
                          f"The first term was {y} while the last was {x}.","reject")

    def test_reassignment_and_roles(self):
        for before,after in (
            ("Velocity influenced density.","Density influenced velocity."),
            ("Velocity rose but pressure fell.","Pressure rose but velocity fell."),
            ("Viscous forcing caused transient heating.","Transient heating caused viscous forcing."),
            ("The turbulent region spans 6 mm and the viscous layer spans 4 mm.",
             "The viscous region spans 6 mm and the turbulent layer spans 4 mm."),
            ("Case A was laminar. Case B was viscous.","Case A was viscous. Case B was laminar."),
            ("The shear was low [1]. Mixing was rapid.","The shear was low. Mixing was rapid [1]."),
        ):
            with self.subTest(before=before):
                self.edit(before,after,"reject")


if __name__=="__main__":unittest.main()
