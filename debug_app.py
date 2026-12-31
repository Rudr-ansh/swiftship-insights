
import streamlit as st

st.set_page_config(
    page_title="SwiftShip Diagnostic",
    layout="wide"
)

st.title("SwiftShip Insights")
st.success("Streamlit frontend is rendering successfully!")

st.metric("Total Orders", 60)
st.metric("Billing Exposure", "$1,250.00")

st.write("Testing dashboard rendering.")

st.bar_chart({
    "Orders": [10, 20, 30, 40]
})

