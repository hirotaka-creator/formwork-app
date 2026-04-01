from __future__ import annotations

from dataclasses import dataclass, field
from math import floor, sqrt
from typing import Dict, List


MM_PER_M = 1000.0


def safe_round_down_10mm(value_mm: float) -> int:
    """10mm単位で安全側（切り下げ）丸め。"""
    return int(floor(value_mm / 10.0) * 10)


@dataclass
class Material:
    name: str
    young_modulus_mpa: float
    allowable_bending_mpa: float  # fb
    allowable_shear_mpa: float  # fs
    allowable_compression_mpa: float


@dataclass
class Section:
    name: str
    width_mm: float
    height_mm: float

    @property
    def area_mm2(self) -> float:
        return self.width_mm * self.height_mm

    @property
    def z_mm3(self) -> float:
        return self.width_mm * self.height_mm**2 / 6.0

    @property
    def i_mm4(self) -> float:
        return self.width_mm * self.height_mm**3 / 12.0


@dataclass
class MemberMaster:
    materials: Dict[str, Material] = field(default_factory=dict)
    sections: Dict[str, Section] = field(default_factory=dict)

    def add_material(self, material: Material) -> None:
        self.materials[material.name] = material

    def edit_material(self, name: str, **kwargs) -> None:
        mat = self.materials[name]
        for k, v in kwargs.items():
            setattr(mat, k, v)

    def delete_material(self, name: str) -> None:
        self.materials.pop(name, None)

    def add_section(self, section: Section) -> None:
        self.sections[section.name] = section

    def edit_section(self, name: str, **kwargs) -> None:
        sec = self.sections[name]
        for k, v in kwargs.items():
            setattr(sec, k, v)

    def delete_section(self, name: str) -> None:
        self.sections.pop(name, None)


@dataclass
class LoadInput:
    t_mm: float
    gamma_c_kn_m3: float = 24.0
    g_kn_m2: float = 0.4
    p_kn_m2: float = 1.5


@dataclass
class SurfaceLoadResult:
    w1_kn_m2: float
    g_total_kn_m2: float
    w_total_kn_m2: float
    w_dash_kn_m2: float


class LoadCalculator:
    @staticmethod
    def calculate(input_load: LoadInput) -> SurfaceLoadResult:
        w1 = input_load.gamma_c_kn_m3 * input_load.t_mm / MM_PER_M
        g_total = w1 + input_load.g_kn_m2
        w_total = g_total + input_load.p_kn_m2
        return SurfaceLoadResult(w1_kn_m2=w1, g_total_kn_m2=g_total, w_total_kn_m2=w_total, w_dash_kn_m2=g_total)


@dataclass
class MemberLoad:
    span_mm: float
    w_kn_m: float
    w_dash_kn_m: float


@dataclass
class StressResult:
    sigma_mpa: float
    tau_mpa: float
    deflection_mm: float
    ok_bending: bool
    ok_shear: bool
    ok_deflection: bool


class StressCalculator:
    @staticmethod
    def _calc(section: Section, material: Material, load: MemberLoad, m_coeff: float, d_coeff: float, kappa: float, delta_f_mm: float) -> StressResult:
        l = load.span_mm
        m_nmm = load.w_kn_m * l**2 / m_coeff
        q_n = load.w_kn_m * l / 2.0
        d_mm = d_coeff * load.w_dash_kn_m * l**4 / (384.0 * material.young_modulus_mpa * section.i_mm4)

        sigma = m_nmm / section.z_mm3
        tau = kappa * q_n / section.area_mm2

        return StressResult(
            sigma_mpa=sigma,
            tau_mpa=tau,
            deflection_mm=d_mm,
            ok_bending=sigma <= material.allowable_bending_mpa,
            ok_shear=tau <= material.allowable_shear_mpa,
            ok_deflection=d_mm <= delta_f_mm,
        )

    @classmethod
    def sheathing_simply_supported(cls, section: Section, material: Material, load: MemberLoad, delta_f_mm: float, kappa: float = 1.5) -> StressResult:
        return cls._calc(section, material, load, m_coeff=8.0, d_coeff=5.0, kappa=kappa, delta_f_mm=delta_f_mm)

    @classmethod
    def joist_or_girder_semi_fixed(cls, section: Section, material: Material, load: MemberLoad, delta_f_mm: float, kappa: float = 1.5) -> StressResult:
        return cls._calc(section, material, load, m_coeff=12.0, d_coeff=3.0, kappa=kappa, delta_f_mm=delta_f_mm)


class MemberLoadFactory:
    @staticmethod
    def sheathing(load: SurfaceLoadResult, joist_spacing_mm: float) -> MemberLoad:
        return MemberLoad(span_mm=joist_spacing_mm, w_kn_m=load.w_total_kn_m2, w_dash_kn_m=load.w_dash_kn_m2)

    @staticmethod
    def joist(load: SurfaceLoadResult, girder_spacing_mm: float, joist_spacing_mm: float) -> MemberLoad:
        spacing_m = joist_spacing_mm / MM_PER_M
        return MemberLoad(span_mm=girder_spacing_mm, w_kn_m=load.w_total_kn_m2 * spacing_m, w_dash_kn_m=load.w_dash_kn_m2 * spacing_m)

    @staticmethod
    def girder(load: SurfaceLoadResult, prop_spacing_mm: float, girder_spacing_mm: float) -> MemberLoad:
        spacing_m = girder_spacing_mm / MM_PER_M
        return MemberLoad(span_mm=prop_spacing_mm, w_kn_m=load.w_total_kn_m2 * spacing_m, w_dash_kn_m=load.w_dash_kn_m2 * spacing_m)


@dataclass
class AutoSpacingResult:
    joist_spacing_mm: int
    girder_spacing_mm: int
    prop_spacing_mm: int
    joist_limit_mm: float
    girder_limit_mm: float
    prop_limit_mm: float
    prop_by_capacity_limit_mm: float


class AutoSpacingCalculator:
    @staticmethod
    def _limit_from_checks(section: Section, material: Material, w_kn_m: float, w_dash_kn_m: float, m_coeff: float, d_coeff: float, kappa: float, delta_f_mm: float) -> float:
        l_bending = sqrt(material.allowable_bending_mpa * section.z_mm3 * m_coeff / w_kn_m)
        l_shear = 2.0 * material.allowable_shear_mpa * section.area_mm2 / (kappa * w_kn_m)
        l_deflection = (delta_f_mm * 384.0 * material.young_modulus_mpa * section.i_mm4 / (d_coeff * w_dash_kn_m)) ** 0.25
        return min(l_bending, l_shear, l_deflection)

    @classmethod
    def calc_joist_spacing(cls, load: SurfaceLoadResult, sheathing_section: Section, sheathing_material: Material, delta_f_mm: float, kappa: float = 1.5) -> int:
        l = cls._limit_from_checks(
            section=sheathing_section,
            material=sheathing_material,
            w_kn_m=load.w_total_kn_m2,
            w_dash_kn_m=load.w_dash_kn_m2,
            m_coeff=8.0,
            d_coeff=5.0,
            kappa=kappa,
            delta_f_mm=delta_f_mm,
        )
        return safe_round_down_10mm(l)

    @classmethod
    def calc_girder_spacing(cls, load: SurfaceLoadResult, joist_spacing_mm: float, joist_section: Section, joist_material: Material, delta_f_mm: float, kappa: float = 1.5) -> int:
        tributary = joist_spacing_mm / MM_PER_M
        l = cls._limit_from_checks(
            section=joist_section,
            material=joist_material,
            w_kn_m=load.w_total_kn_m2 * tributary,
            w_dash_kn_m=load.w_dash_kn_m2 * tributary,
            m_coeff=12.0,
            d_coeff=3.0,
            kappa=kappa,
            delta_f_mm=delta_f_mm,
        )
        return safe_round_down_10mm(l)

    @classmethod
    def calc_prop_spacing(
        cls,
        load: SurfaceLoadResult,
        girder_spacing_mm: float,
        girder_section: Section,
        girder_material: Material,
        delta_f_mm: float,
        allowable_load_n: float,
        kappa: float = 1.5,
    ) -> tuple[int, float, float]:
        tributary = girder_spacing_mm / MM_PER_M
        stress_limit = cls._limit_from_checks(
            section=girder_section,
            material=girder_material,
            w_kn_m=load.w_total_kn_m2 * tributary,
            w_dash_kn_m=load.w_dash_kn_m2 * tributary,
            m_coeff=12.0,
            d_coeff=3.0,
            kappa=kappa,
            delta_f_mm=delta_f_mm,
        )
        prop_limit = allowable_load_n / (load.w_total_kn_m2 * tributary)
        final = safe_round_down_10mm(min(stress_limit, prop_limit))
        return final, stress_limit, prop_limit

    @classmethod
    def auto_design(
        cls,
        load: SurfaceLoadResult,
        sheathing_section: Section,
        sheathing_material: Material,
        joist_section: Section,
        joist_material: Material,
        girder_section: Section,
        girder_material: Material,
        delta_f_mm: float,
        allowable_load_n: float,
        kappa: float = 1.5,
    ) -> AutoSpacingResult:
        joist = cls.calc_joist_spacing(load, sheathing_section, sheathing_material, delta_f_mm, kappa)
        girder = cls.calc_girder_spacing(load, joist, joist_section, joist_material, delta_f_mm, kappa)
        prop, prop_limit, prop_cap_limit = cls.calc_prop_spacing(load, girder, girder_section, girder_material, delta_f_mm, allowable_load_n, kappa)
        return AutoSpacingResult(
            joist_spacing_mm=joist,
            girder_spacing_mm=girder,
            prop_spacing_mm=prop,
            joist_limit_mm=float(joist),
            girder_limit_mm=float(girder),
            prop_limit_mm=prop_limit,
            prop_by_capacity_limit_mm=prop_cap_limit,
        )


@dataclass
class PropCheckResult:
    a_post_m2: float
    n_n: float
    allowable_load_n: float
    ok_axial: bool


class PropChecker:
    @staticmethod
    def check_with_allowable(w_kn_m2: float, girder_spacing_mm: float, prop_spacing_mm: float, allowable_load_n: float) -> PropCheckResult:
        a_post = (girder_spacing_mm / MM_PER_M) * (prop_spacing_mm / MM_PER_M)
        n_n = w_kn_m2 * a_post * 1000.0
        return PropCheckResult(a_post_m2=a_post, n_n=n_n, allowable_load_n=allowable_load_n, ok_axial=n_n <= allowable_load_n)


@dataclass
class HorizontalStabilityResult:
    alpha: float
    mu: float
    h_force_kn: float
    n_vertical_kn: float
    m_overturn_knm: float
    m_resist_knm: float
    friction_kn: float
    arrangement_rule: str


class HorizontalStabilityChecker:
    @staticmethod
    def check(w_kn_m2: float, a_post_m2: float, height_mm: float, prop_spacing_mm: float, alpha: float = 0.03, mu: float = 0.4) -> HorizontalStabilityResult:
        h_force = alpha * w_kn_m2 * a_post_m2
        n_vertical = w_kn_m2 * a_post_m2
        height_m = height_mm / MM_PER_M
        spacing_m = prop_spacing_mm / MM_PER_M

        m_overturn = h_force * height_m
        m_resist = n_vertical * (spacing_m / 2.0)
        friction = mu * n_vertical

        if height_mm <= 3500:
            rule = "H ≤ 3500mm：任意（現場判断）"
        else:
            rule = "H > 3500mm：2m以内ごとに直交2方向設置"

        return HorizontalStabilityResult(
            alpha=alpha,
            mu=mu,
            h_force_kn=h_force,
            n_vertical_kn=n_vertical,
            m_overturn_knm=m_overturn,
            m_resist_knm=m_resist,
            friction_kn=friction,
            arrangement_rule=rule,
        )


class ReportFormatter:
    @staticmethod
    def render(
        auto: AutoSpacingResult,
        load: SurfaceLoadResult,
        sheathing: StressResult,
        joist: StressResult,
        girder: StressResult,
        prop: PropCheckResult,
        stability: HorizontalStabilityResult,
        delta_f_mm: float,
    ) -> str:
        lines: List[str] = [
            "=== 型枠支保工 計算書 ===",
            "[1] 自動計算（10mm切り下げ丸め）",
            f"- 根太間隔: {auto.joist_spacing_mm:.2f} mm",
            f"- 大引間隔: {auto.girder_spacing_mm:.2f} mm",
            f"- 支柱間隔: {auto.prop_spacing_mm:.2f} mm",
            "[2] 荷重",
            f"- w1: {load.w1_kn_m2:.2f} kN/m²",
            f"- G : {load.g_total_kn_m2:.2f} kN/m²",
            f"- W : {load.w_total_kn_m2:.2f} kN/m²",
            f"- W': {load.w_dash_kn_m2:.2f} kN/m²",
            "[3] 判定基準",
            f"- σ ≤ fb, τ ≤ fs, δ ≤ {delta_f_mm:.2f} mm, N ≤ allowable_load_N",
            "[4] 応力判定",
            f"- せき板: σ={sheathing.sigma_mpa:.2f} MPa, τ={sheathing.tau_mpa:.2f} MPa, δ={sheathing.deflection_mm:.2f} mm",
            f"- 根太  : σ={joist.sigma_mpa:.2f} MPa, τ={joist.tau_mpa:.2f} MPa, δ={joist.deflection_mm:.2f} mm",
            f"- 大引  : σ={girder.sigma_mpa:.2f} MPa, τ={girder.tau_mpa:.2f} MPa, δ={girder.deflection_mm:.2f} mm",
            "[5] 支柱判定",
            f"- A_post: {prop.a_post_m2:.2f} m²",
            f"- N: {prop.n_n:.2f} N / Allowable: {prop.allowable_load_n:.2f} N",
            f"- 判定: {'OK' if prop.ok_axial else 'NG'}",
            "[6] 水平安定",
            f"- α: {stability.alpha:.2f}, μ: {stability.mu:.2f}",
            f"- H_force: {stability.h_force_kn:.2f} kN",
            f"- N_vertical: {stability.n_vertical_kn:.2f} kN",
            f"- M_overturn: {stability.m_overturn_knm:.2f} kN·m",
            f"- M_resist: {stability.m_resist_knm:.2f} kN·m",
            f"- F(摩擦): {stability.friction_kn:.2f} kN",
            f"- 配置条件: {stability.arrangement_rule}",
        ]
        return "\n".join(lines)
