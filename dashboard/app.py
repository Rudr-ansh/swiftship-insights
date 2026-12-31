import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st
import pandas as pd
import plotly.express as px
from decimal import Decimal
from src.core import ensure_ready, dashboard_data, financial_summary, ingest, reconcile, reset_demo

st.set_page_config(page_title="SwiftShip Insights", page_icon="📦", layout="wide")
ensure_ready()

st.title("📦 SwiftShip Insights")
st.caption("Logistics intelligence, exception detection and financial reconciliation | Synthetic demonstration data")

orders, events, invoices, exceptions, quarantine, batches = dashboard_data()
summary = financial_summary()
total_orders = len(orders)
sla_count = sum(1 for x in exceptions if x["exception_type"]=="SLA breach")
overcharges = sum(1 for x in exceptions if x["exception_type"]=="Billing overcharge")
sla_rate = (sla_count/total_orders*100) if total_orders else 0

with st.sidebar:
    st.header("Controls")
    st.caption("Demo dataset is deterministic and can be safely reprocessed.")
    if st.button("Re-run ingestion (idempotency check)", use_container_width=True):
        result = ingest()
        reconcile()
        st.success(f"Ingestion complete: {result}")
        st.rerun()
    if st.button("Refresh reconciliation", use_container_width=True):
        st.success(f"Detected {reconcile()} exceptions.")
        st.rerun()
    if st.button("Reset demo data", type="secondary", use_container_width=True):
        result, count = reset_demo()
        st.success(f"Reset complete. {count} exceptions detected.")
        st.rerun()
    st.divider()
    carrier_filter = st.multiselect("Carrier", sorted({x["carrier"] for x in exceptions}), default=sorted({x["carrier"] for x in exceptions}))
    tier_filter = st.multiselect("Customer tier", ["Enterprise","Standard"], default=["Enterprise","Standard"])
    type_filter = st.multiselect("Exception type", sorted({x["exception_type"] for x in exceptions}), default=sorted({x["exception_type"] for x in exceptions}))

filtered = [x for x in exceptions if x["carrier"] in carrier_filter and x["customer_tier"] in tier_filter and x["exception_type"] in type_filter]
filtered_exposure = sum((Decimal(x["financial_impact"]) for x in filtered), Decimal("0.00"))

c1,c2,c3,c4 = st.columns(4)
c1.metric("Total billing exposure", f"${summary['total']:,.2f}")
c2.metric("SLA breach rate", f"{sla_rate:.1f}%", f"{sla_count} of {total_orders} orders")
c3.metric("Billing overcharges", str(overcharges))
c4.metric("Quarantined records", str(len(quarantine)))

st.info("All records and financial amounts are synthetic demo data. Exposure is not verified loss or recovered savings.")

left,right = st.columns(2)
with left:
    st.subheader("Financial exposure by carrier")
    carrier_df = pd.DataFrame([{"Carrier":k,"Exposure":float(v)} for k,v in summary["by_carrier"].items()])
    if not carrier_df.empty:
        st.plotly_chart(px.bar(carrier_df,x="Carrier",y="Exposure",title="USD exposure"), use_container_width=True)
with right:
    st.subheader("Exceptions by type")
    type_counts = pd.DataFrame([{"Exception":k,"Count":sum(1 for x in exceptions if x["exception_type"]==k)} for k in sorted({x["exception_type"] for x in exceptions})])
    if not type_counts.empty:
        st.plotly_chart(px.bar(type_counts,x="Exception",y="Count",title="Detected exceptions"), use_container_width=True)

st.subheader(f"Exception queue ({len(filtered)} matching records)")
if filtered:
    display = pd.DataFrame([{
        "Order":x["order_id"],"Type":x["exception_type"],"Carrier":x["carrier"],
        "Tier":x["customer_tier"],"Severity":x["severity"],
        "Financial impact (USD)":float(Decimal(x["financial_impact"])),
        "Description":x["description"],"Status":x["exception_status"]
    } for x in filtered])
    st.dataframe(display, use_container_width=True, hide_index=True)
    selected_id = st.selectbox("Inspect an exception", [x["exception_id"] for x in filtered], format_func=lambda v: next(f"{x['order_id']} · {x['exception_type']} · ${Decimal(x['financial_impact']):,.2f}" for x in filtered if x["exception_id"]==v))
    selected = next(x for x in filtered if x["exception_id"]==selected_id)
    order = next((x for x in orders if x["order_id"]==selected["order_id"]), None)
    ev = [x for x in events if x["order_id"]==selected["order_id"]]
    inv = [x for x in invoices if x["order_id"]==selected["order_id"]]
    st.markdown("### Evidence review")
    a,b,c = st.columns(3)
    with a:
        st.markdown("**ERP order**")
        st.json(order or {"warning":"No matching ERP order"})
    with b:
        st.markdown("**Tracking history**")
        st.dataframe(pd.DataFrame(ev), use_container_width=True, hide_index=True) if ev else st.write("No tracking events")
    with c:
        st.markdown("**Billing invoices**")
        st.dataframe(pd.DataFrame(inv), use_container_width=True, hide_index=True) if inv else st.write("No invoices")
else:
    st.warning("No exceptions match the selected filters.")

st.subheader("Top three financial corrective actions")
financial = sorted([x for x in exceptions if Decimal(x["financial_impact"])>0], key=lambda x:Decimal(x["financial_impact"]), reverse=True)[:3]
if financial:
    for i,x in enumerate(financial,1):
        st.markdown(f"**{i}. {x['order_id']} — {x['exception_type']} — ${Decimal(x['financial_impact']):,.2f}**")
        st.write(x["description"])

st.subheader("Operational handover and communication")
if st.button("Generate CUSTOMER_HANDOVER.md"):
    from src.reporting import write_handover
    path = write_handover()
    st.success(f"Generated {path}")
if (Path(__file__).resolve().parents[1]/"reports"/"CUSTOMER_HANDOVER.md").exists():
    st.download_button("Download customer handover", (Path(__file__).resolve().parents[1]/"reports"/"CUSTOMER_HANDOVER.md").read_text(encoding="utf-8"), file_name="CUSTOMER_HANDOVER.md")

with st.expander("Quarantine records"):
    st.dataframe(pd.DataFrame(quarantine), use_container_width=True, hide_index=True) if quarantine else st.write("No quarantined records.")
with st.expander("Ingestion batch audit"):
    st.dataframe(pd.DataFrame(batches), use_container_width=True, hide_index=True) if batches else st.write("No batch history.")
