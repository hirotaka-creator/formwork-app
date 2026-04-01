"""JASS5-style Streamlit calculation sheet for formwork supports.

Run:
    streamlit run ui_streamlit.py
"""

from __future__ import annotations

import streamlit as st

from formwork_app import (
    AutoSpacingCalculator,
    LoadCalculator,
    LoadInput,
    Material,
    MemberLoad,
    MemberLoadFactory,
    PropChecker,
    Section,
    StressCalculator,
)


def ok_badge(ok: bool) -> str:
    return '<span style="color:green;font-weight:700;">OK</span>' if ok else '<span style="color:red;font-weight:700;">NG</span>'


def section_props_text(section: Section, material: Material, kappa: float, delta_f_mm: float) -> str:
    return (
        f"- 材料: {material.name}  \n"
        f"- A = {section.area_mm2:.2f} mm²  \n"
        f"- I = {section.i_mm4:.2f} mm⁴  \n"
        f"- Z = {section.z_mm3:.2f} mm³  \n"
        f"- E = {material.young_modulus_mpa:.2f} N/mm²  \n"
        f"- κ = {kappa:.2f}  \n"
        f"- fb = {material.allowable_bending_mpa:.2f} N/mm²  \n"
        f"- fs = {material.allowable_shear_mpa:.2f} N/mm²  \n"
        f"- δf = {delta_f_mm:.2f} mm"
    )


def render_member_sheet(
    title: str,
    support_kind: str,
    section: Section,
    material: Material,
    load: MemberLoad,
    result,
    m_coeff: int,
    d_coeff: int,
    kappa: float,
    delta_f_mm: float,
):
    st.markdown(f"## ■{title}の検討（{support_kind}）")
    st.markdown(section_props_text(section, material, kappa, delta_f_mm))

    l = load.span_mm
    w = load.w_kn_m
    wd = load.w_dash_kn_m

    m_value = w * l**2 / m_coeff
    q_value = w * l / 2.0
    d_value = d_coeff * wd * l**4 / (384.0 * material.young_modulus_mpa * section.i_mm4)

    st.markdown("### (1) 曲げ")
    st.markdown(f"- 式: M = wL²/{m_coeff},  σ = M/Z")
    st.markdown(f"- 代入: M = {w:.4f} × {l:.2f}² / {m_coeff} = {m_value:.2f} N・mm")
    st.markdown(f"- 結果: σ = {m_value:.2f} / {section.z_mm3:.2f} = **{result.sigma_mpa:.2f} N/mm²**")
    st.markdown(f"- 許容値: fb = {material.allowable_bending_mpa:.2f} N/mm² → {ok_badge(result.ok_bending)}", unsafe_allow_html=True)

    st.markdown("### (2) せん断")
    st.markdown("- 式: Q = wL/2,  τ = κQ/A")
    st.markdown(f"- 代入: Q = {w:.4f} × {l:.2f} / 2 = {q_value:.2f} N")
    st.markdown(f"- 結果: τ = {kappa:.2f} × {q_value:.2f} / {section.area_mm2:.2f} = **{result.tau_mpa:.2f} N/mm²**")
    st.markdown(f"- 許容値: fs = {material.allowable_shear_mpa:.2f} N/mm² → {ok_badge(result.ok_shear)}", unsafe_allow_html=True)

    st.markdown("### (3) たわみ")
    st.markdown(f"- 式: δ = {d_coeff}w'L⁴/(384EI)")
    st.markdown(
        f"- 代入: δ = {d_coeff} × {wd:.4f} × {l:.2f}⁴ / (384 × {material.young_modulus_mpa:.2f} × {section.i_mm4:.2f}) = {d_value:.2f} mm"
    )
    st.markdown(f"- 結果: δ = **{result.deflection_mm:.2f} mm**")
    st.markdown(f"- 許容値: δf = {delta_f_mm:.2f} mm → {ok_badge(result.ok_deflection)}", unsafe_allow_html=True)


st.set_page_config(page_title="型枠支保工 計算書", layout="wide")
st.title("型枠支保工計算書（JASS5コンセプト）")

st.markdown("### ■入力項目")
col_a, col_b = st.columns(2)
with col_a:
    t_mm = st.number_input("スラブ厚 t (mm)", min_value=50.0, max_value=500.0, value=180.0, step=10.0)
    lx_m = st.number_input("床面積 X方向長さ Lx (m)", min_value=1.0, max_value=200.0, value=10.0, step=0.5)
    ly_m = st.number_input("床面積 Y方向長さ Ly (m)", min_value=1.0, max_value=200.0, value=8.0, step=0.5)
with col_b:
    h_mm = st.number_input("支柱高さ H (mm)", min_value=1000.0, max_value=10000.0, value=3000.0, step=100.0)
    girder_dir = st.radio("大引方向", options=["X方向", "Y方向"], horizontal=True)

# simple defaults (generic supports)
sheathing_section = Section("せき板", 1000, 12)
joist_section = Section("根太", 45, 90)
girder_section = Section("大引", 90, 90)

sheathing_mat = Material("合板", 7000, 12, 1.2, 8)
joist_mat = Material("木材", 9000, 13, 1.8, 10)
girder_mat = Material("木材", 9000, 13, 1.8, 10)

kappa = 1.5
delta_f_mm = 4.0
nf_kn = 19.6
allowable_load_n = nf_kn * 1000.0

run = st.button("計算書を作成", type="primary")

if run:
    a_total = lx_m * ly_m

    st.markdown("## ■設計条件")
    st.markdown(
        f"- スラブ厚：{t_mm:.2f} mm  \n"
        f"- X方向長さ：{lx_m:.2f} m  \n"
        f"- Y方向長さ：{ly_m:.2f} m  \n"
        f"- 床面積：{a_total:.2f} m²  \n"
        f"- 支柱高さ：{h_mm:.2f} mm  \n"
        f"- 大引方向：{girder_dir}"
    )

    st.markdown("## ■荷重の設定")
    load = LoadCalculator.calculate(LoadInput(t_mm=t_mm, gamma_c_kn_m3=24.0, g_kn_m2=0.4, p_kn_m2=1.5))
    st.markdown("- γ = 24.00 kN/m³")
    st.markdown("- 型枠自重 = 0.40 kN/m²")
    st.markdown("- 積載荷重 = 1.50 kN/m²")
    st.markdown(f"- w1 = γ×t/1000 = 24.00×{t_mm:.2f}/1000 = **{load.w1_kn_m2:.2f} kN/m²**")
    st.markdown(f"- G = w1 + 0.4 = {load.w1_kn_m2:.2f} + 0.40 = **{load.g_total_kn_m2:.2f} kN/m²**")
    st.markdown(f"- W = G + 1.5 = {load.g_total_kn_m2:.2f} + 1.50 = **{load.w_total_kn_m2:.2f} kN/m²**")
    st.markdown(f"- W' = G = **{load.w_dash_kn_m2:.2f} kN/m²**")

    st.markdown("## ■スパン方向の扱い")
    if girder_dir == "X方向":
        st.markdown("- 大引はX方向に配置")
        st.markdown("- 根太はY方向")
        st.markdown("- 支柱間隔はX方向に影響")
    else:
        st.markdown("- 大引はY方向に配置")
        st.markdown("- 根太はX方向")
        st.markdown("- 支柱間隔はY方向に影響")

    auto = AutoSpacingCalculator.auto_design(
        load=load,
        sheathing_section=sheathing_section,
        sheathing_material=sheathing_mat,
        joist_section=joist_section,
        joist_material=joist_mat,
        girder_section=girder_section,
        girder_material=girder_mat,
        delta_f_mm=delta_f_mm,
        allowable_load_n=allowable_load_n,
        kappa=kappa,
    )

    st.markdown("## ■自動計算（10mm切り下げ）")
    st.markdown(f"- 根太間隔 = **{auto.joist_spacing_mm:.2f} mm**")
    st.markdown(f"- 大引間隔 = **{auto.girder_spacing_mm:.2f} mm**")
    st.markdown(f"- 支柱間隔 = **{auto.prop_spacing_mm:.2f} mm**")

    st.markdown("## ■部材スパン")
    st.markdown(f"- せき板スパン = 根太間隔 = {auto.joist_spacing_mm:.2f} mm")
    st.markdown(f"- 根太スパン = 大引間隔 = {auto.girder_spacing_mm:.2f} mm")
    st.markdown(f"- 大引スパン = 支柱間隔 = {auto.prop_spacing_mm:.2f} mm")

    sheathing_load = MemberLoadFactory.sheathing(load, auto.joist_spacing_mm)
    joist_load = MemberLoadFactory.joist(load, auto.girder_spacing_mm, auto.joist_spacing_mm)
    girder_load = MemberLoadFactory.girder(load, auto.prop_spacing_mm, auto.girder_spacing_mm)

    sheathing_result = StressCalculator.sheathing_simply_supported(sheathing_section, sheathing_mat, sheathing_load, delta_f_mm, kappa)
    joist_result = StressCalculator.joist_or_girder_semi_fixed(joist_section, joist_mat, joist_load, delta_f_mm, kappa)
    girder_result = StressCalculator.joist_or_girder_semi_fixed(girder_section, girder_mat, girder_load, delta_f_mm, kappa)

    render_member_sheet("せき板", "単純支持", sheathing_section, sheathing_mat, sheathing_load, sheathing_result, 8, 5, kappa, delta_f_mm)
    render_member_sheet("根太", "半固定支持", joist_section, joist_mat, joist_load, joist_result, 12, 3, kappa, delta_f_mm)
    render_member_sheet("大引", "半固定支持", girder_section, girder_mat, girder_load, girder_result, 12, 3, kappa, delta_f_mm)

    st.markdown("## ■支柱の検討")
    prop = PropChecker.check_with_allowable(load.w_total_kn_m2, auto.girder_spacing_mm, auto.prop_spacing_mm, allowable_load_n)
    n_kn = prop.n_n / 1000.0
    sf = nf_kn / n_kn if n_kn > 0 else 0.0
    st.markdown(f"- 支柱高さ H = {h_mm:.2f} mm")
    st.markdown(
        f"- A_post = 大引間隔×支柱間隔 = ({auto.girder_spacing_mm/1000:.3f})×({auto.prop_spacing_mm/1000:.3f}) = {prop.a_post_m2:.3f} m²"
    )
    st.markdown(f"- 軸力 N = W×A_post = {load.w_total_kn_m2:.2f}×{prop.a_post_m2:.3f} = **{n_kn:.2f} kN**")
    st.markdown(f"- 許容支持力 Nf = **{nf_kn:.2f} kN**")
    st.markdown(f"- 安全率 = Nf/N = **{sf:.2f}**")
    st.markdown(f"- 判定: {ok_badge(prop.ok_axial)}", unsafe_allow_html=True)

    st.markdown("## ■水平安定（高さ連動）")
    if h_mm > 3500:
        st.warning("高さ2m以内ごとに水平つなぎを設置")
    else:
        st.info("必要に応じて設置")

else:
    st.caption("入力後に「計算書を作成」を押すと、計算書形式で結果を表示します。")
