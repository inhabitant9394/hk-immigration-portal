import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import timedelta
import feedparser

# --- 1. 全局配置 ---
st.set_page_config(layout="wide", page_title="HK Immigration Intelligence Portal", page_icon="🔒")

st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;700&display=swap');
    html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
    .login-box { max-width: 420px; margin: 100px auto; padding: 3rem; background: rgba(128, 128, 128, 0.05); border-radius: 16px; border: 1px solid rgba(128, 128, 128, 0.1); text-align: center; }
    [data-testid="stMetric"] { background: rgba(128, 128, 128, 0.05); padding: 1.5rem; border-radius: 12px; border: 1px solid rgba(128, 128, 128, 0.1); }
    .footer { text-align: center; padding: 30px; font-size: 0.85rem; color: #64748b; border-top: 1px solid rgba(128, 128, 128, 0.1); margin-top: 60px; }
    </style>
    """, unsafe_allow_html=True)

# --- 2. 登入系統 ---
if 'auth_status' not in st.session_state:
    st.session_state['auth_status'] = False

def login_screen():
    if st.session_state['auth_status']: return True
    st.markdown('<div class="login-box">', unsafe_allow_html=True)
    st.markdown("<h2>System Access</h2>", unsafe_allow_html=True)
    u_input = st.text_input("Username", key="login_user")
    p_input = st.text_input("Password", type="password", key="login_pwd")
    if st.button("Authorize", use_container_width=True, type="primary"):
        if u_input == "tu279483" and p_input == "tu279483":
            st.session_state['auth_status'] = True
            st.rerun()
        else: st.error("Invalid credentials.")
    st.markdown('</div>', unsafe_allow_html=True)
    return False

# --- 3. 核心數據引擎 (強制整數輸出) ---
if login_screen():
    
    # 格式化函數 A：將主數值轉為帶千分位的整數字串
    def to_int_str(val):
        return f"{int(round(float(val))):,}"

    # 格式化函數 B：手動構建 Delta 字串，確保百分比和差額均無小數點
    def get_delta_label(curr, prev, is_net=False):
        curr, prev = float(curr or 0), float(prev or 0)
        diff = int(round(curr - prev))
        if is_net or abs(prev) < 1:
            return f"{diff:+,.0f}" # 僅顯示整數差額
        pct = int(round((diff / prev * 100)))
        # 關鍵處：手動拼湊字串，避開 Streamlit 的自動格式化
        return f"{pct:+d}% ({diff:+,.0f})"

    @st.cache_data
    def load_data(url):
        df = pd.read_csv(url)
        df["日期"] = pd.to_datetime(df["日期"], format='%d-%m-%Y')
        df['Year'] = df["日期"].dt.year
        df['DayType'] = df["日期"].apply(lambda x: "Weekend" if x.dayofweek in [5,6] else "Weekday")
        df['WeekdayName'] = df["日期"].dt.day_name()
        return df

    URL = "https://www.immd.gov.hk/opendata/hkt/transport/immigration_clearance/statistics_on_daily_passenger_traffic.csv"
    df_raw = load_data(URL)

    with st.sidebar:
        st.markdown("### 🛠️ BI CONTROLS")
        dir_label = st.radio("Direction", ["入境", "出境"])
        vis_map = {"香港居民": "香港居民", "內地訪客": "內地訪客", "其他訪客": "其他訪客"}
        selected_vis = st.multiselect("Segments", list(vis_map.keys()), default=list(vis_map.keys()))
        trans_cols = [vis_map[c] for c in selected_vis]
        max_d = df_raw["日期"].max()
        date_range = st.date_input("Window", [max_d - timedelta(days=30), max_d])
        if st.button("Logout"):
            st.session_state['auth_status'] = False
            st.rerun()

    if len(date_range) == 2:
        start_dt, end_dt = date_range
        p_start, p_end = pd.to_datetime(start_dt) - pd.DateOffset(years=1), pd.to_datetime(end_dt) - pd.DateOffset(years=1)
        
        df_all = df_raw[df_raw["入境 / 出境"] == dir_label].copy()
        df_all['Total'] = df_all[trans_cols].sum(axis=1) if trans_cols else 0
        curr_df = df_all[(df_all["日期"].dt.date >= start_dt) & (df_all["日期"].dt.date <= end_dt)]
        prev_df = df_all[(df_all["日期"] >= p_start) & (df_all["日期"] <= p_end)]

        st.markdown(f'# 📊 香港出入境 {dir_label} 分析')
        
        t1, t2, t3, t4, t5 = st.tabs(["📈 趨勢", "📅 週期", "🏆 排名", "🧠 洞察", "📰 新聞"])

        with t1:
            c_sum, p_sum = curr_df['Total'].sum(), prev_df['Total'].sum()
            # 獲取純整數字串標籤
            d_label = get_delta_label(c_sum, p_sum)
            
            c1, c2, c3 = st.columns(3)
            with c1: st.metric("Total Volume", to_int_str(c_sum), delta=d_label)
            with c2: st.metric("HK Residents", to_int_str(curr_df['香港居民'].sum()))
            with c3: st.metric("Mainland Visitors", to_int_str(curr_df['內地訪客'].sum()))
            st.plotly_chart(px.bar(df_all.groupby('Year')[trans_cols].sum().reset_index(), x='Year', y=trans_cols, barmode='group', template="plotly_white"), use_container_width=True)

        with t2: # 週期規律
            w_avg = curr_df[curr_df['DayType'] == 'Weekday'].groupby('日期')['Total'].sum().mean()
            w_prev = prev_df[prev_df['DayType'] == 'Weekday'].groupby('日期')['Total'].sum().mean()
            
            c1, c2, c3 = st.columns(3)
            # 強制將 delta 傳入為手動格式化後的字串，防止 Streamlit 二次處理
            with c1: st.metric("平日日均", to_int_str(w_avg), delta=get_delta_label(w_avg, w_prev))
            with c2: st.metric("週六日均", to_int_str(curr_df[curr_df['WeekdayName'] == 'Saturday'].groupby('日期')['Total'].sum().mean()))
            with c3: st.metric("週日日均", to_int_str(curr_df[curr_df['WeekdayName'] == 'Sunday'].groupby('日期')['Total'].sum().mean()))
            st.plotly_chart(px.box(curr_df, x='WeekdayName', y='Total', template="plotly_white"), use_container_width=True)

        with t3: # 排名
            st_sum = curr_df.groupby("管制站")['Total'].sum().reset_index().sort_values('Total', ascending=False)
            st.plotly_chart(px.bar(st_sum, x="管制站", y='Total', color='Total', template="plotly_white", color_continuous_scale='Blues').update_layout(yaxis=dict(tickformat="d")), use_container_width=True)

        with t4: # 淨流出
            ins_df = df_raw.groupby(["日期", "入境 / 出境"])["香港居民"].sum().unstack().reset_index()
            ins_df['Net'] = ins_df["出境"] - ins_df["入境"]
            sub_n = ins_df[(ins_df["日期"].dt.date >= start_dt) & (ins_df["日期"].dt.date <= end_dt)]
            curr_net = sub_n['Net'].sum()
            prev_net = ins_df[(ins_df["日期"] >= p_start) & (ins_df["日期"] <= p_end)]['Net'].sum()
            
            c1, c2, c3 = st.columns(3)
            with c1: st.metric("Accumulated Net Outflow", to_int_str(curr_net), delta=get_delta_label(curr_net, prev_net, is_net=True), delta_color="inverse")
            with c2: st.metric("Peak Daily Net", to_int_str(sub_n['Net'].max()))
            with c3: st.metric("Daily Avg Balance", to_int_str(sub_n['Net'].mean()))
            st.plotly_chart(go.Figure(go.Scatter(x=ins_df["日期"], y=ins_df['Net'], fill='tozeroy', line=dict(color='#3b82f6'))).update_layout(template="plotly_white", yaxis=dict(tickformat="d")), use_container_width=True)

        with t5:
            news = feedparser.parse("https://news.google.com/rss/search?q=香港+出入境+when:7d&hl=zh-HK&gl=HK&ceid=HK:zh-Hant")
            for e in news.entries[:5]:
                st.markdown(f"**[{e.title}]({e.link})**")
                st.divider()

    st.markdown(f"""<div class="footer">Developed by <strong>Cliff Tung</strong> | 24 Dec 2025</div>""", unsafe_allow_html=True)