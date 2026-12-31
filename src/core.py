from __future__ import annotations
import csv, json, random, sqlite3, hashlib
from pathlib import Path
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "swiftship.db"
AS_OF = datetime(2026, 12, 31, 6, 0, tzinfo=timezone.utc)
RATES = {"USD": Decimal("1"), "EUR": Decimal("1.08"), "GBP": Decimal("1.27"), "INR": Decimal("0.012")}
TOLERANCE = Decimal("2.00")
STATUSES = {"PickedUp", "InTransit", "Delayed", "OutForDelivery", "Delivered", "Cancelled"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders(
 order_id TEXT PRIMARY KEY, customer_id TEXT, customer_name TEXT, customer_tier TEXT,
 carrier TEXT, promised_delivery_date TEXT, contracted_rate TEXT, currency TEXT,
 order_status TEXT, order_created_at TEXT, raw_payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tracking_events(
 event_id TEXT PRIMARY KEY, order_id TEXT, carrier TEXT, event_status TEXT,
 event_timestamp TEXT, location TEXT, raw_payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS invoices(
 invoice_id TEXT PRIMARY KEY, order_id TEXT, carrier TEXT, invoice_amount TEXT,
 currency TEXT, invoice_date TEXT, invoice_status TEXT, raw_payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS quarantine_records(
 id INTEGER PRIMARY KEY AUTOINCREMENT, source_system TEXT, record_id TEXT,
 raw_payload TEXT, error TEXT, received_at TEXT DEFAULT CURRENT_TIMESTAMP,
 processing_status TEXT DEFAULT 'Open'
);
CREATE TABLE IF NOT EXISTS processing_batches(
 id INTEGER PRIMARY KEY AUTOINCREMENT, source_system TEXT, received INTEGER,
 processed INTEGER, duplicates INTEGER, quarantined INTEGER,
 processed_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS exceptions(
 exception_id TEXT PRIMARY KEY, order_id TEXT, exception_type TEXT, carrier TEXT,
 customer_tier TEXT, severity TEXT, description TEXT, financial_impact TEXT,
 detection_timestamp TEXT, exception_status TEXT DEFAULT 'Open',
 supporting_record_ids TEXT
);
"""

def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with connect() as con:
        con.executescript(SCHEMA)

def generate_data(force=False):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not force and (DATA_DIR/"orders.csv").exists() and (DATA_DIR/"tracking_events.json").exists() and (DATA_DIR/"invoices.csv").exists():
        return
    rng = random.Random(42)
    carriers = ["NorthStar", "BlueLine", "RapidFreight"]
    orders, events, invoices = [], [], []
    base = datetime(2026, 12, 25, tzinfo=timezone.utc)
    for i in range(1, 61):
        oid = f"SS-{i:04d}"
        carrier = carriers[(i-1) % 3]
        created = base + timedelta(hours=i)
        promised = created + timedelta(days=1 if i % 4 == 0 else 2)
        cancelled = i in (11, 37)
        rate = round(rng.uniform(45, 180), 2)
        tier = "Enterprise" if i % 3 == 0 else "Standard"
        orders.append({
            "order_id": oid, "customer_id": f"C-{(i%12)+1:03d}",
            "customer_name": f"Customer {(i%12)+1}", "customer_tier": tier,
            "carrier": carrier, "promised_delivery_date": promised.isoformat(),
            "contracted_rate": f"{rate:.2f}", "currency": "USD",
            "order_status": "Cancelled" if cancelled else "Active",
            "order_created_at": created.isoformat()
        })
        if cancelled:
            statuses = ["PickedUp", "InTransit", "Cancelled"]
        elif i % 10 == 0:
            statuses = ["PickedUp", "InTransit", "Delayed"]
        elif i % 9 == 0:
            statuses = ["PickedUp", "InTransit"]
        elif i % 13 == 0:
            statuses = ["PickedUp", "InTransit", "Delayed", "InTransit", "Delivered"]
        else:
            statuses = ["PickedUp", "InTransit", "OutForDelivery", "Delivered"]
        delivered_at = promised + timedelta(hours=6) if i % 5 == 0 else created + timedelta(hours=18)
        for j, status in enumerate(statuses):
            ts = delivered_at if status == "Delivered" else created + timedelta(hours=5 + j*6)
            if i % 7 == 0 and j == 2:
                ts -= timedelta(hours=10)
            events.append({
                "event_id": f"EV-{i:04d}-{j+1}", "order_id": oid, "carrier": carrier,
                "event_status": status, "event_timestamp": ts.isoformat(),
                "location": ["Origin Hub","Regional Hub","Destination Hub"][min(j,2)]
            })
        amount = rate + (18 if i % 8 == 0 else rng.uniform(-1.5, 1.5))
        currency = "EUR" if i % 14 == 0 else "USD"
        invoice_amount = amount / 1.08 if currency == "EUR" else amount
        invoices.append({
            "invoice_id": f"INV-{i:04d}", "order_id": oid, "carrier": carrier,
            "invoice_amount": f"{invoice_amount:.2f}", "currency": currency,
            "invoice_date": (created+timedelta(days=1)).strftime("%d/%m/%Y") if i%5==0 else (created+timedelta(days=1)).date().isoformat(),
            "invoice_status": "Credit" if i%17==0 else "Posted"
        })
    # Same webhook ID is deliberately repeated (idempotency test).
    events.append(dict(events[2]))
    # Conflicting event at same timestamp for SS-0002.
    seed = next(e for e in events if e["order_id"]=="SS-0002" and e["event_status"]=="InTransit")
    events.append({**seed, "event_id":"EV-CONFLICT-0002", "event_status":"Delivered"})
    events.extend([
        {"event_id":"EV-ORPHAN-1","order_id":"SS-9999","carrier":"BlueLine","event_status":"Delivered","event_timestamp":"2026-12-28T10:00:00+00:00","location":"Unknown"},
        {"event_id":"EV-BAD-1","order_id":"SS-0004","carrier":"","event_status":"Flying","event_timestamp":"not-a-date","location":"Unknown"}
    ])
    invoices.extend([
        {"invoice_id":"INV-ORPHAN-1","order_id":"SS-8888","carrier":"RapidFreight","invoice_amount":"88.00","currency":"USD","invoice_date":"2026-12-29","invoice_status":"Posted"},
        dict(invoices[4]),
        {**invoices[5], "invoice_id":"INV-DUP-0006B"}
    ])
    rng.shuffle(events)
    with (DATA_DIR/"orders.csv").open("w", newline="", encoding="utf-8") as f:
        w=csv.DictWriter(f, fieldnames=orders[0].keys()); w.writeheader(); w.writerows(orders)
    with (DATA_DIR/"invoices.csv").open("w", newline="", encoding="utf-8") as f:
        w=csv.DictWriter(f, fieldnames=invoices[0].keys()); w.writeheader(); w.writerows(invoices)
    (DATA_DIR/"tracking_events.json").write_text(json.dumps(events, indent=2), encoding="utf-8")

def parse_ts(value):
    dt = datetime.fromisoformat(str(value).strip().replace("Z","+00:00"))
    if dt.tzinfo is None: dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()

def parse_date(value):
    for fmt in ("%Y-%m-%d","%d/%m/%Y","%m/%d/%Y"):
        try: return datetime.strptime(str(value).strip(), fmt).date().isoformat()
        except ValueError: pass
    raise ValueError(f"Invalid date: {value}")

def quarantine(con, source, rid, row, error):
    exists = con.execute(
        "SELECT 1 FROM quarantine_records WHERE source_system=? AND record_id IS ? AND error=? LIMIT 1",
        (source, rid, str(error))
    ).fetchone()
    if not exists:
        con.execute(
            "INSERT INTO quarantine_records(source_system,record_id,raw_payload,error) VALUES(?,?,?,?)",
            (source, rid, json.dumps(row, default=str), str(error))
        )

def ingest():
    init_db()
    with (DATA_DIR/"orders.csv").open(encoding="utf-8") as f: orders = list(csv.DictReader(f))
    events = json.loads((DATA_DIR/"tracking_events.json").read_text(encoding="utf-8"))
    with (DATA_DIR/"invoices.csv").open(encoding="utf-8") as f: invoices = list(csv.DictReader(f))
    stats = {}
    with connect() as con:
        for source, rows in [("ERP",orders),("Tracking",events),("Billing",invoices)]:
            processed = duplicates = quarantined = 0
            for r in rows:
                rid = r.get("order_id") if source=="ERP" else r.get("event_id") if source=="Tracking" else r.get("invoice_id")
                try:
                    if source == "ERP":
                        required = ["order_id","customer_id","customer_tier","carrier","promised_delivery_date","contracted_rate","currency","order_status","order_created_at"]
                        if any(not str(r.get(k,"")).strip() for k in required): raise ValueError("Missing required ERP field")
                        rate = Decimal(r["contracted_rate"])
                        if not rate.is_finite() or rate < 0: raise ValueError("Invalid or negative contracted rate")
                        if r["currency"] not in RATES: raise ValueError("Unsupported currency")
                        if r["order_status"] not in {"Active","Cancelled"}: raise ValueError("Unrecognised order status")
                        vals = (r["order_id"],r["customer_id"],r.get("customer_name",""),r["customer_tier"],r["carrier"].strip(),parse_ts(r["promised_delivery_date"]),str(rate),r["currency"],r["order_status"],parse_ts(r["order_created_at"]),json.dumps(r))
                        sql = "INSERT OR IGNORE INTO orders VALUES(?,?,?,?,?,?,?,?,?,?,?)"
                    elif source == "Tracking":
                        if not r.get("event_id") or not r.get("order_id"): raise ValueError("Missing event_id or order_id")
                        if not r.get("carrier","").strip(): raise ValueError("Missing carrier identifier")
                        if r.get("event_status") not in STATUSES: raise ValueError("Unrecognised tracking status")
                        vals = (r["event_id"],r["order_id"],r["carrier"].strip(),r["event_status"],parse_ts(r["event_timestamp"]),r.get("location",""),json.dumps(r))
                        sql = "INSERT OR IGNORE INTO tracking_events VALUES(?,?,?,?,?,?,?)"
                    else:
                        if not r.get("invoice_id") or not r.get("order_id"): raise ValueError("Missing invoice_id or order_id")
                        amount = Decimal(str(r["invoice_amount"]))
                        if not amount.is_finite() or amount < 0: raise ValueError("Invalid or negative invoice amount")
                        if r["currency"] not in RATES: raise ValueError("Unsupported currency")
                        vals = (r["invoice_id"],r["order_id"],r["carrier"],str(amount),r["currency"],parse_date(r["invoice_date"]),r.get("invoice_status","Posted"),json.dumps(r))
                        sql = "INSERT OR IGNORE INTO invoices VALUES(?,?,?,?,?,?,?,?)"
                    cur = con.execute(sql, vals)
                    if cur.rowcount: processed += 1
                    else: duplicates += 1
                except (ValueError, ArithmeticError, KeyError, TypeError) as e:
                    quarantine(con, source, rid, r, e); quarantined += 1
            con.execute(
                "INSERT INTO processing_batches(source_system,received,processed,duplicates,quarantined) VALUES(?,?,?,?,?)",
                (source,len(rows),processed,duplicates,quarantined)
            )
            stats[source] = {"received":len(rows),"processed":processed,"duplicates":duplicates,"quarantined":quarantined}
    return stats

def money(amount, currency):
    return (Decimal(str(amount))*RATES[currency]).quantize(Decimal("0.01"))

def reconcile():
    init_db()
    with connect() as con:
        con.execute("DELETE FROM exceptions")
        orders = {r["order_id"]:dict(r) for r in con.execute("SELECT * FROM orders")}
        events = [dict(r) for r in con.execute("SELECT * FROM tracking_events")]
        invoices = [dict(r) for r in con.execute("SELECT * FROM invoices")]
        by_event, by_invoice = defaultdict(list), defaultdict(list)
        for e in events: by_event[e["order_id"]].append(e)
        for i in invoices: by_invoice[i["order_id"]].append(i)
        out = []
        def add(oid, typ, carrier, tier, severity, desc, impact, ids):
            eid = hashlib.sha1(f"{typ}|{oid or 'UNKNOWN'}|{'|'.join(sorted(ids))}".encode()).hexdigest()[:16]
            out.append((eid,oid,typ,carrier,tier,severity,desc,str(impact),AS_OF.isoformat(),json.dumps(ids)))
        for oid, order in orders.items():
            ev = sorted(by_event[oid], key=lambda x:x["event_timestamp"])
            ins = by_invoice[oid]
            latest = ev[-1] if ev else None
            # Cancelled orders are excluded from operational SLA/stall checks.
            if latest and order["order_status"] != "Cancelled":
                latest_ts = datetime.fromisoformat(latest["event_timestamp"])
                promised = datetime.fromisoformat(order["promised_delivery_date"])
                if latest["event_status"] == "Delivered" and latest_ts > promised:
                    hours = (latest_ts-promised).total_seconds()/3600
                    add(oid,"SLA breach",order["carrier"],order["customer_tier"],"High",f"Shipment delivered {hours:.1f} hours after promise.",Decimal("0.00"),[latest["event_id"]])
                elif latest["event_status"] not in {"Delivered","Cancelled"} and AS_OF > promised:
                    hours = (AS_OF-promised).total_seconds()/3600
                    add(oid,"SLA breach",order["carrier"],order["customer_tier"],"High",f"Shipment missed promised delivery by {hours:.1f} hours; latest status {latest['event_status']}.",Decimal("0.00"),[latest["event_id"]])
                if latest["event_status"] == "InTransit":
                    inactive = (AS_OF-latest_ts).total_seconds()/3600
                    if inactive > 48:
                        add(oid,"Stalled shipment",order["carrier"],order["customer_tier"],"Medium",f"Shipment remains InTransit with no update for {inactive:.1f} hours.",Decimal("0.00"),[latest["event_id"]])
                groups = defaultdict(set)
                for e in ev: groups[e["event_timestamp"]].add(e["event_status"])
                for stamp, statuses in groups.items():
                    if len(statuses)>1:
                        ids = [e["event_id"] for e in ev if e["event_timestamp"]==stamp]
                        add(oid,"Orphan or conflict",order["carrier"],order["customer_tier"],"High",f"Conflicting tracking statuses at {stamp}: {', '.join(sorted(statuses))}.",Decimal("0.00"),ids)
            # Cancelled shipment charges are fully exposed; credit notes excluded.
            if order["order_status"] == "Cancelled":
                chargeable = [x for x in ins if x["invoice_status"]!="Credit"]
                total = sum((money(x["invoice_amount"],x["currency"]) for x in chargeable),Decimal("0.00"))
                if total > 0:
                    add(oid,"Billing overcharge",order["carrier"],order["customer_tier"],"High","Carrier billed a cancelled shipment.",total,[x["invoice_id"] for x in chargeable])
            signatures = defaultdict(list)
            for inv in ins:
                if inv["invoice_status"]!="Credit":
                    signatures[(inv["carrier"],inv["invoice_amount"],inv["currency"],inv["invoice_date"])].append(inv)
            duplicate_ids = set()
            for group in signatures.values():
                if len(group)>1:
                    duplicate_ids.update(x["invoice_id"] for x in group)
                    if order["order_status"]!="Cancelled":
                        extra = group[1:]
                        impact = sum((money(x["invoice_amount"],x["currency"]) for x in extra),Decimal("0.00"))
                        add(oid,"Billing overcharge",order["carrier"],order["customer_tier"],"High","Duplicate carrier invoice detected for the same shipment and charge.",impact,[x["invoice_id"] for x in group])
            if order["order_status"]!="Cancelled":
                for inv in ins:
                    if inv["invoice_status"]=="Credit" or inv["invoice_id"] in duplicate_ids: continue
                    diff = money(inv["invoice_amount"],inv["currency"])-money(order["contracted_rate"],order["currency"])
                    if diff > TOLERANCE:
                        add(oid,"Billing overcharge",order["carrier"],order["customer_tier"],"High",f"Invoice {inv['invoice_id']} is ${diff:.2f} above contracted rate.",diff,[inv["invoice_id"]])
        for e in events:
            if e["order_id"] not in orders:
                add(e["order_id"],"Orphan or conflict",e["carrier"],"Unknown","High",f"Tracking event {e['event_id']} references an unknown ERP order.",Decimal("0.00"),[e["event_id"]])
        for inv in invoices:
            if inv["order_id"] not in orders:
                add(inv["order_id"],"Orphan or conflict",inv["carrier"],"Unknown","High",f"Invoice {inv['invoice_id']} references an unknown ERP order.",Decimal("0.00"),[inv["invoice_id"]])
        con.executemany("""INSERT OR REPLACE INTO exceptions
            (exception_id,order_id,exception_type,carrier,customer_tier,severity,description,financial_impact,detection_timestamp,supporting_record_ids)
            VALUES(?,?,?,?,?,?,?,?,?,?)""",out)
    return len(out)

def financial_summary():
    with connect() as con:
        rows = [dict(r) for r in con.execute("SELECT * FROM exceptions")]
    by_type, by_carrier = defaultdict(Decimal), defaultdict(Decimal)
    for r in rows:
        impact = Decimal(r["financial_impact"])
        by_type[r["exception_type"]] += impact
        by_carrier[r["carrier"]] += impact
    return {
        "total": sum(by_type.values(),Decimal("0.00")),
        "by_type": dict(by_type), "by_carrier": dict(by_carrier),
        "exceptions": rows
    }

def dashboard_data():
    with connect() as con:
        orders = [dict(r) for r in con.execute("SELECT * FROM orders ORDER BY order_id")]
        events = [dict(r) for r in con.execute("SELECT * FROM tracking_events ORDER BY event_timestamp")]
        invoices = [dict(r) for r in con.execute("SELECT * FROM invoices ORDER BY invoice_date")]
        exceptions = [dict(r) for r in con.execute("SELECT * FROM exceptions ORDER BY CAST(financial_impact AS REAL) DESC")]
        quarantine = [dict(r) for r in con.execute("SELECT * FROM quarantine_records ORDER BY id DESC")]
        batches = [dict(r) for r in con.execute("SELECT * FROM processing_batches ORDER BY id DESC")]
    return orders, events, invoices, exceptions, quarantine, batches

def ensure_ready():
    init_db()
    generate_data()
    with connect() as con:
        count = con.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    if count == 0:
        ingest()
    reconcile()

def reset_demo():
    init_db()
    with connect() as con:
        for table in ["exceptions","processing_batches","quarantine_records","tracking_events","invoices","orders"]:
            con.execute(f"DELETE FROM {table}")
    generate_data(force=True)
    return ingest(), reconcile()
