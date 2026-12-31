from src.core import ROOT, init_db, generate_data, ingest, reconcile, connect, reset_demo

def setup_module():
    reset_demo()

def test_dataset_and_cancelled_statuses():
    with connect() as con:
        assert con.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 60
        rows = con.execute("""
            SELECT o.order_id, o.order_status, GROUP_CONCAT(t.event_status)
            FROM orders o JOIN tracking_events t ON o.order_id=t.order_id
            WHERE o.order_status='Cancelled' GROUP BY o.order_id
        """).fetchall()
        assert len(rows) == 2
        for row in rows:
            statuses = row[2].split(",")
            assert "Cancelled" in statuses
            assert "Delivered" not in statuses

def test_ingestion_idempotent():
    with connect() as con:
        before = tuple(con.execute("SELECT (SELECT COUNT(*) FROM orders),(SELECT COUNT(*) FROM tracking_events),(SELECT COUNT(*) FROM invoices)").fetchone())
    ingest()
    with connect() as con:
        after = tuple(con.execute("SELECT (SELECT COUNT(*) FROM orders),(SELECT COUNT(*) FROM tracking_events),(SELECT COUNT(*) FROM invoices)").fetchone())
    assert before == after

def test_reconciliation_and_quarantine():
    count = reconcile()
    with connect() as con:
        assert count > 0
        assert con.execute("SELECT COUNT(*) FROM quarantine_records").fetchone()[0] == 1
        assert con.execute("SELECT COUNT(*) FROM exceptions WHERE exception_type='Billing overcharge'").fetchone()[0] > 0
        assert con.execute("SELECT COUNT(*) FROM exceptions WHERE exception_type='SLA breach' AND order_id IN ('SS-0011','SS-0037')").fetchone()[0] == 0
