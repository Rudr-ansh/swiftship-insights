# SwiftShip Insights

A self-contained Streamlit demo for logistics exception detection and financial reconciliation.

## Run locally (VS Code / Windows PowerShell)

1. Extract this ZIP.
2. Open the extracted `swiftship-insights-ready` folder in VS Code.
3. Open Terminal > New Terminal.
4. Create and activate a virtual environment:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If activation is blocked:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

5. Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

6. Run:

```powershell
python -m streamlit run app.py
```

The app generates deterministic sample data and its SQLite database on first launch. No manual data setup is required.

## Deploy on Streamlit Community Cloud

1. Create a public GitHub repository.
2. Upload/push the contents of this folder to the repository root.
3. In Streamlit Community Cloud, create an app from that repository.
4. Set **Main file path** to `app.py`.
5. Deploy. The app has no login or secrets requirement.

The database and generated data are demo artifacts; Streamlit Cloud's local filesystem may reset on redeploy/restart. This project is intended as a synthetic-data demonstration, not a production-connected system.

## What it demonstrates

- 60 synthetic ERP orders, 228 tracking webhook deliveries (including a repeated event ID, out-of-order events, a conflicting status, an orphan and a malformed event), and 63 billing records.
- Idempotent inserts and quarantine of invalid source records with exact validation reasons.
- SLA breach, stalled shipment, cancelled-shipment billing, duplicate invoice, rate overcharge and orphan/conflict detection.
- Financial exposure by exception type and carrier, plus top financial corrective actions.
- Filterable exception queue with ERP, tracking and invoice evidence.
- Processing-batch audit, quarantine view and downloadable VP Operations handover report.
- Synthetic data only: dollar exposure is not a verified loss or recovered savings.

## Tests

```powershell
python -m pytest -v
```
