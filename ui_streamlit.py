"""Streamlit UI for formwork-app.

Run:
    streamlit run ui_streamlit.py
"""

import streamlit as st

from formwork_app import (
    AutoSpacingCalculator,
    HorizontalStabilityChecker,
    LoadCalculator,
    LoadInput,
    Material,
    MemberLoadFactory,
    PropChecker,
    ReportFormatter,
    Section,
    StressCalculator,
)


st.set_page_config(page_title="型枠支保工 計算UI", layout="wide")
st.title("型枠支保工 自動計算")

MATERIALS = {
    "合板（12mm相当）": {"section": Section("ply12", 1000, 12), "material": Material("ply", 7000, 12, 1.2, 8)},
    "木材（根太）": {"section": Section("joist_45x90", 45, 90), "material": Material("wood", 9000, 13, 1.8, 10)},
    "木材（大引）": {"section": Section("girder_90x90", 90, 90), "material": Material("wood", 9000, 13, 1.8, 10)},
    "鋼材（汎用）": {"section": Section("steel_100x100", 100, 100), "material": Material("steel", 205000, 160, 95, 140)},
}

with st.sidebar:
    st.header("入力条件")
    t_mm = st.number_input("スラブ厚さ t (mm)", min_value=50.0, max_value=500.0, value=180.0, step=10.0)
    x_m = st.number_input("床面積 X方向 (m)", min_value=1.0, max_value=200.0, value=10.0, step=0.5)
    y_m = st.number_input("床面積 Y方向 (m)", min_value=1.0, max_value=200.0, value=8.0, step=0.5)
    h_mm = st.number_input("支柱高さ H (mm)", min_value=1000.0, max_value=10000.0, value=3000.0, step=100.0)

    st.subheader("材料選択")
    sheathing_key = st.selectbox("せき板", list(MATERIALS.keys()), index=0)
    joist_key = st.selectbox("根太", list(MATERIALS.keys()), index=1)
    girder_key = st.selectbox("大引", list(MATERIALS.keys()), index=2)

    delta_f_mm = st.number_input("許容たわみ δf (mm)", min_value=1.0, max_value=30.0, value=4.0, step=0.5)
    allowable_load_n = st.number_input("支柱許容支持力 (N)", min_value=1000.0, max_value=300000.0, value=30000.0, step=500.0)

calc = st.button("自動計算を実行", type="primary")

if calc:
    sheathing = MATERIALS[sheathing_key]
    joist = MATERIALS[joist_key]
    girder = MATERIALS[girder_key]

    load = LoadCalculator.calculate(LoadInput(t_mm=t_mm))
    auto = AutoSpacingCalculator.auto_design(
        load=load,
        sheathing_section=sheathing["section"],
        sheathing_material=sheathing["material"],
        joist_section=joist["section"],
        joist_material=joist["material"],
        girder_section=girder["section"],
        girder_material=girder["material"],
        delta_f_mm=delta_f_mm,
        allowable_load_n=allowable_load_n,
    )

    sheathing_load = MemberLoadFactory.sheathing(load, auto.joist_spacing_mm)
    joist_load = MemberLoadFactory.joist(load, auto.girder_spacing_mm, auto.joist_spacing_mm)
    girder_load = MemberLoadFactory.girder(load, auto.prop_spacing_mm, auto.girder_spacing_mm)

    sheathing_stress = StressCalculator.sheathing_simply_supported(
        sheathing["section"], sheathing["material"], sheathing_load, delta_f_mm
    )
    joist_stress = StressCalculator.joist_or_girder_semi_fixed(joist["section"], joist["material"], joist_load, delta_f_mm)
    girder_stress = StressCalculator.joist_or_girder_semi_fixed(girder["section"], girder["material"], girder_load, delta_f_mm)

    prop = PropChecker.check_with_allowable(load.w_total_kn_m2, auto.girder_spacing_mm, auto.prop_spacing_mm, allowable_load_n)
    stability = HorizontalStabilityChecker.check(load.w_total_kn_m2, prop.a_post_m2, h_mm, auto.prop_spacing_mm)

    floor_area = x_m * y_m

    col1, col2, col3 = st.columns(3)
    col1.metric("根太間隔", f"{auto.joist_spacing_mm:.0f} mm")
    col2.metric("大引間隔", f"{auto.girder_spacing_mm:.0f} mm")
    col3.metric("支柱間隔", f"{auto.prop_spacing_mm:.0f} mm")

    st.subheader("応力度・たわみ・安全判定")
    st.table(
        {
            "部材": ["せき板", "根太", "大引", "支柱"],
            "応力度 σ (MPa)": [f"{sheathing_stress.sigma_mpa:.2f}", f"{joist_stress.sigma_mpa:.2f}", f"{girder_stress.sigma_mpa:.2f}", "-"],
            "せん断 τ (MPa)": [f"{sheathing_stress.tau_mpa:.2f}", f"{joist_stress.tau_mpa:.2f}", f"{girder_stress.tau_mpa:.2f}", "-"],
            "たわみ δ (mm)": [f"{sheathing_stress.deflection_mm:.2f}", f"{joist_stress.deflection_mm:.2f}", f"{girder_stress.deflection_mm:.2f}", "-"],
            "判定": [
                "OK" if (sheathing_stress.ok_bending and sheathing_stress.ok_shear and sheathing_stress.ok_deflection) else "NG",
                "OK" if (joist_stress.ok_bending and joist_stress.ok_shear and joist_stress.ok_deflection) else "NG",
                "OK" if (girder_stress.ok_bending and girder_stress.ok_shear and girder_stress.ok_deflection) else "NG",
                "OK" if prop.ok_axial else "NG",
            ],
        }
    )

    st.subheader("水平安定")
    st.write(f"床面積: {floor_area:.2f} m²")
    st.write(f"H_force = {stability.h_force_kn:.2f} kN")
    st.write(f"N_vertical = {stability.n_vertical_kn:.2f} kN")
    st.write(f"M_overturn = {stability.m_overturn_knm:.2f} kN・m")
    st.write(f"M_resist = {stability.m_resist_knm:.2f} kN・m")
    st.write(f"F = {stability.friction_kn:.2f} kN")
    st.info(stability.arrangement_rule)

    st.subheader("計算書")
    report = ReportFormatter.render(auto, load, sheathing_stress, joist_stress, girder_stress, prop, stability, delta_f_mm)
    st.code(report)
else:
    st.caption("左側の条件を入力し、「自動計算を実行」を押してください。")
