"""
企業資本市場選択肢分析AI - 日本市場版 with シミュレーター
"""

import streamlit as st
import anthropic
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
import numpy as np
from datetime import datetime

# ========================================
# 共通設定
# ========================================
TAX_RATE = 30  # 法人実効税率（%）
CLAUDE_MODEL = "claude-sonnet-5-5"  # claude-sonnet-4-20250514 は2026年6月に提供終了

# 業種別ベータ（DCFの株主資本コストで使用）
INDUSTRY_BETA = {
    "製造業": 1.0,
    "IT・ソフトウェア": 1.3,
    "医療・ヘルスケア": 0.9,
    "環境・エネルギー": 1.1,
    "小売・サービス": 0.8,
    "建設・不動産": 1.2,
    "その他": 1.0
}


def ask_claude(prompt: str, max_tokens: int = 4000, effort: str = "low") -> str:
    """Claudeに質問し、回答のテキスト部分だけを返す。

    現行のAnthropic SDK（2.x）では temperature は指定できないため送らない。
    回答の先頭に thinking ブロックが来ることがあるので、text ブロックだけを連結する。
    """
    client = anthropic.Anthropic(api_key=st.secrets["ANTHROPIC_API_KEY"])
    response = client.beta.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=max_tokens,
        output_config={"effort": effort},
        # 安全上の理由で回答が拒否された場合、サーバー側で別モデルに自動で切り替える
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": prompt}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("AIがこの依頼への回答を控えました。入力内容を見直してください。")
    text = "".join(block.text for block in response.content if block.type == "text")
    if not text.strip():
        raise RuntimeError("AIから回答を取得できませんでした。")
    return text


def show_ai_error(e: Exception) -> None:
    """利用者には分かりやすいメッセージを、開発者には詳細を表示する。"""
    st.error("AIコメントを生成できませんでした。しばらくしてから再度お試しください。")
    with st.expander("エラー詳細（開発者向け）"):
        st.code(f"{type(e).__name__}: {e}")


# ページ設定
st.set_page_config(
    page_title="企業資本市場選択肢分析 with シミュレーター",
    page_icon="💼",
    layout="wide"
)

# タイトル
st.title("💼 企業資本市場選択肢分析ツール（日本版）")
st.markdown("""
> **新機能追加！** 📈 各選択肢の3年後をシミュレーションできます
""")

# サイドバー：企業情報入力
with st.sidebar:
    st.header("📊 企業基本情報")
    
    st.subheader("財務状況")
    revenue = st.number_input("年間売上高（百万円）", min_value=0, value=500, step=10)
    profit = st.number_input("経常利益（百万円）", min_value=-100, value=50, step=5)
    growth_rate = st.slider("前年比売上成長率（%）", -50, 200, 15)
    
    st.subheader("企業背景")
    years = st.number_input("設立年数", min_value=1, max_value=100, value=8)
    employees = st.number_input("従業員数", min_value=1, value=30, step=5)
    
    industry = st.selectbox(
        "業種",
        ["製造業", "IT・ソフトウェア", "医療・ヘルスケア", "環境・エネルギー", 
         "小売・サービス", "建設・不動産", "その他"]
    )
    
    location = st.selectbox(
        "本社所在地",
        ["東京都", "大阪府", "愛知県", "福岡県", "神奈川県", 
         "その他関東", "その他関西", "その他地方"]
    )
    
    st.subheader("事業特性")
    rd_ratio = st.slider("研究開発費比率（%）", 0, 50, 5)
    has_patent = st.checkbox("特許または独自技術を保有")
    is_hightech = st.checkbox("高度技術認定企業")
    has_export = st.checkbox("輸出実績あり")
    
    st.subheader("ご希望")
    need_money = st.radio(
        "資金調達の必要性",
        ["必要（急ぎ）", "必要（急がない）", "必要ない（選択肢を知りたい）", "未定"]
    )
    
    funding_amount = st.number_input("資金調達希望額（百万円）", min_value=0, value=100, step=10)
    
    accept_dilution = st.radio(
        "株式希薄化への考え方",
        ["受け入れ可能", "少量なら可（20%未満）", "できれば避けたい", "絶対に経営権は譲れない"]
    )
    
    timeline = st.selectbox(
        "希望期間",
        ["3ヶ月以内", "半年以内", "1年以内", "2〜3年", "急がない"]
    )
    
    priority = st.multiselect(
        "最重視する点（複数選択可）",
        ["資金調達", "経営権維持", "ブランド価値向上", "事業提携先獲得", 
         "経営体制強化", "将来的な上場準備", "事業承継"]
    )

# メイン画面：タブで機能を分割
tab1, tab2, tab3, tab4 = st.tabs(["💰 企業価値算定", "📋 選択肢分析", "📈 シミュレーター", "📊 比較表"])

# ========================================
# タブ1: 企業価値算定（新機能！）
# ========================================
with tab1:
    st.header("💰 あなたの会社は今いくら？")
    st.markdown("""
    複数の算定方法で、御社の企業価値を簡易的に評価します。
    M&Aや資金調達の前に、まず自社の価値を知ることが重要です。
    """)
    
    # 算定に必要な追加情報
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("📊 財務情報（詳細）")
        
        # 基本情報はサイドバーから取得
        st.info(f"""
        **入力済みデータ：**
        - 年間売上：{revenue}百万円
        - 経常利益：{profit}百万円
        - 業種：{industry}
        """)
        
        # 追加情報
        total_assets = st.number_input("総資産（百万円）", min_value=0, value=int(revenue * 1.2), step=10)
        total_liabilities = st.number_input("総負債（百万円）", min_value=0, value=int(revenue * 0.5), step=10)
        depreciation = st.number_input("減価償却費（百万円/年）", min_value=0, value=int(revenue * 0.05), step=1)
        
        interest_bearing_debt = st.number_input(
            "有利子負債（借入金・社債など、百万円）", min_value=0,
            value=int(total_liabilities * 0.5), step=10,
            help="総負債のうち利息がかかるもの。買掛金などは含めない"
        )
        cash = st.number_input("現預金（百万円）", min_value=0, value=int(revenue * 0.1), step=10)

        # 純資産の計算
        net_assets = total_assets - total_liabilities
        st.metric("純資産", f"{net_assets}百万円")

        # 純有利子負債（企業価値→株式価値の調整に使う）
        net_debt = interest_bearing_debt - cash
        st.metric("純有利子負債", f"{net_debt}百万円",
                  help="有利子負債 − 現預金。マイナスなら実質無借金（ネットキャッシュ）")

        # EBITDA計算
        ebitda = profit + depreciation
        st.metric("EBITDA", f"{ebitda}百万円", help="経常利益 + 減価償却費（簡易版）")
    
    with col2:
        st.subheader("⚙️ 算定パラメータ")
        
        # 業種別の標準倍率
        industry_multiples = {
            "製造業": {"per": 15, "pbr": 1.2, "ebitda": 5, "year_buy": 3},
            "IT・ソフトウェア": {"per": 25, "pbr": 3.0, "ebitda": 8, "year_buy": 5},
            "医療・ヘルスケア": {"per": 20, "pbr": 2.0, "ebitda": 7, "year_buy": 4},
            "環境・エネルギー": {"per": 18, "pbr": 1.5, "ebitda": 6, "year_buy": 4},
            "小売・サービス": {"per": 12, "pbr": 1.0, "ebitda": 4, "year_buy": 3},
            "建設・不動産": {"per": 10, "pbr": 0.8, "ebitda": 5, "year_buy": 3},
            "その他": {"per": 15, "pbr": 1.2, "ebitda": 5, "year_buy": 3}
        }
        
        default_multiples = industry_multiples.get(industry, industry_multiples["その他"])
        
        st.markdown(f"**{industry}の標準倍率**")
        
        per_multiple = st.slider(
            "PER（株価収益率）",
            min_value=5, max_value=50, 
            value=default_multiples["per"],
            help="利益の何倍で評価するか"
        )
        
        pbr_multiple = st.slider(
            "PBR（株価純資産倍率）",
            min_value=0.5, max_value=5.0, 
            value=default_multiples["pbr"],
            step=0.1,
            help="純資産の何倍で評価するか"
        )
        
        ebitda_multiple = st.slider(
            "EBITDA倍率",
            min_value=3, max_value=15,
            value=default_multiples["ebitda"],
            help="M&Aでよく使われる"
        )
        
        year_buy_multiple = st.slider(
            "年買法（営業利益の年数）",
            min_value=2, max_value=7,
            value=default_multiples["year_buy"],
            help="中小企業M&Aの実務で一般的"
        )
        
        # DCFの割引率は WACC を積み上げで算出する（数値はすべて変更可能）
        with st.expander("🔧 DCFの前提（割引率＝WACCの積み上げ）"):
            risk_free_rate = st.number_input(
                "リスクフリーレート（%）", 0.0, 5.0, 1.5, 0.1,
                help="日本国債10年利回りの目安。最新の値に更新してください"
            )
            market_risk_premium = st.number_input("マーケットリスクプレミアム（%）", 3.0, 10.0, 6.0, 0.5)
            beta = st.number_input(
                "ベータ", 0.3, 2.5, float(INDUSTRY_BETA.get(industry, 1.0)), 0.1,
                help="業種平均の目安"
            )
            size_premium = st.number_input(
                "サイズプレミアム（%）", 0.0, 10.0, 3.0, 0.5,
                help="小規模企業は上場大企業よりリスクが高いため、株主資本コストに上乗せする"
            )
            specific_premium = st.number_input(
                "非上場・個別リスクプレミアム（%）", 0.0, 10.0, 2.0, 0.5,
                help="株式の売りにくさ、特定の顧客や経営者への依存などを反映"
            )
            pre_tax_cost_of_debt = st.number_input("負債コスト（税引前、%）", 0.0, 10.0, 2.5, 0.1)
            perpetual_growth_rate = st.number_input(
                "永続成長率（%）", -2.0, 4.0,
                round(min(2.0, max(0.0, growth_rate * 0.3)), 1), 0.1,
                help="6年目以降に続くと想定する成長率。日本の長期名目成長率を考えると0〜2%程度が一般的"
            )
            margin_improvement = st.number_input(
                "利益率の改善（%ポイント/年）", -5.0, 5.0, 1.0, 0.5,
                help="予測期間5年間、毎年この幅で利益率が改善すると仮定"
            )
    
    # 算定実行ボタン
    if st.button("🧮 企業価値を算定する", type="primary", width="stretch"):
        
        st.markdown("---")
        st.success("✅ 算定完了！")
        
        # 各手法で算定
        valuations = {}
        
        # 1. PER法（株価収益率法）
        # PERは「税引後」利益に対する倍率なので、経常利益から税金を差し引いてから掛ける
        net_income = profit * (1 - TAX_RATE / 100)
        if net_income > 0:
            valuations['PER法'] = {
                'value': net_income * per_multiple,
                'low': net_income * per_multiple * 0.8,
                'high': net_income * per_multiple * 1.2,
                'formula': f'{profit}百万円 ×（1 − 税率{TAX_RATE}%）× {per_multiple}倍',
                'description': '税引後利益ベースの評価。成長企業向け。',
                'suitable': '✅' if growth_rate > 10 else '△'
            }

        # 2. PBR法（株価純資産倍率法）
        if net_assets > 0:
            valuations['PBR法'] = {
                'value': net_assets * pbr_multiple,
                'low': net_assets * pbr_multiple * 0.8,
                'high': net_assets * pbr_multiple * 1.2,
                'formula': f'{net_assets}百万円 × {pbr_multiple}倍',
                'description': '純資産ベースの評価。安定企業向け。',
                'suitable': '✅'
            }

        # 3. EBITDA倍率法
        # EBITDA × 倍率 は「企業価値（EV）」なので、純有利子負債を引いて株式価値にそろえる
        if ebitda > 0:
            ebitda_equity = ebitda * ebitda_multiple - net_debt
            if ebitda_equity > 0:
                valuations['EBITDA倍率法'] = {
                    'value': ebitda_equity,
                    'low': max(0, ebitda * (ebitda_multiple - 1) - net_debt),
                    'high': ebitda * (ebitda_multiple + 1) - net_debt,
                    'formula': f'{ebitda}百万円 × {ebitda_multiple}倍 − 純有利子負債{net_debt}百万円',
                    'description': 'M&Aで最も一般的。EVから純有利子負債を控除して株式価値に換算。',
                    'suitable': '✅'
                }

        # 4. 年買法（中小企業M&Aの実務）
        time_net_assets = net_assets  # 時価純資産（簡易的には帳簿価額）
        year_buy_value = time_net_assets + (profit * year_buy_multiple)
        if year_buy_value > 0:
            valuations['年買法'] = {
                'value': year_buy_value,
                'low': max(0, time_net_assets + profit * max(1, year_buy_multiple - 1)),
                'high': time_net_assets + profit * (year_buy_multiple + 1),
                'formula': f'{time_net_assets}百万円 + ({profit}百万円 × {year_buy_multiple}年)',
                'description': '日本の中小企業M&Aで実際に使われる方法。',
                'suitable': '✅'
            }

        # 5. DCF法（詳細版）
        # ===== WACC（加重平均資本コスト）の計算 =====
        # 株主資本コスト ＝ CAPM ＋ サイズプレミアム ＋ 非上場・個別リスクプレミアム
        capm_cost = risk_free_rate + beta * market_risk_premium
        cost_of_equity = capm_cost + size_premium + specific_premium
        after_tax_cost_of_debt = pre_tax_cost_of_debt * (1 - TAX_RATE / 100)

        # 資本構成：有利子負債と純資産（簿価）の比率
        if net_assets > 0 and (interest_bearing_debt + net_assets) > 0:
            debt_ratio = interest_bearing_debt / (interest_bearing_debt + net_assets)
        else:
            debt_ratio = 0.3  # 純資産がマイナスの場合の簡易仮定
        equity_ratio = 1 - debt_ratio

        wacc = cost_of_equity * equity_ratio + after_tax_cost_of_debt * debt_ratio

        # ===== 5年間の詳細予測 =====
        # 売上は前年の売上に各年の成長率を掛けて積み上げる（成長率は毎年10%ずつ逓減）
        WORKING_CAPITAL_RATIO = 0.10  # 売上増加額の10%を運転資本の追加投資と仮定
        CAPEX_TO_DEPRECIATION = 1.2   # 設備投資は減価償却費の1.2倍と仮定

        base_margin = (profit / revenue) if revenue > 0 else 0.1
        fcf_projections = []
        pv_fcf_total = 0
        prev_revenue = revenue
        final_year_ebitda = 0

        for year in range(1, 6):
            year_growth = growth_rate * (0.9 ** (year - 1))
            projected_revenue = prev_revenue * (1 + year_growth / 100)

            year_margin = base_margin + (margin_improvement / 100) * year
            year_ebit = projected_revenue * year_margin
            year_nopat = year_ebit * (1 - TAX_RATE / 100)
            year_depreciation = depreciation * (projected_revenue / revenue) if revenue > 0 else depreciation
            year_wc_change = (projected_revenue - prev_revenue) * WORKING_CAPITAL_RATIO
            year_capex = year_depreciation * CAPEX_TO_DEPRECIATION

            year_fcf = year_nopat + year_depreciation - year_wc_change - year_capex
            pv_fcf = year_fcf / ((1 + wacc / 100) ** year)
            pv_fcf_total += pv_fcf
            final_year_ebitda = year_ebit + year_depreciation

            fcf_projections.append({
                'year': year,
                'revenue': projected_revenue,
                'fcf': year_fcf,
                'pv_fcf': pv_fcf
            })
            prev_revenue = projected_revenue

        final_year_fcf = fcf_projections[-1]['fcf']

        def dcf_equity_value_at(w, g):
            """WACC w%・永続成長率 g% のときの株式価値（感度分析・レンジ計算用）"""
            pv_fcf_sum = sum(p['fcf'] / ((1 + w / 100) ** p['year']) for p in fcf_projections)
            if w > g:
                tv = final_year_fcf * (1 + g / 100) / ((w - g) / 100)
            else:
                # WACC ≤ 永続成長率ではゴードンモデルが使えないため、EBITDA倍率でExit価値を置く
                tv = final_year_ebitda * ebitda_multiple
            return pv_fcf_sum + tv / ((1 + w / 100) ** 5) - net_debt

        # ===== ターミナルバリュー（継続価値）の計算 =====
        if wacc > perpetual_growth_rate:
            terminal_value = final_year_fcf * (1 + perpetual_growth_rate / 100) / ((wacc - perpetual_growth_rate) / 100)
            terminal_method = 'ゴードン成長モデル'
        else:
            terminal_value = final_year_ebitda * ebitda_multiple
            terminal_method = 'Exit倍率法（EBITDA × 倍率）'
        pv_terminal_value = terminal_value / ((1 + wacc / 100) ** 5)

        # ===== 企業価値 → 株式価値 =====
        dcf_enterprise_value = pv_fcf_total + pv_terminal_value
        dcf_equity_value = dcf_enterprise_value - net_debt
        terminal_share = pv_terminal_value / dcf_enterprise_value * 100 if dcf_enterprise_value > 0 else 0

        if dcf_equity_value > 0:
            valuations['DCF法（詳細版）'] = {
                'value': dcf_equity_value,
                # レンジ：WACC ±1%、永続成長率 ±0.5%
                'low': max(0, dcf_equity_value_at(wacc + 1, perpetual_growth_rate - 0.5)),
                'high': dcf_equity_value_at(wacc - 1, perpetual_growth_rate + 0.5),
                'formula': 'PV(5年間FCF) + PV(継続価値) − 純有利子負債',
                'description': f'WACC {wacc:.1f}%で割引。前提次第で大きく変わるため感度分析とセットで見る。',
                'suitable': '✅' if growth_rate > 0 else '△',
                'details': {
                    'wacc': wacc,
                    'fcf_pv': pv_fcf_total,
                    'terminal_value': terminal_value,
                    'terminal_pv': pv_terminal_value,
                    'terminal_share': terminal_share,
                    'terminal_method': terminal_method,
                    'enterprise_value': dcf_enterprise_value,
                    'net_debt': net_debt,
                    'perpetual_growth': perpetual_growth_rate,
                    'projections': fcf_projections
                }
            }

        # 6. 純資産法（下限の目安。レンジや中央値の計算には含めない）
        valuations['純資産法'] = {
            'value': max(0, net_assets),
            'low': max(0, net_assets),
            'high': max(0, net_assets),
            'formula': f'{total_assets}百万円 - {total_liabilities}百万円',
            'description': '下限の目安。清算価値に近い（レンジ計算には含めない）。',
            'suitable': '参考値'
        }

        # 主要手法（純資産法以外）で要約統計と推奨レンジを計算する
        main_methods = {k: v for k, v in valuations.items() if k != '純資産法'}
        if not main_methods:
            st.warning("利益・純資産がマイナスのため、主要な手法で算定できませんでした。入力値を確認してください。")
            st.stop()
        main_values = [v['value'] for v in main_methods.values()]
        recommended_low = float(np.median([v['low'] for v in main_methods.values()]))
        recommended_high = float(np.median([v['high'] for v in main_methods.values()]))
        
        # 結果表示
        st.subheader("📊 算定結果サマリー")
        
        # メトリクス表示
        valuations_list = sorted(valuations.items(), key=lambda x: x[1]['value'], reverse=True)
        
        col1, col2, col3, col4 = st.columns(4)
        
        median_value = float(np.median(main_values))
        max_value = max(main_values)
        min_value = min(main_values)
        avg_value = float(np.mean(main_values))

        with col1:
            st.metric("中央値", f"{median_value:.0f}百万円", help="主要手法（純資産法を除く）の中央値")

        with col2:
            st.metric("最高値", f"{max_value:.0f}百万円", help="主要手法のうち最も楽観的な評価")

        with col3:
            st.metric("最低値", f"{min_value:.0f}百万円", help="主要手法のうち最も保守的な評価")

        with col4:
            st.metric("平均値", f"{avg_value:.0f}百万円", help="参考値")

        st.caption(f"※ 純資産法（{net_assets:.0f}百万円）は下限の目安として表に表示し、統計値には含めていません。"
                   "すべて株式価値（企業価値から純有利子負債を控除した後）でそろえています。")
        
        # 詳細な比較表
        st.subheader("📋 手法別詳細")
        
        comparison_data = []
        for method, data in valuations_list:
            comparison_data.append({
                '算定方法': method,
                '企業価値': f"{data['value']:.0f}百万円",
                '計算式': data['formula'],
                '説明': data['description'],
                '適用性': data['suitable']
            })
        
        comparison_df = pd.DataFrame(comparison_data)
        st.dataframe(comparison_df, width="stretch", hide_index=True)
        
        # グラフで可視化
        st.subheader("📊 手法別比較（棒グラフ）")
        
        fig = go.Figure()
        
        methods = [item[0] for item in valuations_list]
        values = [item[1]['value'] for item in valuations_list]
        colors = ['#2E86AB' if v == median_value else '#A23B72' if v == max_value else '#F18F01' if v == min_value else '#C6CACC' 
                  for v in values]
        
        fig.add_trace(go.Bar(
            x=methods,
            y=values,
            marker_color=colors,
            text=[f"{v:.0f}百万円" for v in values],
            textposition='outside'
        ))
        
        fig.update_layout(
            xaxis_title="算定方法",
            yaxis_title="企業価値（百万円）",
            height=400,
            showlegend=False
        )
        
        # 中央値のラインを追加
        fig.add_hline(y=median_value, line_dash="dash", line_color="red", 
                      annotation_text=f"中央値: {median_value:.0f}百万円")
        
        st.plotly_chart(fig, width="stretch")
        
        # DCF法の詳細内訳（エキスパンダー内）
        if 'DCF法（詳細版）' in valuations:
            st.subheader("🔬 DCF法の詳細内訳")
            
            with st.expander("📊 DCF計算の詳細を表示", expanded=False):
                dcf_details = valuations['DCF法（詳細版）']['details']
                
                # パラメータ表示
                st.markdown("### 📋 主要パラメータ")
                col1, col2, col3, col4 = st.columns(4)
                
                with col1:
                    st.metric("WACC", f"{dcf_details['wacc']:.2f}%", help="加重平均資本コスト")
                
                with col2:
                    st.metric("永続成長率", f"{dcf_details['perpetual_growth']:.2f}%", help="6年目以降の成長率")
                
                with col3:
                    st.metric("継続価値の割合", f"{dcf_details['terminal_share']:.0f}%",
                              help="企業価値のうち、6年目以降の継続価値が占める割合")

                with col4:
                    st.metric("有利子負債比率", f"{debt_ratio*100:.1f}%",
                              help="有利子負債 ÷（有利子負債 + 純資産）")

                if dcf_details['terminal_share'] > 80:
                    st.warning(f"企業価値の{dcf_details['terminal_share']:.0f}%が継続価値です。"
                               "結果が永続成長率とWACCの前提に強く左右されるため、感度分析もあわせて確認してください。")
                
                # 5年間のFCF予測テーブル
                st.markdown("### 📅 5年間のキャッシュフロー予測")
                
                fcf_df = pd.DataFrame(dcf_details['projections'])
                fcf_df['revenue'] = fcf_df['revenue'].apply(lambda x: f"{x:.0f}百万円")
                fcf_df['fcf'] = fcf_df['fcf'].apply(lambda x: f"{x:.0f}百万円")
                fcf_df['pv_fcf'] = fcf_df['pv_fcf'].apply(lambda x: f"{x:.0f}百万円")
                fcf_df.columns = ['年', '予測売上', 'FCF', 'FCF現在価値']
                
                st.dataframe(fcf_df, width="stretch", hide_index=True)
                
                # FCF推移グラフ
                fig_fcf = go.Figure()
                
                fcf_years = [f"{p['year']}年目" for p in dcf_details['projections']]
                fcf_values = [p['fcf'] for p in dcf_details['projections']]
                pv_fcf_values = [p['pv_fcf'] for p in dcf_details['projections']]
                
                fig_fcf.add_trace(go.Bar(
                    name='FCF（額面）',
                    x=fcf_years,
                    y=fcf_values,
                    marker_color='lightblue'
                ))
                
                fig_fcf.add_trace(go.Bar(
                    name='FCF（現在価値）',
                    x=fcf_years,
                    y=pv_fcf_values,
                    marker_color='darkblue'
                ))
                
                fig_fcf.update_layout(
                    title="フリーキャッシュフロー（FCF）の推移",
                    xaxis_title="",
                    yaxis_title="金額（百万円）",
                    barmode='group',
                    height=400
                )
                
                st.plotly_chart(fig_fcf, width="stretch")
                
                # 価値の内訳（ウォーターフォール）
                st.markdown("### 💧 企業価値の内訳（ウォーターフォール）")
                
                fig_waterfall = go.Figure(go.Waterfall(
                    name="企業価値",
                    orientation="v",
                    measure=["relative", "relative", "total", "relative", "total"],
                    x=["5年間FCF<br>現在価値", "継続価値<br>現在価値", "企業価値", "純有利子負債<br>（控除）", "株式価値"],
                    y=[dcf_details['fcf_pv'], dcf_details['terminal_pv'], 0, -dcf_details['net_debt'], 0],
                    text=[f"{dcf_details['fcf_pv']:.0f}", 
                          f"{dcf_details['terminal_pv']:.0f}", 
                          f"{dcf_details['enterprise_value']:.0f}",
                          f"-{dcf_details['net_debt']:.0f}",
                          f"{dcf_equity_value:.0f}"],
                    textposition="outside",
                    connector={"line": {"color": "rgb(63, 63, 63)"}},
                ))
                
                fig_waterfall.update_layout(
                    title="DCF法による企業価値の算定プロセス",
                    showlegend=False,
                    height=400
                )
                
                st.plotly_chart(fig_waterfall, width="stretch")
                
                # 計算式の説明
                st.markdown("### 📐 計算式の詳細")
                
                st.markdown(f"""
                **1. WACC（加重平均資本コスト）の計算**
                ```
                株主資本コスト = リスクフリーレート + ベータ × マーケットリスクプレミアム
                                 + サイズプレミアム + 非上場・個別リスクプレミアム
                                = {risk_free_rate:.1f}% + {beta:.2f} × {market_risk_premium:.1f}% + {size_premium:.1f}% + {specific_premium:.1f}%
                                = {cost_of_equity:.2f}%

                負債コスト（税引後） = {pre_tax_cost_of_debt:.1f}% × (1 - {TAX_RATE}%)
                                      = {after_tax_cost_of_debt:.2f}%

                WACC = {cost_of_equity:.2f}% × {equity_ratio:.1%} + {after_tax_cost_of_debt:.2f}% × {debt_ratio:.1%}
                     = {dcf_details['wacc']:.2f}%
                ```
                ※ 上場大企業向けのCAPMだけでは、中小・非上場企業の株主資本コストを過小評価します。
                そのため、サイズプレミアムと非上場・個別リスクプレミアムを上乗せしています。
                
                **2. フリーキャッシュフロー（FCF）の計算**
                ```
                各年のFCF = 税引後営業利益（NOPAT）
                          + 減価償却費
                          - 運転資本増加
                          - 設備投資（CAPEX）
                ```
                
                **3. ターミナルバリュー（継続価値）**
                ```
                継続価値 = 最終年FCF × (1 + 永続成長率) / (WACC - 永続成長率)　［{dcf_details['terminal_method']}］
                         = {final_year_fcf:.0f}百万円 × {1 + dcf_details['perpetual_growth']/100:.3f} / ({dcf_details['wacc']:.2f}% - {dcf_details['perpetual_growth']:.1f}%)
                         = {dcf_details['terminal_value']:.0f}百万円

                現在価値 = {dcf_details['terminal_value']:.0f}百万円 / (1 + {dcf_details['wacc']:.2f}%)^5
                         = {dcf_details['terminal_pv']:.0f}百万円
                ```
                
                **4. 株式価値の算定**
                ```
                企業価値（EV） = 5年間FCF現在価値 + 継続価値現在価値
                               = {dcf_details['fcf_pv']:.0f}百万円 + {dcf_details['terminal_pv']:.0f}百万円
                               = {dcf_details['enterprise_value']:.0f}百万円
                
                株式価値 = 企業価値 - 純有利子負債
                         = {dcf_details['enterprise_value']:.0f}百万円 - {dcf_details['net_debt']:.0f}百万円
                         = {dcf_equity_value:.0f}百万円
                ```
                """)
                
                # 感度分析
                st.markdown("### 🎚️ 感度分析")
                
                st.markdown("WACCと永続成長率が変わった場合の企業価値の変化：")
                
                # 感度分析の計算
                wacc_range = [dcf_details['wacc'] - 2, dcf_details['wacc'] - 1, dcf_details['wacc'], 
                              dcf_details['wacc'] + 1, dcf_details['wacc'] + 2]
                growth_range = [max(0, dcf_details['perpetual_growth'] - 1), 
                               dcf_details['perpetual_growth'], 
                               min(5, dcf_details['perpetual_growth'] + 1)]
                
                sensitivity_data = []
                
                for g in growth_range:
                    row = {'永続成長率': f"{g:.1f}%"}
                    for w in wacc_range:
                        if w > g:
                            # 5年間FCFと継続価値の両方を、そのWACCで割り引き直す
                            row[f'WACC {w:.1f}%'] = f"{dcf_equity_value_at(w, g):.0f}"
                        else:
                            row[f'WACC {w:.1f}%'] = "N/A"
                    sensitivity_data.append(row)
                
                sensitivity_df = pd.DataFrame(sensitivity_data)
                
                # 現在の値をハイライト
                st.dataframe(
                    sensitivity_df,
                    width="stretch",
                    hide_index=True
                )
                
                st.info(f"""
                💡 **感度分析の読み方**
                - 中央の値（{dcf_equity_value:.0f}百万円）が現在の前提条件での株式価値
                - WACCが1%上がると企業価値は下がる（割引率が高い = 将来価値が低い）
                - 永続成長率が1%上がると企業価値は上がる（将来の成長期待）
                - 通常、±2%の範囲で企業価値がどう変わるかを見る
                """)
        
        # 妥当価格レンジ（フットボールフィールド・チャート）
        st.subheader("🎯 妥当価格レンジ（フットボールフィールド）")

        col1, col2 = st.columns([2, 1])

        with col1:
            # 手法ごとのレンジを横棒で並べる（バリュエーション実務の標準的な見せ方）
            ff_items = sorted(valuations.items(), key=lambda x: x[1]['value'])
            ff_methods = [m for m, _ in ff_items]

            fig_range = go.Figure()

            # 推奨レンジの帯
            fig_range.add_vrect(
                x0=recommended_low, x1=recommended_high,
                fillcolor="#2E86AB", opacity=0.12, line_width=0,
                annotation_text="推奨レンジ", annotation_position="top left"
            )

            fig_range.add_trace(go.Bar(
                y=ff_methods,
                x=[max(d['high'] - d['low'], 0) for _, d in ff_items],
                base=[d['low'] for _, d in ff_items],
                orientation='h',
                marker_color=['#C6CACC' if m == '純資産法' else '#F18F01' for m in ff_methods],
                name='レンジ',
                customdata=[d['high'] for _, d in ff_items],
                hovertemplate='%{y}: %{base:.0f}〜%{customdata:.0f}百万円<extra></extra>'
            ))

            fig_range.add_trace(go.Scatter(
                y=ff_methods,
                x=[d['value'] for _, d in ff_items],
                mode='markers+text',
                marker=dict(color='#1B1B1B', size=10, symbol='line-ns-open', line=dict(width=3)),
                text=[f"{d['value']:.0f}" for _, d in ff_items],
                textposition='middle right',
                name='基準値',
                hovertemplate='%{y}: %{x:.0f}百万円<extra></extra>'
            ))

            fig_range.update_layout(
                xaxis_title="株式価値（百万円）",
                height=60 * len(ff_methods) + 120,
                showlegend=False,
                yaxis=dict(automargin=True),
                margin=dict(l=130, r=40, t=30, b=40)
            )
            st.plotly_chart(fig_range, width="stretch")
            st.caption("レンジの幅：PER・PBRは倍率±20%、EBITDA倍率は±1倍、年買法は±1年、DCFはWACC±1%・永続成長率±0.5%。")

        with col2:
            st.markdown("**💡 解釈ガイド**")
            st.markdown(f"""
            **推奨価格レンジ：**
            {recommended_low:.0f}〜{recommended_high:.0f}百万円

            主要手法それぞれのレンジの下限・上限の中央値をとったものです。
            特定の手法の極端な値に引きずられにくくなります。

            **参考：**
            - 主要手法の中央値：{median_value:.0f}百万円
            - 下限の目安（純資産）：{net_assets:.0f}百万円
            """)
        
        # AIによる総合評価
        st.subheader("🤖 AIによる評価コメント")
        
        with st.spinner("AIが算定結果を分析中..."):
            valuation_prompt = f"""
あなたは企業評価の専門家です。以下の算定結果について、経営者向けに分かりやすくコメントしてください。

企業情報:
- 業種: {industry}
- 売上: {revenue}百万円
- 利益: {profit}百万円
- 純資産: {net_assets}百万円
- 成長率: {growth_rate}%

算定結果（すべて株式価値）:
{chr(10).join(f"- {m}: {d['value']:.0f}百万円（レンジ {d['low']:.0f}〜{d['high']:.0f}）" for m, d in valuations.items())}
- 主要手法の中央値: {median_value:.0f}百万円
- 推奨価格レンジ: {recommended_low:.0f}〜{recommended_high:.0f}百万円
- DCFの前提: WACC {wacc:.1f}%、永続成長率 {perpetual_growth_rate:.1f}%

以下の観点でコメントしてください（各80-120文字）：

1. **総合評価**: この企業価値は妥当か
2. **推奨価格**: M&Aの場合、どの価格が現実的か
3. **注意点**: 算定結果を解釈する上での留意点
4. **価値向上のヒント**: 企業価値を高めるために何をすべきか

簡潔に、実践的に。
"""
            
            try:
                st.markdown(ask_claude(valuation_prompt, max_tokens=4000))
            except Exception as e:
                show_ai_error(e)
        
        # ダウンロードボタン
        st.markdown("---")
        
        # レポート作成
        report = f"""# 企業価値算定レポート

## 企業情報
- 業種: {industry}
- 年間売上: {revenue}百万円
- 経常利益: {profit}百万円
- 純資産: {net_assets}百万円
- EBITDA: {ebitda}百万円

## 算定結果サマリー（主要手法・株式価値）
- 最低値: {min_value:.0f}百万円
- 中央値: {median_value:.0f}百万円
- 最高値: {max_value:.0f}百万円
- 平均値: {avg_value:.0f}百万円
- 下限の目安（純資産法）: {net_assets:.0f}百万円

## 手法別詳細

"""
        for method, data in valuations.items():
            report += f"""
### {method}
- 株式価値: {data['value']:.0f}百万円（レンジ {data['low']:.0f}〜{data['high']:.0f}百万円）
- 計算式: {data['formula']}
- 説明: {data['description']}
- 適用性: {data['suitable']}
"""
        
        report += f"""

## 推奨価格レンジ
{recommended_low:.0f}〜{recommended_high:.0f}百万円
（主要手法それぞれのレンジの下限・上限の中央値）

## DCFの主な前提
- WACC: {wacc:.2f}%（株主資本コスト {cost_of_equity:.2f}%、税引後負債コスト {after_tax_cost_of_debt:.2f}%）
- 永続成長率: {perpetual_growth_rate:.1f}%
- 純有利子負債: {net_debt}百万円

## 注意事項
本レポートは簡易的な算定であり、実際のM&Aや資金調達の際は、
専門家（公認会計士、M&Aアドバイザー等）による詳細なデューデリジェンスが必要です。

作成日: {datetime.now().strftime('%Y年%m月%d日')}
"""
        
        st.download_button(
            label="📥 算定レポートをダウンロード",
            data=report,
            file_name=f"企業価値算定_{industry}_{revenue}百万円売上.md",
            mime="text/markdown"
        )

# ========================================
# タブ2: 選択肢分析（既存機能）
# ========================================
with tab2:
    st.markdown("---")
    
    if st.button("🔍 選択肢を分析する", type="primary", width="stretch"):
        
        try:
            has_api_key = "ANTHROPIC_API_KEY" in st.secrets
        except Exception:  # secrets.toml 自体が存在しない場合
            has_api_key = False
        if not has_api_key:
            st.error("⚠️ `.streamlit/secrets.toml` にAPIキーを設定してください")
            st.stop()
        
        analysis_prompt = f"""
あなたは日本の企業金融・資本市場に精通したコンサルタントです。日本の中小企業経営者に対して、利用可能な資本市場の選択肢を提案してください。

# 企業情報
- 年間売上高: {revenue}百万円
- 経常利益: {profit}百万円（利益率: {profit/revenue*100 if revenue > 0 else 0:.1f}%）
- 売上成長率: {growth_rate}%
- 設立: {years}年
- 従業員数: {employees}名
- 業種: {industry}
- 所在地: {location}
- 研究開発比率: {rd_ratio}%
- 特許保有: {'あり' if has_patent else 'なし'}
- 高度技術企業: {'認定済' if is_hightech else '未認定'}
- 輸出実績: {'あり' if has_export else 'なし'}

# 経営者のニーズ
- 資金調達ニーズ: {need_money}
- 希望調達額: {funding_amount}百万円
- 株式希薄化: {accept_dilution}
- 希望期間: {timeline}
- 優先事項: {', '.join(priority) if priority else '特になし'}

## 🎯 御社に最適な選択肢 TOP 3

各選択肢について：
1. 概要と適している理由
2. 想定スケジュール
3. 概算コスト
4. メリット・デメリット
5. 次のアクション

を提供してください。

日本市場特有の選択肢（東証グロース、日本政策金融公庫、ものづくり補助金、JAFCO等のVC、事業承継支援等）を優先的に。
"""

        try:
            with st.spinner("🤖 AIが御社の状況を分析中です..."):
                analysis_text = ask_claude(analysis_prompt, max_tokens=16000, effort="medium")

                st.success("✅ 分析完了！")

                # 分析結果を保存（シミュレーターで使用）
                st.session_state['analysis_result'] = analysis_text

                st.markdown(analysis_text)

                st.download_button(
                    label="📥 レポートをダウンロード",
                    data=analysis_text,
                    file_name=f"資本市場分析_{industry}_{revenue}百万円売上.md",
                    mime="text/markdown"
                )

        except Exception as e:
            show_ai_error(e)

# ========================================
# タブ3: シミュレーター
# ========================================
with tab3:
    st.header("📈 3年後のシミュレーション")
    st.markdown("異なる選択肢を選んだ場合の3年後をシミュレーションします")
    
    # シナリオ選択
    col1, col2 = st.columns([2, 1])
    
    with col1:
        scenario = st.selectbox(
            "シナリオを選択",
            [
                "シナリオ1: VC調達（株式20%希薄化）",
                "シナリオ2: 銀行融資（無希薄化）",
                "シナリオ3: 自己資金で成長（調達なし）",
                "シナリオ4: 上場準備（複数回調達）",
                "カスタムシナリオ"
            ]
        )
    
    with col2:
        risk_scenario = st.radio(
            "成長見通し",
            ["楽観的", "基本", "悲観的"]
        )
    
    # パラメータ設定
    st.subheader("📊 シミュレーションパラメータ")
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        if "VC調達" in scenario or "カスタム" in scenario:
            funding_sim = st.slider("調達額（百万円）", 0, 1000, funding_amount, 10)
            equity_dilution = st.slider("株式希薄化（%）", 0, 49, 20, 1)
        elif "銀行融資" in scenario:
            funding_sim = st.slider("融資額（百万円）", 0, 500, funding_amount, 10)
            interest_rate = st.slider("金利（%）", 0.5, 5.0, 2.0, 0.1)
            equity_dilution = 0
        else:
            funding_sim = 0
            equity_dilution = 0
    
    with col2:
        # 成長率の設定（リスクシナリオに応じて）
        base_growth = growth_rate
        if risk_scenario == "楽観的":
            year1_growth = st.slider("1年目成長率（%）", 0, 200, int(base_growth * 1.5), 5)
            year2_growth = st.slider("2年目成長率（%）", 0, 200, int(base_growth * 1.3), 5)
            year3_growth = st.slider("3年目成長率（%）", 0, 200, int(base_growth * 1.2), 5)
        elif risk_scenario == "悲観的":
            year1_growth = st.slider("1年目成長率（%）", -50, 100, int(base_growth * 0.5), 5)
            year2_growth = st.slider("2年目成長率（%）", -50, 100, int(base_growth * 0.6), 5)
            year3_growth = st.slider("3年目成長率（%）", -50, 100, int(base_growth * 0.7), 5)
        else:  # 基本
            year1_growth = st.slider("1年目成長率（%）", -50, 200, base_growth, 5)
            year2_growth = st.slider("2年目成長率（%）", -50, 200, int(base_growth * 0.9), 5)
            year3_growth = st.slider("3年目成長率（%）", -50, 200, int(base_growth * 0.8), 5)
    
    with col3:
        profit_margin_improvement = st.slider(
            "利益率改善（%ポイント/年）", 
            -5, 10, 1, 1
        )
        
        # 業界別のPE倍率
        industry_pe = {
            "製造業": 15,
            "IT・ソフトウェア": 25,
            "医療・ヘルスケア": 20,
            "環境・エネルギー": 18,
            "小売・サービス": 12,
            "建設・不動産": 10,
            "その他": 15
        }
        
        pe_multiple = st.slider(
            "想定PER（倍）",
            5, 50, industry_pe.get(industry, 15), 1
        )
    
    # シミュレーション実行ボタン
    if st.button("🚀 シミュレーション実行", type="primary", width="stretch"):
        
        # 計算ロジック
        current_profit_margin = profit / revenue if revenue > 0 else 0
        
        # 年次推移の計算
        years_data = []
        current_revenue = revenue
        current_equity = 100  # 初期持株比率100%
        
        # 初期費用の計算
        if "VC調達" in scenario:
            initial_cost = funding_sim * 0.05  # 調達コスト5%
        elif "銀行融資" in scenario:
            initial_cost = funding_sim * 0.02  # 手数料2%
        else:
            initial_cost = 0
        
        for year, growth in enumerate([0, year1_growth, year2_growth, year3_growth], start=0):
            if year == 0:
                # 現在
                year_revenue = current_revenue
                year_profit = profit
                year_equity = current_equity
            else:
                # 未来
                year_revenue = current_revenue * (1 + growth / 100)
                year_profit_margin = current_profit_margin + (profit_margin_improvement * year / 100)
                year_profit = year_revenue * year_profit_margin
                
                # 銀行融資の場合は利息を引く
                if "銀行融資" in scenario and year <= 3:
                    interest_payment = funding_sim * (interest_rate / 100)
                    year_profit -= interest_payment
                
                year_equity = current_equity
                current_revenue = year_revenue
            
            # 株式価値 = 税引後利益 × PER（PERは税引後利益に対する倍率）
            after_tax_profit = year_profit * (1 - TAX_RATE / 100) if year_profit > 0 else year_profit
            company_value = after_tax_profit * pe_multiple
            
            # 株式希薄化の反映
            if year == 1 and equity_dilution > 0:
                year_equity = current_equity * (1 - equity_dilution / 100)
                current_equity = year_equity
            
            # 経営者の持分価値
            owner_value = company_value * (year_equity / 100)
            
            years_data.append({
                'year': f'{year}年後' if year > 0 else '現在',
                'year_num': year,
                'revenue': year_revenue,
                'profit': year_profit,
                'profit_margin': year_profit / year_revenue * 100 if year_revenue > 0 else 0,
                'company_value': company_value,
                'equity': year_equity,
                'owner_value': owner_value
            })
        
        df = pd.DataFrame(years_data)
        
        # 結果の表示
        st.success("✅ シミュレーション完了！")
        
        # メトリクス表示
        st.subheader("📊 3年後の予測")
        
        col1, col2, col3, col4 = st.columns(4)
        
        final_data = df.iloc[-1]
        initial_data = df.iloc[0]
        
        with col1:
            revenue_change = ((final_data['revenue'] - initial_data['revenue']) / initial_data['revenue'] * 100)
            st.metric(
                "売上高",
                f"{final_data['revenue']:.0f}百万円",
                f"{revenue_change:+.1f}%"
            )
        
        with col2:
            st.metric(
                "企業価値",
                f"{final_data['company_value']:.0f}百万円",
                f"{((final_data['company_value'] - initial_data['company_value']) / initial_data['company_value'] * 100):+.1f}%"
            )
        
        with col3:
            st.metric(
                "あなたの持株比率",
                f"{final_data['equity']:.1f}%",
                f"{final_data['equity'] - initial_data['equity']:.1f}%"
            )
        
        with col4:
            st.metric(
                "あなたの株式価値",
                f"{final_data['owner_value']:.0f}百万円",
                f"{((final_data['owner_value'] - initial_data['owner_value']) / initial_data['owner_value'] * 100):+.1f}%"
            )
        
        # グラフ1: 企業価値と持分価値の推移
        st.subheader("📈 企業価値と持分価値の推移")
        
        fig1 = go.Figure()
        
        fig1.add_trace(go.Scatter(
            x=df['year'],
            y=df['company_value'],
            name='企業価値',
            line=dict(color='blue', width=3),
            mode='lines+markers'
        ))
        
        fig1.add_trace(go.Scatter(
            x=df['year'],
            y=df['owner_value'],
            name='あなたの持分価値',
            line=dict(color='green', width=3),
            mode='lines+markers'
        ))
        
        fig1.update_layout(
            xaxis_title="",
            yaxis_title="金額（百万円）",
            hovermode='x unified',
            height=400
        )
        
        st.plotly_chart(fig1, width="stretch")
        
        # グラフ2: 売上と利益の推移
        st.subheader("💰 売上と利益の推移")
        
        fig2 = go.Figure()
        
        fig2.add_trace(go.Bar(
            x=df['year'],
            y=df['revenue'],
            name='売上高',
            marker_color='lightblue'
        ))
        
        fig2.add_trace(go.Bar(
            x=df['year'],
            y=df['profit'],
            name='経常利益',
            marker_color='lightgreen'
        ))
        
        fig2.update_layout(
            barmode='group',
            xaxis_title="",
            yaxis_title="金額（百万円）",
            height=400
        )
        
        st.plotly_chart(fig2, width="stretch")
        
        # グラフ3: 株式構造の変化（円グラフ）
        st.subheader("🥧 株式構造の変化")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("**現在**")
            fig3_before = go.Figure(data=[go.Pie(
                labels=['経営者', 'その他'],
                values=[100, 0],
                hole=.3,
                marker_colors=['#2E86AB', '#E0E0E0']
            )])
            fig3_before.update_layout(height=300, showlegend=True)
            st.plotly_chart(fig3_before, width="stretch")
        
        with col2:
            st.markdown("**3年後**")
            final_equity = df.iloc[-1]['equity']
            fig3_after = go.Figure(data=[go.Pie(
                labels=['経営者', '投資家'],
                values=[final_equity, 100 - final_equity],
                hole=.3,
                marker_colors=['#2E86AB', '#F18F01']
            )])
            fig3_after.update_layout(height=300, showlegend=True)
            st.plotly_chart(fig3_after, width="stretch")
        
        # 詳細データテーブル
        with st.expander("📋 詳細データを表示"):
            display_df = df.copy()
            display_df['revenue'] = display_df['revenue'].apply(lambda x: f"{x:.0f}百万円")
            display_df['profit'] = display_df['profit'].apply(lambda x: f"{x:.0f}百万円")
            display_df['profit_margin'] = display_df['profit_margin'].apply(lambda x: f"{x:.1f}%")
            display_df['company_value'] = display_df['company_value'].apply(lambda x: f"{x:.0f}百万円")
            display_df['equity'] = display_df['equity'].apply(lambda x: f"{x:.1f}%")
            display_df['owner_value'] = display_df['owner_value'].apply(lambda x: f"{x:.0f}百万円")
            
            st.dataframe(
                display_df[['year', 'revenue', 'profit', 'profit_margin', 'company_value', 'equity', 'owner_value']],
                width="stretch"
            )
        
        # AI による解釈
        st.subheader("🤖 AIによる分析コメント")
        
        with st.spinner("AIがシミュレーション結果を分析中..."):
            interpretation_prompt = f"""
以下のシミュレーション結果について、経営者向けに分かりやすくコメントしてください：

シナリオ: {scenario}
リスクケース: {risk_scenario}

現在の状況:
- 売上: {initial_data['revenue']:.0f}百万円
- 利益: {initial_data['profit']:.0f}百万円
- 企業価値: {initial_data['company_value']:.0f}百万円

3年後の予測:
- 売上: {final_data['revenue']:.0f}百万円（{revenue_change:+.1f}%）
- 利益: {final_data['profit']:.0f}百万円
- 企業価値: {final_data['company_value']:.0f}百万円
- 経営者持株比率: {final_data['equity']:.1f}%
- 経営者持分価値: {final_data['owner_value']:.0f}百万円

以下の観点でコメントしてください（各50-100文字程度）：

1. **全体評価**: このシナリオの妥当性
2. **ポジティブな点**: 何が良いか
3. **リスクと注意点**: 何に気をつけるべきか
4. **推奨アクション**: 次に何をすべきか

簡潔で実践的に。
"""
            
            try:
                st.markdown(ask_claude(interpretation_prompt, max_tokens=4000))
            except Exception as e:
                show_ai_error(e)

# ========================================
# タブ4: 比較表
# ========================================
with tab4:
    st.header("📊 複数シナリオの比較")
    st.markdown("異なる選択肢を並べて比較します")
    
    st.caption("前提：成長率はシミュレーターの値を使い、銀行融資は成長率×0.8、自己資金は×0.5と仮定。"
               "株式価値は税引後利益 × 業種PERで簡易計算。")
    
    loan_rate = st.slider("銀行融資の金利（%）", 0.5, 6.0, 2.0, 0.1, key="compare_loan_rate")
    
    # 3つのシナリオを事前計算
    scenarios_to_compare = [
        {
            'name': 'VC調達',
            'funding': funding_amount,
            'dilution': 20,
            'loan': 0,
            'growth': [year1_growth, year2_growth, year3_growth],
            'risk': '経営への関与、数年後のEXIT（上場・売却）要求'
        },
        {
            'name': '銀行融資',
            'funding': funding_amount,
            'dilution': 0,
            'loan': funding_amount,
            'growth': [year1_growth * 0.8, year2_growth * 0.8, year3_growth * 0.8],
            'risk': '元利返済の義務、経営者の個人保証を求められる場合あり'
        },
        {
            'name': '自己資金',
            'funding': 0,
            'dilution': 0,
            'loan': 0,
            'growth': [year1_growth * 0.5, year2_growth * 0.5, year3_growth * 0.5],
            'risk': '成長が遅くなり、競合に先を越される可能性'
        }
    ]
    
    comparison_results = []
    
    for scenario_def in scenarios_to_compare:
        # 簡易計算
        final_revenue = revenue
        for g in scenario_def['growth']:
            final_revenue = final_revenue * (1 + g / 100)
        
        annual_interest = scenario_def['loan'] * loan_rate / 100
        final_profit = (final_revenue * (profit / revenue) if revenue > 0 else 0) - annual_interest
        after_tax_profit = final_profit * (1 - TAX_RATE / 100) if final_profit > 0 else final_profit
        company_value = after_tax_profit * industry_pe.get(industry, 15)
        equity = 100 - scenario_def['dilution']
        owner_value = company_value * (equity / 100)
        
        # 返済余力：融資の場合、税引後利益で年間の元利（5年返済と仮定）を何倍まかなえるか
        if scenario_def['loan'] > 0:
            annual_debt_service = scenario_def['loan'] / 5 + annual_interest
            coverage = (after_tax_profit + depreciation) / annual_debt_service if annual_debt_service > 0 else 0
            coverage_text = f"{coverage:.1f}倍"
        else:
            coverage_text = "－"
        
        comparison_results.append({
            'シナリオ': scenario_def['name'],
            '調達額': f"{scenario_def['funding']}百万円",
            '株式希薄化': f"{scenario_def['dilution']}%",
            '年間利息': f"{annual_interest:.1f}百万円",
            '返済余力': coverage_text,
            '3年後売上': f"{final_revenue:.0f}百万円",
            '3年後株式価値': f"{company_value:.0f}百万円",
            '経営者持株': f"{equity}%",
            '経営者持分価値': f"{owner_value:.0f}百万円",
            '主なリスク': scenario_def['risk'],
            '_owner_value_num': owner_value  # ソート用
        })
    
    comparison_df = pd.DataFrame(comparison_results)
    
    # 表示
    st.dataframe(
        comparison_df.drop('_owner_value_num', axis=1),
        width="stretch",
        hide_index=True
    )
    st.caption("返済余力 ＝（税引後利益 + 減価償却費）÷ 年間の元利返済額（5年返済と仮定）。1.5倍未満なら返済負担に注意。")
    
    # 推奨の表示
    best_scenario = comparison_df.loc[comparison_df['_owner_value_num'].idxmax(), 'シナリオ']
    
    st.info(f"💡 **経営者の持分価値が最大になるのは：{best_scenario}**")
    st.warning("持分価値だけで判断しないでください。銀行融資は希薄化がない分、返済義務と個人保証のリスクを負います。"
               "VC調達は持分が減る一方、返済義務がなく、経営支援やネットワークが得られる場合があります。")
    
    # 比較チャート
    fig_compare = go.Figure()
    
    fig_compare.add_trace(go.Bar(
        name='株式価値',
        x=comparison_df['シナリオ'],
        y=[float(v.replace('百万円', '').replace(',', '')) for v in comparison_df['3年後株式価値']],
        marker_color='lightblue'
    ))
    
    fig_compare.add_trace(go.Bar(
        name='経営者持分価値',
        x=comparison_df['シナリオ'],
        y=[float(v.replace('百万円', '').replace(',', '')) for v in comparison_df['経営者持分価値']],
        marker_color='lightgreen'
    ))
    
    fig_compare.update_layout(
        barmode='group',
        title="シナリオ別の企業価値比較",
        xaxis_title="",
        yaxis_title="金額（百万円）",
        height=400
    )
    
    st.plotly_chart(fig_compare, width="stretch")

# フッター
st.markdown("---")
st.markdown("""
<div style='text-align: center; color: gray; font-size: 0.9em;'>
    <p>💡 シミュレーション結果は参考情報です。実際の意思決定は専門家にご相談ください</p>
    <p>開発：Lily | Claude AIベース</p>
</div>
""", unsafe_allow_html=True)
