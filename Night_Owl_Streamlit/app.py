"""Zippto Night Owl — public interactive version of the Power BI analysis."""
from pathlib import Path
from zipfile import ZipFile
from datetime import date
from html import escape
import pandas as pd

DATA = Path(__file__).with_name("night_owl_data.zip")
CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
BANDS = ["00–04", "04–12", "12–18", "18–24"]
GROUPS = ["control", "free_delivery"]
GROUP_LABELS = {"control": "Control", "free_delivery": "Free delivery"}
ORANGE = "#FFAA17"
SLATE = "#9AABC1"
PANEL = "#1D2939"
BG = "#0D1523"
TEXT = "#F4F7FC"
MUTED = "#B8C5D7"
START, END = date(2026, 9, 28), date(2026, 11, 22)

def load_data(path=DATA):
    with ZipFile(path) as z:
        metrics = pd.read_csv(z.open("metrics.csv"), parse_dates=["date"])
        counts = pd.read_csv(z.open("night_counts.csv"), parse_dates=["date"])
        assigned = pd.read_csv(z.open("assignment_totals.csv")).set_index("group")["assigned_users"]
    return metrics, counts, assigned

def selected_data(df, cities, dates, weeks, bands, groups):
    start, end = map(pd.Timestamp, dates)
    return df.loc[
        df["city"].isin(cities) & df["date"].between(start, end)
        & df["week"].isin(weeks) & df["hour_band"].isin(bands)
        & df["group"].isin(groups)
    ].copy()

def ratio(numerator, denominator):
    return float(numerator) / float(denominator) if denominator else None

def summary(df):
    n = int(df["orders"].sum())
    gross = df["gross_cents"].sum() / 100
    refund = df["refund_cents"].sum() / 100
    contribution = df["contribution"].sum()
    return {"orders": n, "gross": gross, "refund": refund, "net": gross-refund,
            "aov": ratio(gross, n), "ontime": ratio(df["on_time"].sum(), n),
            "margin": ratio(contribution, n), "refund_rate": ratio(refund, gross),
            "contribution": contribution}

def repeat_summary(counts):
    orders = counts.groupby("customer_key")["orders"].sum()
    total = len(orders)
    repeat = int(orders.ge(2).sum())
    return total, repeat, ratio(repeat, total)

def experiment_summary(metrics, counts, assigned, groups):
    rows = []
    night = metrics.loc[metrics["period"].eq("Night")]
    for g in groups:
        m = summary(night.loc[night["group"].eq(g)])
        customers, _, _ = repeat_summary(counts.loc[counts["group"].eq(g)])
        denominator = int(assigned.get(g, 0))
        rows.append({"Group": GROUP_LABELS[g], "Assigned users": denominator,
                     "Night customers": customers, "Night orders": m["orders"],
                     "Orders / assigned user": ratio(m["orders"], denominator),
                     "Conversion (%)": 100*ratio(customers, denominator) if denominator else None,
                     "AOV (₹)": m["aov"], "Contribution / order (₹)": m["margin"],
                     "Contribution / user (₹)": ratio(m["contribution"], denominator)})
    return pd.DataFrame(rows).set_index("Group")

def lift_of(table):
    if not set(GROUP_LABELS.values()).issubset(table.index):
        return None
    control = table.loc["Control", "Orders / assigned user"]
    free = table.loc["Free delivery", "Orders / assigned user"]
    return (free/control - 1)*100 if pd.notna(control) and control > 0 and pd.notna(free) else None

def pct(value):
    return "—" if value is None or pd.isna(value) else f"{100*value:.2f}%"

def rupee(value, digits=2):
    if value is None or pd.isna(value):
        return "—"
    sign = "−" if value < 0 else ""
    return f"{sign}₹{abs(value):,.{digits}f}"

def period_city_table(df, metric):
    rows = []
    for (city, period), part in df.groupby(["city","period"]):
        val = summary(part)[metric]
        rows.append({"City":city,"Period":period,"Value":val})
    if not rows:
        return pd.DataFrame()
    a = pd.DataFrame(rows).pivot(index="City",columns="Period",values="Value")
    return a.reindex(index=[c for c in CITIES if c in a.index], columns=[x for x in ["Day","Night"] if x in a.columns])

# Appearance follows the original Power BI report; the figures and filters use
# the same compact data and calculation functions as the earlier Streamlit version.
def main():
    import streamlit as st
    import altair as alt

    st.set_page_config(page_title="Night Owl | Zippto", layout="wide", initial_sidebar_state="collapsed")
    st.markdown("""
    <style>
    .stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {
        background: #0D1523 !important; color: #F4F7FC !important;
    }
    [data-testid="stSidebar"] { background: #192536 !important; }
    /* Leave enough room for Streamlit's fixed toolbar and preserve side margins. */
    .block-container, [data-testid="stMainBlockContainer"] {
        padding: 4.75rem 2.1rem 2.2rem !important; max-width: 1600px;
        box-sizing: border-box;
    }
    @media (max-width: 800px) {
        .block-container, [data-testid="stMainBlockContainer"] {
            padding: 4.75rem 0.8rem 2.2rem !important;
        }
    }
    h1,h2,h3,h4,[data-testid="stMarkdownContainer"] p,
    [data-testid="stWidgetLabel"] p,[data-testid="stMarkdownContainer"] li {
        color: #F4F7FC !important;
    }
    [data-testid="stCaptionContainer"],[data-testid="stCaptionContainer"] p {
        color: #B8C5D7 !important;
    }
    [data-testid="stWidgetLabel"] p { font-size: .86rem; font-weight: 600; }
    [data-testid="stTabs"] [role="tab"] { color: #B8C5D7 !important; font-weight: 600; font-size: .93rem; }
    [data-testid="stTabs"] [aria-selected="true"], [data-testid="stTabs"] [aria-selected="true"] p { color: #FFAA17 !important; }
    [data-testid="stTabs"] [data-baseweb="tab-highlight"] { background-color:#FFAA17 !important; }
    [data-testid="stExpander"] details,
    [data-testid="stVerticalBlockBorderWrapper"] {
        border-color: #536278 !important;
    }
    [data-testid="stExpander"] details { background: #1D2939 !important; }
    [data-testid="stExpander"] summary { color: #F4F7FC !important; }
    div[data-baseweb="select"] > div,
    [data-testid="stMultiSelect"] [data-baseweb="select"] > div,
    [data-testid="stDateInput"] [data-baseweb="input"],
    [data-testid="stDateInput"] [data-baseweb="base-input"],
    [data-testid="stTextInput"] [data-baseweb="input"] {
        background-color: #1D2939 !important; color: #F4F7FC !important;
        border-color: #536278 !important;
    }
    [data-baseweb="select"] input, [data-baseweb="select"] span,
    [data-testid="stDateInput"] input {
        background-color: transparent !important; color: #F4F7FC !important;
        caret-color: #F4F7FC !important;
    }
    [data-baseweb="select"] input::placeholder,
    [data-testid="stDateInput"] input::placeholder { color: #B8C5D7 !important; }
    [data-baseweb="select"] svg, [data-testid="stDateInput"] svg { color: #B8C5D7 !important; }
    [data-baseweb="tag"], [data-testid="stMultiSelect"] [data-baseweb="tag"] {
        background: #30435C !important; color:#F4F7FC !important;
    }
    [data-testid="stMultiSelect"] [data-baseweb="tag"] span { color: #F4F7FC !important; }
    [data-baseweb="popover"] [role="listbox"] {background: #1D2939 !important; color:#F4F7FC !important;}
    [data-baseweb="popover"] [role="option"] {color:#F4F7FC !important;}
    [data-baseweb="popover"] [role="option"]:hover {background:#30435C !important;}
    [data-testid="stVerticalBlockBorderWrapper"] > div {
        background: #1D2939; border-radius: 8px;
    }
    .owl-top {
        background: #1D2939; border: 1px solid #344459; border-radius: 8px;
        min-height: 77px; padding: 14px 18px; display:flex; flex-direction:column;
        justify-content:center;
    }
    .owl-title { font-size: clamp(1.0rem, 2.2vw, 1.55rem); line-height:1.16;
        font-weight: 800; letter-spacing: .025em; color:#FFAA17; margin:0; }
    .owl-sub {font-size:.77rem;color:#B8C5D7;margin-top:6px;}
    .owl-card {
        min-height: 105px; border:1px solid #5A677C; border-radius: 8px;
        background:#1D2939; padding: 15px 14px 12px; margin:0;
        display:flex; flex-direction:column; justify-content:center;
        box-sizing:border-box;
    }
    .owl-label {font-size:.77rem;line-height:1.24;color:#C5D0DF;font-weight:500;}
    .owl-value {
        font-size: clamp(1.3rem, 2.0vw, 2.0rem); line-height:1.15; font-weight:700;
        font-variant-numeric:tabular-nums; letter-spacing:-.035em;color:#F4F7FC;
        margin-top:9px; white-space:nowrap;
    }
    .owl-value.loss {color:#FF565D;}
    .owl-panel-title {font-size: .91rem; font-weight:700; color:#F4F7FC; margin:0 0 3px;}
    .owl-panel-sub {font-size:.73rem;color:#B8C5D7; margin-bottom:8px;}
    .owl-insight {background:#1D2939; border:1px solid #48576C; border-radius:8px;
        color:#F4F7FC;font-size:.9rem;line-height:1.5;padding:13px 16px;}
    .owl-insight strong {color:#FFAA17;}
    </style>
    """, unsafe_allow_html=True)

    metrics, counts, assigned = st.cache_data(load_data)()
    left, center, right = st.columns([1.25, 1.05, 1.12], gap="medium")
    with left:
        st.markdown('<div class="owl-top"><div class="owl-title">ZIPPTO NIGHT OWL</div>'
                    '<div class="owl-sub">28 Sep – 22 Nov 2026 · IST</div></div>'
                    , unsafe_allow_html=True)
    with center:
        picked_cities = st.multiselect("City (empty = all cities)", CITIES, default=[], key="city_filter",
                                       placeholder="All cities")
        cities = picked_cities or CITIES
    with right:
        dates = st.date_input("Order date", value=(START, END), min_value=START, max_value=END, key="dates")
    with st.expander("More filters  ·  Week, hour band, experiment group", expanded=False):
        f1,f2,f3=st.columns(3)
        with f1:
            weeks=st.multiselect("Weeks since launch",list(range(1,9)),default=list(range(1,9)))
        with f2:
            bands=st.multiselect("Hour band (IST)",BANDS,default=BANDS)
        with f3:
            groups=st.multiselect("Experiment group",GROUPS,default=GROUPS,format_func=GROUP_LABELS.get)
    if len(dates) != 2:
        st.info("Select a start date and an end date.")
        st.stop()
    if not cities or not weeks or not bands or not groups:
        st.info("Select at least one value in each filter.")
        st.stop()
    m=selected_data(metrics,cities,dates,weeks,bands,groups)
    c=selected_data(counts,cities,dates,weeks,bands,groups)
    if m.empty:
        st.warning("No orders match the selected filters.")
        st.stop()
    total=summary(m)
    night_m=m.loc[m["period"].eq("Night")]
    day_m=m.loc[m["period"].eq("Day")]
    night,day=summary(night_m),summary(day_m)
    n_customers,repeat_customers,repeat_rate=repeat_summary(c)
    exp=experiment_summary(m,c,assigned,groups)
    lift=lift_of(exp)
    is_full=(set(cities)==set(CITIES) and tuple(dates)==(START,END) and
             set(weeks)==set(range(1,9)) and set(bands)==set(BANDS) and set(groups)==set(GROUPS))

    def card(label,value,loss=False):
        cl="owl-value loss" if loss else "owl-value"
        st.markdown(f'<div class="owl-card"><div class="owl-label">{escape(str(label))}</div>'
                    f'<div class="{cl}">{escape(str(value))}</div></div>',unsafe_allow_html=True)
    def compact_gmv(value):
        if value is None or pd.isna(value):
            return "—"
        if abs(value)>=1_000_000:
            return f"₹{value/1_000_000:,.2f}M"
        if abs(value)>=1000:
            return f"₹{value/1000:,.2f}K"
        return rupee(value,2)
    def panel_heading(title,sub=""):
        st.markdown(f'<div class="owl-panel-title">{escape(title)}</div>'
                    +(f'<div class="owl-panel-sub">{escape(sub)}</div>' if sub else ""),
                    unsafe_allow_html=True)
    def draw(chart,height=250):
        chart=(chart.properties(height=height,background=PANEL)
            .configure_view(stroke=None)
            .configure_axis(
                domainColor="#65768B", tickColor="#65768B", gridColor="#48596E",
                gridOpacity=0.55, labelColor=MUTED, titleColor=MUTED,
                labelFontSize=11, titleFontSize=11, titleFontWeight=400)
            .configure_legend(labelColor=TEXT,titleColor=MUTED,orient="bottom",
                              labelFontSize=11,titleFontSize=11)
            .configure_title(color=TEXT))
        st.altair_chart(chart,use_container_width=True,theme=None)
    def blank():
        st.caption("No matching data.")
    def line_chart(frame,x,y,x_title,y_title,height=250):
        if frame.empty:
            blank()
            return
        chart=alt.Chart(frame).mark_line(color=ORANGE,strokeWidth=2.7,point=True).encode(
            x=alt.X(x,title=x_title),
            y=alt.Y(y,title=y_title,scale=alt.Scale(zero=False)),
            tooltip=list(frame.columns))
        draw(chart,height)
    def city_bars(frame,x_field,y_title,fmt=",.0f",height=250,percent=False):
        if frame.empty:
            blank()
            return
        axis = alt.Axis(format=fmt, labelExpr="format(datum.value, '.0f') + '%'" ) if percent else alt.Axis(format=fmt)
        x=alt.X(x_field+":Q",title=y_title,
                axis=axis,
                scale=alt.Scale(domain=[0,100]) if percent else alt.Scale(zero=True))
        chart=alt.Chart(frame).mark_bar(color=ORANGE,cornerRadiusEnd=2).encode(
            x=x,y=alt.Y("City:N",title=None,sort="-x"),
            tooltip=[alt.Tooltip("City:N"),alt.Tooltip(x_field+":Q",format=fmt)])
        labels = frame.copy()
        labels["Display"] = labels[x_field].map(lambda v: f"{v:.2f}%" if percent else f"{v:,.0f}")
        text=alt.Chart(labels).mark_text(align="right",dx=-5,color="#101827",fontSize=11,fontWeight="bold").encode(
            x=x,y=alt.Y("City:N",sort="-x"),text=alt.Text("Display:N"))
        draw(chart+text,height)
    def contribution_chart():
        rows=[]
        for name,values in [("Night",night),("Day",day)]:
            if values["margin"] is not None:
                rows.append({"Period":name,"Contribution per order":round(values["margin"],2)})
        if not rows:
            blank()
            return
        f=pd.DataFrame(rows)
        chart=alt.Chart(f).mark_bar(size=65).encode(
            x=alt.X("Period:N",title=None,sort=["Night","Day"]),
            y=alt.Y("Contribution per order:Q",title="Contribution (₹)"),
            color=alt.Color("Period:N",scale=alt.Scale(domain=["Night","Day"],range=[ORANGE,SLATE]),legend=None),
            tooltip=[alt.Tooltip("Period:N"),alt.Tooltip("Contribution per order:Q",format=".2f")])
        zero=alt.Chart(pd.DataFrame({"zero":[0]})).mark_rule(color=MUTED).encode(y="zero:Q")
        draw(chart+zero,235)
    def ontime_chart():
        t=period_city_table(m,"ontime")
        if t.empty:
            blank()
            return
        t=t.reset_index().melt(id_vars="City",var_name="Period",value_name="On-time").dropna()
        t["On-time"]=(t["On-time"]*100).round(2)
        chart=alt.Chart(t).mark_bar(cornerRadiusEnd=2).encode(
            x=alt.X("City:N",title=None,sort=CITIES),
            xOffset=alt.XOffset("Period:N",sort=["Day","Night"]),
            y=alt.Y("On-time:Q",title="On-time (%)",scale=alt.Scale(domain=[0,100])),
            color=alt.Color("Period:N",scale=alt.Scale(domain=["Day","Night"],range=[ORANGE,SLATE])),
            tooltip=[alt.Tooltip("City:N"),alt.Tooltip("Period:N"),alt.Tooltip("On-time:Q",format=".2f")])
        draw(chart,235)

    overview,customer=st.tabs(["Executive Overview","Customer & Experiment Analysis"])
    with overview:
        st.markdown('<div class="owl-title" style="margin:6px 0 12px">NIGHT OWL EXECUTIVE OVERVIEW</div>',unsafe_allow_html=True)
        cols=st.columns(6,gap="small")
        labels_values=[
            ("Total Delivered Orders",f"{total['orders']:,}",False),
            ("Total Night Orders",f"{night['orders']:,}",False),
            ("Night Order Share",pct(ratio(night["orders"],total["orders"])),False),
            ("Net GMV",compact_gmv(total["net"]),False),
            ("Night Contribution per Order",rupee(night["margin"]),night["margin"] is not None and night["margin"]<0),
            ("On-time Delivery Rate",pct(total["ontime"]),False)]
        for col,(label,value,loss) in zip(cols,labels_values):
            with col: card(label,value,loss)
        l,r=st.columns([1.65,1],gap="medium")
        with l:
            with st.container(border=True):
                panel_heading("Total Night Orders","By order date")
                d=night_m.groupby("date",as_index=False)["orders"].sum().rename(columns={"date":"Date","orders":"Night orders"})
                line_chart(d,"Date:T","Night orders:Q","Order date","Orders")
        with r:
            with st.container(border=True):
                panel_heading("Total Night Orders","By city")
                d=night_m.groupby("city",as_index=False)["orders"].sum().rename(columns={"city":"City","orders":"Night orders"})
                city_bars(d,"Night orders","Orders")
        l,r=st.columns([1,1.65],gap="medium")
        with l:
            with st.container(border=True):
                panel_heading("Night vs Day Contribution per Order","After delivery, packaging and night-store costs")
                contribution_chart()
        with r:
            with st.container(border=True):
                panel_heading("On-time Delivery Rate","By city and order period")
                ontime_chart()
        l,r=st.columns(2)
        with l: card("Average Order Value",rupee(total["aov"]))
        with r: card("Refund GMV Rate",pct(total["refund_rate"]))
        with st.expander("Day vs night details and drill-down",expanded=False):
            comparison=pd.DataFrame({
                "Day":[f"{day['orders']:,}",rupee(day["aov"]),pct(day["ontime"]),rupee(day["margin"]),pct(day["refund_rate"])],
                "Night":[f"{night['orders']:,}",rupee(night["aov"]),pct(night["ontime"]),rupee(night["margin"]),pct(night["refund_rate"])]
            },index=["Delivered orders","Average order value","On-time delivery","Contribution per order","Refund GMV rate"])
            st.dataframe(comparison,use_container_width=True)
            dims={"City":"city","Week":"week","Hour band":"hour_band","Experiment group":"group"}
            selection=st.selectbox("Break down by",list(dims.keys()))
            dimension=dims[selection]
            rows=[]
            for value,d in m.groupby(dimension):
                s=summary(d)
                rows.append({selection:GROUP_LABELS.get(value,value) if dimension=="group" else value,
                             "Orders":s["orders"],"Net GMV (₹)":round(s["net"],2),
                             "AOV (₹)":round(s["aov"],2),
                             "On-time (%)":round(s["ontime"]*100,2),
                             "Contribution / order (₹)":round(s["margin"],2),
                             "Refund rate (%)":round(s["refund_rate"]*100,2)})
            st.dataframe(pd.DataFrame(rows).set_index(selection),use_container_width=True)
            st.caption("Refunds are linked to the original delivered order. Night contribution includes the allocated store operating cost.")
    with customer:
        l,r=st.columns([1,1.8],gap="medium")
        with l:
            st.markdown('<div class="owl-top" style="min-height:88px"><div class="owl-title">NIGHT OWL CUSTOMER &amp; EXPERIMENT ANALYSIS</div></div>',unsafe_allow_html=True)
        with r:
            if is_full:
                insight="Free delivery increases night order frequency by 14.85%, and the night repeat rate is 85.72%. However, night deliveries generate a negative contribution of ₹21.52 per order. Focus on cost optimisation and targeted incentives before expanding."
            else:
                insight="The figures below reflect the selected filters. Review repeat usage, the free-delivery lift and contribution before deciding whether to expand."
            st.markdown(f'<div class="owl-insight"><strong>Key Business Insight:</strong><br>{escape(insight)}</div>',unsafe_allow_html=True)
        cols=st.columns(4,gap="small")
        for col,label,value in zip(cols,
            ["Total Night Customers","Repeat Night Customers","Night Repeat Rate","Free Delivery Lift"],
            [f"{n_customers:,}",f"{repeat_customers:,}",pct(repeat_rate),"—" if lift is None else f"{lift:+.2f}%"]):
            with col: card(label,value)
        l,r=st.columns(2,gap="medium")
        with l:
            with st.container(border=True):
                panel_heading("Free Delivery vs Control — Order Frequency","Night orders per assigned user")
                e=exp[["Orders / assigned user"]].reset_index()
                chart=alt.Chart(e).mark_bar(color=ORANGE,cornerRadiusEnd=2,size=66).encode(
                    x=alt.X("Group:N",title=None,sort=["Free delivery","Control"]),
                    y=alt.Y("Orders / assigned user:Q",title="Orders per assigned user",scale=alt.Scale(zero=True)),
                    tooltip=[alt.Tooltip("Group:N"),alt.Tooltip("Orders / assigned user:Q",format=".4f")])
                labels=alt.Chart(e).mark_text(dy=-8,color=TEXT,fontSize=12,fontWeight="bold").encode(
                    x=alt.X("Group:N",sort=["Free delivery","Control"]),
                    y="Orders / assigned user:Q",text=alt.Text("Orders / assigned user:Q",format=".4f"))
                draw(chart+labels,320)
        with r:
            with st.container(border=True):
                panel_heading("City-wise Night Repeat Rate","Repeat customers as a percentage of night customers")
                rows=[]
                for city,d in c.groupby("city"):
                    _,_,rate=repeat_summary(d)
                    rows.append({"City":city,"Repeat rate (%)":round(rate*100,2)})
                city_bars(pd.DataFrame(rows,columns=["City","Repeat rate (%)"]),"Repeat rate (%)","Repeat rate (%)",fmt=".2f",height=320,percent=True)
        st.caption("The experiment denominator is all assigned users, including those with no orders. Other filters restrict counted orders, not assigned users.")
        if set(groups)==set(GROUPS):
            with st.container(border=True):
                panel_heading("Weekly Free-delivery Lift","Orders per assigned user · free delivery vs control")
                rows=[]
                for w,part in m.groupby("week"):
                    p=c.loc[c["week"].eq(w)]
                    v=lift_of(experiment_summary(part,p,assigned,groups))
                    if v is not None: rows.append({"Week":int(w),"Lift (%)":round(v,2)})
                line_chart(pd.DataFrame(rows,columns=["Week","Lift (%)"]),"Week:O","Lift (%):Q","Week since launch","Lift (%)",210)
        with st.expander("Detailed A/B experiment results"):
            st.dataframe(exp.round(4),use_container_width=True)
            st.caption("Filtered figures are descriptive; see the full-period significance and confidence intervals in the project report.")
    st.caption("Zippto Night Owl · Source: cleaned orders, matched refunds and experiment assignments. All metrics update with the filters.")

if __name__=="__main__":
    main()
