from pathlib import Path
from decimal import Decimal
import json
from .core import ROOT, connect, financial_summary, dashboard_data

def write_handover():
    summary = financial_summary()
    orders, events, invoices, exceptions, _, _ = dashboard_data()
    order_map = {x["order_id"]:x for x in orders}
    event_map, invoice_map = {}, {}
    for x in events: event_map.setdefault(x["order_id"],[]).append(x)
    for x in invoices: invoice_map.setdefault(x["order_id"],[]).append(x)
    cats = sorted(summary["by_type"].items(), key=lambda x:x[1], reverse=True)
    carriers = sorted(summary["by_carrier"].items(), key=lambda x:x[1], reverse=True)
    top = sorted([x for x in exceptions if Decimal(x["financial_impact"])>0], key=lambda x:Decimal(x["financial_impact"]), reverse=True)[:3]
    lines = [
        "# SwiftShip Insights — Customer Handover",
        "",
        "**To:** VP of Operations, SwiftShip Logistics",
        "",
        "**Scope:** Demonstration using deterministic synthetic data. Figures are not verified company losses or recovered savings.",
        "",
        "## 1. Executive diagnosis",
        "",
        f"Recorded billing exposure: **${summary['total']:,.2f} USD**.",
        "",
        "### Exposure by exception type",
    ]
    lines += [f"- {k}: ${v:,.2f} USD" for k,v in cats if v]
    lines += ["", "### Exposure by carrier"]
    lines += [f"- {k}: ${v:,.2f} USD" for k,v in carriers if v]
    lines += ["", "## 2. Top three financial root causes"]
    for idx, ex in enumerate(top,1):
        oid = ex["order_id"]; order = order_map.get(oid)
        lines += ["", f"### {idx}. {ex['exception_type']} — {oid}", "",
                  f"- Carrier: {ex['carrier']}", f"- Tier: {ex['customer_tier']}",
                  f"- Finding: {ex['description']}",
                  f"- Recorded exposure: ${Decimal(ex['financial_impact']):,.2f} USD"]
        if order:
            lines += [f"- Order created: {order['order_created_at']}",
                      f"- Promised delivery: {order['promised_delivery_date']}",
                      f"- Order status: {order['order_status']}",
                      f"- Contracted rate: {order['currency']} {order['contracted_rate']}"]
        lines += ["", "**Invoice evidence:**"]
        ids = set(json.loads(ex["supporting_record_ids"]))
        for inv in invoice_map.get(oid,[]):
            if inv["invoice_id"] in ids:
                usd = Decimal(inv["invoice_amount"])*{"USD":Decimal("1"),"EUR":Decimal("1.08"),"GBP":Decimal("1.27"),"INR":Decimal("0.012")}[inv["currency"]]
                lines.append(f"- {inv['invoice_id']}: {inv['currency']} {inv['invoice_amount']} | invoice date {inv['invoice_date']} | normalized USD {usd:.2f}")
        lines += ["", "**Tracking evidence:**"]
        for event in event_map.get(oid,[]):
            lines.append(f"- {event['event_timestamp']} — {event['event_status']} — {event['location']}")
    # Drafts anchored to actual records
    if top:
        ex = top[0]; order = order_map.get(ex["order_id"])
        invs = [x for x in invoice_map.get(ex["order_id"],[]) if x["invoice_id"] in set(json.loads(ex["supporting_record_ids"]))]
        inv_text = ", ".join(f"{x['invoice_id']} ({x['currency']} {x['invoice_amount']}, {x['invoice_date']})" for x in invs) or "invoice reference pending verification"
        contracted = f"{order['currency']} {order['contracted_rate']}" if order else "contracted rate pending verification"
        lines += ["", "## 3. Ready-to-send communication drafts", "",
                  "### A. Carrier dispute email", "",
                  f"**Subject:** Billing review — {ex['order_id']} / {inv_text}", "",
                  f"Hello {ex['carrier']} Team,", "",
                  f"Our reconciliation review flagged order {ex['order_id']}. Finding: {ex['description']}",
                  f"ERP contracted rate: {contracted}. Relevant invoice(s): {inv_text}.",
                  "Please provide supporting authorization and billing documentation or issue the appropriate credit after review.",
                  "", "Regards,", "SwiftShip Operations", "",
                  "### B. Customer update email", "",
                  f"**Subject:** Shipment update — {ex['order_id']}", "",
                  "Hello,", "",
                  f"Our operations team is reviewing an exception associated with order {ex['order_id']}. We are validating the shipment and billing records and will provide a further update once the review is complete. No delivery or refund commitment is being made before verification.",
                  "", "Regards,", "SwiftShip Operations"]
    lines += ["", "## 4. Day 1 and next 30 days", "",
              "**Day 1:** Review high-value billing exceptions, validate source invoices and contracted rates, assign operational owners, and confirm the current exception queue.",
              "",
              "**Days 2–7:** Confirm SLA definitions, currency conversion rules, tolerance thresholds, dispute approvals and exception ownership with Finance and Operations.",
              "",
              "**Weeks 2–4:** Obtain approved ERP exports/API access, carrier tracking/webhook specifications and billing-ledger access. Validate mappings before a controlled pilot.",
              "", "## 5. Operations runbook", "",
              "**Carrier feed failure:** Record start time and carrier; check credentials and endpoint health; notify integration owner; preserve payloads; replay from last confirmed checkpoint; rerun reconciliation; verify counts and latest statuses; document resolution.",
              "",
              "**Quarantine growth:** Group by source and validation error; inspect raw payloads; identify source vs mapping defects; escalate repeated failures; correct approved mapping/upstream data; replay only after validation; verify counts.",
              "", "## 6. Proposed 30-day KPIs", "",
              "- Reconciliation coverage: at least 98% of eligible records matched.",
              "- Duplicate invoice rate: reduce by 50% from measured baseline.",
              "- SLA breach rate: reduce by 20% from measured baseline.",
              "- Quarantine resolution: 90% within one business day.",
              "- High-value billing exceptions: review 100% within two business days.",
              "- Manual reconciliation effort: reduce by 30% against a time-tracked baseline.",
              "", "## 7. Dependencies and limitations", "",
              "Production requires approved ERP access, carrier tracking/webhook access, billing-ledger access, agreed field mappings, contractual SLA definitions, currency-rate governance and named operational owners.",
              "",
              "This demonstration uses simulated ERP, carrier and billing feeds. Exposure is calculated from synthetic records and is not a verified loss, recovered amount or forecast of monthly savings.",
              ""]
    out = ROOT/"reports"/"CUSTOMER_HANDOVER.md"
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text("\n".join(lines),encoding="utf-8")
    return out
