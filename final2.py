import streamlit as st
import pandas as pd

st.set_page_config(page_title="위탁운영사 수수료 시뮬레이터", layout="wide")

BRANCHES = ["대구점", "성남용인점", "김해점"]

REV_BASE = {
    "대구점": 43607,
    "성남용인점": 48136,
    "김해점": 61314,
}

INDIRECT = 8222
VAR_RATE = 0.20  # 변동비 = 매출의 20%

# 구간 정의: (구간 기준 매출, 구간 라벨, 권장수수료(참고))
BANDS = {
    "대구점": [
        (45000, "45,000원 미만", 15500),
        (45000, "45,000 ~ 55,000", 16500),
        (55000, "55,000 ~ 60,000", 17500),
        (60000, "60,000원 이상", 18500),
    ],
    "성남용인점": [
        (45000, "45,000원 미만", 16500),
        (45000, "45,000 ~ 55,000", 17500),
        (55000, "55,000 ~ 60,000", 18500),
        (60000, "60,000원 이상", 19500),
    ],
    "김해점": [
        (60000, "60,000원 미만", 19000),
        (60000, "60,000 ~ 75,000", 21000),
        (65000, "75,000 ~ 85,000", 23000),
        (75000, "85,000원 이상", 25000),
    ],
}


def apply_40_cap(fee: float, revenue: float) -> float:
    return min(fee, revenue * 0.40)


def calc_point(revenue: float, fee_input: float) -> dict:
    """본사 관점(EBITDA) 계산 + 40% 캡 적용"""
    fee_applied = apply_40_cap(float(fee_input), float(revenue))
    var_cost = revenue * VAR_RATE
    ebitda = revenue - fee_applied - var_cost - INDIRECT
    fee_ratio = fee_applied / revenue if revenue else 0.0
    return {
        "fee_applied": fee_applied,
        "var_cost": var_cost,
        "ebitda": ebitda,
        "fee_ratio": fee_ratio,
        "cap_applied": fee_applied < fee_input
    }


def build_fee_by_band(base_fee: float, gaps: list[float], num_bands: int) -> list[float]:
    """
    base_fee: 첫 구간 수수료
    gaps: [gap1, gap2, gap3, ...] (구간 사이 증가액)
    num_bands: 총 구간 수
    반환: 각 구간별 수수료 리스트 길이 = num_bands
    """
    fees = [float(base_fee)]
    for i in range(1, num_bands):
        inc = float(gaps[i - 1]) if (i - 1) < len(gaps) else 0.0
        fees.append(fees[-1] + inc)
    return fees


def make_band_table(branch: str, base_fee: float, gaps: list[float], op_cost: float) -> pd.DataFrame:
    """구간별 표 (본사 EBITDA + 위탁운영사 수익 포함)"""
    bands = BANDS[branch]
    fees = build_fee_by_band(base_fee, gaps, len(bands))

    rows = []
    for (rev, label, _fee_reco), fee_calc in zip(bands, fees):
        out = calc_point(float(rev), float(fee_calc))

        partner_profit = out["fee_applied"] - float(op_cost)

        rows.append({
            "대당 매출": int(rev),
            "구간": label,
            "적용 수수료(40%캡)": int(round(out["fee_applied"])),
            "운영비용(대당)": int(round(op_cost)),
            "위탁운영사 수익(대당)": int(round(partner_profit)),
            "변동비(20%)": int(round(out["var_cost"])),
            "간접비": int(INDIRECT),
            "EBITDA": int(round(out["ebitda"])),
            "수수료율": f"{out['fee_ratio']*100:.1f}%",
            "캡 적용": "Y" if out["cap_applied"] else ""
        })

    return pd.DataFrame(rows)


def current_band_index(branch: str, revenue: float) -> int:
    """현재 매출이 어느 구간에 속하는지 index 반환"""
    idx = 0
    for i, (rev, _label, _reco) in enumerate(BANDS[branch]):
        if revenue <= rev:
            idx = i
            break
        idx = i
    return idx


# -----------------------------
# UI
# -----------------------------
st.title("📊 위탁운영사 수수료 시뮬레이터")

with st.sidebar:
    st.header("수수료 입력 (대당, VAT 제외)")
    st.caption("수수료 구조: 1구간=Base, 이후 구간은 Gap을 누적하여 증가")

    inputs = {}
    for b in BRANCHES:
        st.subheader(b)

        base_default = 15500 if b != "김해점" else 19000
        gap_default = 1500 if b != "김해점" else 2000

        base = st.number_input(
            f"{b} Base(1구간)", min_value=0, value=base_default, step=500
        )

        st.caption("구간 인상(Gap) — 구간 사이 증가액 (3개)")
        g1 = st.number_input(f"{b} Gap1 (1→2구간)", min_value=0, value=gap_default, step=100)
        g2 = st.number_input(f"{b} Gap2 (2→3구간)", min_value=0, value=gap_default, step=100)
        g3 = st.number_input(f"{b} Gap3 (3→4구간)", min_value=0, value=gap_default, step=100)

        st.caption("위탁운영사 운영비용(대당)")
        # 기본값은 일단 15,000으로 두고, 윤지가 필요하면 지점별로 디폴트 바꿔도 됨
        op_cost = st.number_input(f"{b} 운영비용(대당)", min_value=0, value=15000, step=500)

        inputs[b] = (base, [g1, g2, g3], op_cost)

    st.divider()
    st.caption(f"변동비: 매출의 {int(VAR_RATE*100)}% 고정")
    st.caption("수수료 상한: 매출의 40% (자동 캡)")
    st.caption("위탁운영사 수익(대당) = 적용 수수료 - 운영비용")


# -----------------------------
# 요약표: Baseline 기준 (점포별)
# -----------------------------
st.subheader("요약 (Baseline 기준)")

summary_rows = []
for b in BRANCHES:
    base_fee, gaps, op_cost = inputs[b]
    baseline_rev = float(REV_BASE[b])

    idx = current_band_index(b, baseline_rev)

    fee_list = build_fee_by_band(base_fee, gaps, len(BANDS[b]))
    fee_calc = float(fee_list[idx])

    out = calc_point(baseline_rev, fee_calc)

    partner_profit = out["fee_applied"] - float(op_cost)

    summary_rows.append({
        "위탁운영사": b,
        "BASELINE(대당매출)": int(round(baseline_rev)),
        "BASELINE 수수료(적용)": int(round(out["fee_applied"])),
        "운영비용(대당)": int(round(op_cost)),
        "위탁운영사 수익(대당)": int(round(partner_profit)),
        "BASELINE EBITDA": int(round(out["ebitda"])),
        "BASELINE 수수료율": f"{out['fee_ratio']*100:.1f}%",
    })

summary_df = pd.DataFrame(summary_rows)
st.dataframe(summary_df, use_container_width=True, hide_index=True)


# -----------------------------
# 구간별 표 출력
# -----------------------------
st.subheader("구간별 시뮬레이션 (Base + 구간별 Gap 누적)")

st.markdown("## 대구점")
st.dataframe(
    make_band_table("대구점", *inputs["대구점"]),
    use_container_width=True,
    hide_index=True
)

st.markdown("## 성남용인점")
st.dataframe(
    make_band_table("성남용인점", *inputs["성남용인점"]),
    use_container_width=True,
    hide_index=True
)

st.markdown("## 김해점")
st.dataframe(
    make_band_table("김해점", *inputs["김해점"]),
    use_container_width=True,
    hide_index=True
)

st.divider()