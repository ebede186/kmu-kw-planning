# KW-Planung (BASE & PROMO) – Eigenständiges Tool

**Was ist neu?**
- Planung auf **Kalenderwoche (ISO-KW)**.
- **Plan-Typ**: `BASE` (Basisabsatz) oder `PROMO` (Aktionsplanung).
- **Promo-Felder**: `promo_name`, `discount_pct` (informativ; Preis kann separat gesetzt werden).
- Verteilung über **Kunde × Material × KW**: gleichmäßig, manuell, proportional zum Vorjahr, proportional zu einem gespeicherten Plan.
- **SQLite**-Datenbank wird mit Beispielwerten gebündelt (`data/sample.db`).

## Start
```bash
unzip hier_plan_tool_weekly.zip
cd hier_plan_tool_weekly
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Tabellen
- `dim_customer(customer_id, customer_name, parent_id, lvl)`
- `dim_material(material_id, material_name, parent_id, lvl)`
- `fact_history(year, iso_week, customer_id, material_id, qty, revenue, price)`
- `plan_header(plan_id, plan_name, year, plan_type, base_ref, created_at)`
- `plan_line(plan_id, year, iso_week, plan_type, customer_id, material_id, qty, revenue, price, promo_name, discount_pct, updated_at, updated_by)`

> Für produktiv: DB-URL in der Sidebar auf PostgreSQL/MS SQL umstellen. Die Verteilungslogik bleibt identisch.
