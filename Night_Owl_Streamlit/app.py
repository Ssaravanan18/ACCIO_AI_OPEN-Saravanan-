"""Zippto Night Owl — public interactive version of the Power BI analysis."""
from pathlib import Path
from zipfile import ZipFile
from datetime import date
import pandas as pd

DATA = Path(__file__).with_name("night_owl_data.zip")
CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
BANDS = ["00–04", "04–12", "12–18", "18–24"]
GROUPS = ["control", "free_delivery"]
GROUP_LABELS = {"control": "Control", "free_delivery": "Free delivery"}
ORANGE = "#F59E0B"
SLATE = "#7186A3"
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

def main():
    import streamlit as st
    import altair as alt
    st.set_page_config(page_title="Night Owl | Zippto", layout="wide")
    st.markdown("""
        <style>
        [data-testid="stMetric"] {border:1px solid rgba(127,140,160,.30);
            border-radius:10px;padding:14px 13px;}
        [data-testid="stMetricValue"] {font-variant-numeric:tabular-nums;}
        .block-container {padding-top:2rem;padding-bottom:2.5rem;}
        </style>
    """, unsafe_allow_html=True)
    st.title("Zippto Night Owl")
    st.caption("Business analysis · 28 September – 22 November 2026 · All times IST")
    metrics, counts, assigned = st.cache_data(load_data)()

    with st.sidebar:
        st.header("Report filters")
        cities = st.multiselect("City", CITIES, default=CITIES)
        dates = st.date_input("Order date", value=(START, END), min_value=START, max_value=END)
        weeks = st.multiselect("Weeks since launch", list(range(1,9)), default=list(range(1,9)))
        bands = st.multiselect("Hour band (IST)", BANDS, default=BANDS)
        groups = st.multiselect("Experiment group", GROUPS, default=GROUPS, format_func=GROUP_LABELS.get)
        st.caption("Night: 00:00–04:00. Day: all other hours.")
    if len(dates) != 2:
        st.info("Select both a start and an end date.")
        st.stop()
    if not cities or not weeks or not bands or not groups:
        st.info("Select at least one value in every filter.")
        st.stop()
    m = selected_data(metrics, cities, dates, weeks, bands, groups)
    c = selected_data(counts, cities, dates, weeks, bands, groups)
    if m.empty:
        st.warning("No orders match the selected filters.")
        st.stop()
    total = summary(m)
    night_m = m.loc[m["period"].eq("Night")]
    day_m = m.loc[m["period"].eq("Day")]
    night = summary(night_m)
    day = summary(day_m)
    n_customers, repeat_customers, repeat_rate = repeat_summary(c)
    exp = experiment_summary(m,c,assigned,groups)
    lift = lift_of(exp)
    is_full = (set(cities)==set(CITIES) and tuple(dates)==(START,END) and
               set(weeks)==set(range(1,9)) and set(bands)==set(BANDS) and set(groups)==set(GROUPS))

    def chart_frame(frame, kind, x, y, color=None, titles=None, horizontal=False):
        if frame.empty:
            st.caption("No matching data.")
            return
        titles = titles or [x,y]
        chart = alt.Chart(frame)
        if kind == "line":
            chart = chart.mark_line(point=True, color=ORANGE, strokeWidth=2.5)
            chart = chart.encode(x=alt.X(x, title=titles[0]), y=alt.Y(y,title=titles[1],scale=alt.Scale(zero=False)),
                                 tooltip=list(frame.columns))
        elif horizontal:
            chart = chart.mark_bar(color=ORANGE, cornerRadiusEnd=3).encode(
                x=alt.X(x,title=titles[0]), y=alt.Y(y,title=titles[1],sort="-x"), tooltip=list(frame.columns))
        else:
            chart = chart.mark_bar(color=ORANGE, cornerRadiusEnd=2).encode(
                x=alt.X(x,title=titles[0]),y=alt.Y(y,title=titles[1]),tooltip=list(frame.columns))
        if color is not None:
            chart = chart.encode(color=alt.Color(color, scale=alt.Scale(range=[SLATE,ORANGE])))
        st.altair_chart(chart.properties(height=260).interactive(), use_container_width=True)
    def period_chart(df, metric, title, rate=False):
        t=period_city_table(df,metric)
        if t.empty:
            st.caption("No matching data.")
            return
        t=t.reset_index().melt(id_vars="City",var_name="Period",value_name="Value").dropna()
        if rate: t["Value"]*=100
        t["Value"]=t["Value"].round(2)
        chart=alt.Chart(t).mark_bar(cornerRadiusEnd=2).encode(
            x=alt.X("City:N",title=None,sort=CITIES),
            xOffset=alt.XOffset("Period:N",sort=["Day","Night"]),
            y=alt.Y("Value:Q",title=title),
            color=alt.Color("Period:N",scale=alt.Scale(domain=["Day","Night"],range=[SLATE,ORANGE])),
            tooltip=[alt.Tooltip("City:N"),alt.Tooltip("Period:N"),alt.Tooltip("Value:Q",title=title,format=".2f")])
        st.altair_chart(chart.properties(height=260),use_container_width=True)
    def table(df):
        st.dataframe(df, use_container_width=True)

    overview, customer = st.tabs(["Executive Overview", "Customer & Experiment Analysis"])
    with overview:
        cols=st.columns(4)
        cols[0].metric("Delivered orders",f"{total['orders']:,}")
        cols[1].metric("Night orders",f"{night['orders']:,}")
        cols[2].metric("Night order share",pct(ratio(night["orders"],total["orders"])))
        cols[3].metric("Net GMV",rupee(total["net"],0),help="Gross GMV minus refunds matched to the original order.")
        cols=st.columns(4)
        cols[0].metric("Night contribution / order",rupee(night["margin"]),delta=("Loss per order" if night["margin"] is not None and night["margin"]<0 else None),delta_color="off")
        cols[1].metric("On-time delivery",pct(total["ontime"]))
        cols[2].metric("Average order value",rupee(total["aov"]))
        cols[3].metric("Refund GMV rate",pct(total["refund_rate"]))
        left,right=st.columns([1.5,1])
        with left:
            st.subheader("Night orders by date")
            d=night_m.groupby("date",as_index=False)["orders"].sum().rename(columns={"date":"Date","orders":"Night orders"})
            chart_frame(d,"line","Date:T","Night orders:Q",titles=["Order date","Night orders"])
        with right:
            st.subheader("Night orders by city")
            d=night_m.groupby("city",as_index=False)["orders"].sum().rename(columns={"city":"City","orders":"Night orders"})
            chart_frame(d,"bar","Night orders:Q","City:N",horizontal=True,titles=["Night orders",None])
        left,right=st.columns(2)
        with left:
            st.subheader("Contribution per order")
            period_chart(m,"margin","Contribution (₹)")
        with right:
            st.subheader("On-time delivery by city")
            period_chart(m,"ontime","On-time (%)",rate=True)
        st.subheader("Day vs night")
        comparison=pd.DataFrame({
            "Day":[day["orders"],rupee(day["aov"]),pct(day["ontime"]),rupee(day["margin"]),pct(day["refund_rate"])],
            "Night":[night["orders"],rupee(night["aov"]),pct(night["ontime"]),rupee(night["margin"]),pct(night["refund_rate"])]
        },index=["Delivered orders","Average order value","On-time delivery","Contribution per order","Refund GMV rate"])
        table(comparison.astype(str))
        st.subheader("Explore the results")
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
        table(pd.DataFrame(rows).set_index(selection))
        st.caption("Refunds are assigned to the original delivered order. Night contribution includes the allocated store operating cost.")
    with customer:
        cols=st.columns(4)
        cols[0].metric("Night customers",f"{n_customers:,}")
        cols[1].metric("Repeat night customers",f"{repeat_customers:,}")
        cols[2].metric("Night repeat rate",pct(repeat_rate))
        cols[3].metric("Free delivery lift", "—" if lift is None else f"{lift:+.2f}%")
        left,right=st.columns(2)
        with left:
            st.subheader("Orders per assigned user")
            a=exp[["Orders / assigned user"]].reset_index()
            chart_frame(a,"bar","Group:N","Orders / assigned user:Q",titles=[None,"Night orders per assigned user"])
        with right:
            st.subheader("Night repeat rate by city")
            rows=[]
            for city,d in c.groupby("city"):
                _,_,rate=repeat_summary(d)
                rows.append({"City":city,"Repeat rate (%)":round(rate*100,2)})
            a=pd.DataFrame(rows,columns=["City","Repeat rate (%)"])
            chart_frame(a,"bar","Repeat rate (%):Q","City:N",horizontal=True,titles=["Repeat rate (%)",None])
        st.subheader("A/B experiment results")
        table(exp.round(4))
        st.caption("Rates use all assigned users, including those who placed no orders. Other filters restrict the counted orders, not the assigned-user denominator; filtered figures describe the selected orders and are not fresh randomized-treatment estimates.")
        if set(groups)==set(GROUPS):
            st.subheader("Weekly free-delivery lift")
            rows=[]
            for w,part in m.groupby("week"):
                p=c.loc[c["week"].eq(w)]
                v=lift_of(experiment_summary(part,p,assigned,groups))
                if v is not None: rows.append({"Week":int(w),"Lift (%)":round(v,2)})
            a=pd.DataFrame(rows,columns=["Week","Lift (%)"])
            chart_frame(a,"line","Week:O","Lift (%):Q",titles=["Week since launch","Lift (%)"])
        if is_full:
            st.info("Key finding: Free delivery increased night order frequency by 14.85%, but night deliveries lost ₹21.52 per order. Review costs and test targeted offers before expanding.")
        else:
            st.caption("Results reflect the selected filters. See the project report for the full-period experiment and CFO recommendation.")
    st.divider()
    st.caption("Source: final delivered-order export, cleaned refunds and experiment assignments. This Streamlit dashboard uses grouped values and reassigned customer keys instead of the original raw order data.")

if __name__ == "__main__":
    main()
