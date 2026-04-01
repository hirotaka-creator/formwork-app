import unittest

from formwork_app import (
    AutoSpacingCalculator,
    HorizontalStabilityChecker,
    LoadCalculator,
    LoadInput,
    Material,
    MemberLoadFactory,
    MemberMaster,
    PropChecker,
    ReportFormatter,
    Section,
    StressCalculator,
    safe_round_down_10mm,
)


class FormworkAppTests(unittest.TestCase):
    def setUp(self):
        self.mat = Material("SS400", 205000, 160, 95, 140)
        self.sec = Section("W200x100", 100, 200)

    def test_safe_round_down(self):
        self.assertEqual(safe_round_down_10mm(309), 300)
        self.assertEqual(safe_round_down_10mm(299), 290)

    def test_member_master_crud(self):
        mm = MemberMaster()
        mm.add_material(self.mat)
        mm.edit_material("SS400", allowable_shear_mpa=100)
        self.assertEqual(mm.materials["SS400"].allowable_shear_mpa, 100)
        mm.delete_material("SS400")
        self.assertNotIn("SS400", mm.materials)

    def test_specified_load_formula(self):
        load = LoadCalculator.calculate(LoadInput(t_mm=180))
        self.assertAlmostEqual(load.w1_kn_m2, 4.32, places=3)
        self.assertAlmostEqual(load.g_total_kn_m2, 4.72, places=3)
        self.assertAlmostEqual(load.w_total_kn_m2, 6.22, places=3)
        self.assertAlmostEqual(load.w_dash_kn_m2, 4.72, places=3)

    def test_auto_spacing_and_checks(self):
        load = LoadCalculator.calculate(LoadInput(t_mm=180))
        auto = AutoSpacingCalculator.auto_design(
            load=load,
            sheathing_section=self.sec,
            sheathing_material=self.mat,
            joist_section=self.sec,
            joist_material=self.mat,
            girder_section=self.sec,
            girder_material=self.mat,
            delta_f_mm=4.0,
            allowable_load_n=100000,
        )
        self.assertGreater(auto.joist_spacing_mm, 0)
        self.assertGreater(auto.girder_spacing_mm, 0)
        self.assertGreater(auto.prop_spacing_mm, 0)

        sheathing_load = MemberLoadFactory.sheathing(load, auto.joist_spacing_mm)
        joist_load = MemberLoadFactory.joist(load, auto.girder_spacing_mm, auto.joist_spacing_mm)
        girder_load = MemberLoadFactory.girder(load, auto.prop_spacing_mm, auto.girder_spacing_mm)

        sheathing = StressCalculator.sheathing_simply_supported(self.sec, self.mat, sheathing_load, delta_f_mm=4.0)
        joist = StressCalculator.joist_or_girder_semi_fixed(self.sec, self.mat, joist_load, delta_f_mm=4.0)
        girder = StressCalculator.joist_or_girder_semi_fixed(self.sec, self.mat, girder_load, delta_f_mm=4.0)
        self.assertTrue(sheathing.ok_bending and sheathing.ok_shear and sheathing.ok_deflection)
        self.assertTrue(joist.ok_bending and joist.ok_shear and joist.ok_deflection)
        self.assertTrue(girder.ok_bending and girder.ok_shear and girder.ok_deflection)

        prop = PropChecker.check_with_allowable(load.w_total_kn_m2, auto.girder_spacing_mm, auto.prop_spacing_mm, 100000)
        self.assertTrue(prop.ok_axial)

        stability_low = HorizontalStabilityChecker.check(load.w_total_kn_m2, prop.a_post_m2, 3000, auto.prop_spacing_mm)
        stability_high = HorizontalStabilityChecker.check(load.w_total_kn_m2, prop.a_post_m2, 4000, auto.prop_spacing_mm)
        self.assertIn("任意", stability_low.arrangement_rule)
        self.assertIn("直交2方向", stability_high.arrangement_rule)

        report = ReportFormatter.render(auto, load, sheathing, joist, girder, prop, stability_high, delta_f_mm=4.0)
        self.assertIn("計算書", report)
        self.assertIn("kN", report)


if __name__ == "__main__":
    unittest.main()
