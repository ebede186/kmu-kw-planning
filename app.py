import streamlit as st
import pandas as pd
import numpy as np
from datetime import datetime
from modules.db import DB, init_schema, seed_sample
from modules.planning import expand_scope, join_history, distribute

st.set_page_config(page_title="KW-Planung – Basis vs. Aktion", layout="wide")
st.title("📅 Absatz-/Umsatzplanung auf Kalenderwoche (Basis & Aktion)")

# DB
st.sidebar.header("Datenquelle")
db_url = st.sidebar.text_input("SQLAlchemy URL", value="sqlite:///data/sample.db")
db = DB(db_url)
init_schema(db)
if st.sidebar.button("Beispieldaten laden/auffrischen"):
    seed_sample(db)
    st.sidebar.success("Beispieldaten geladen.")

# Dims & history
customers = db.read_df("SELECT * FROM dim_customer ORDER BY lvl, customer_id")
materials = db.read_df("SELECT * FROM dim_material ORDER BY lvl, material_id")
hist_years = db.read_df("SELECT DISTINCT year FROM fact_history ORDER BY year DESC")["year"].tolist()

# Settings
st.sidebar.header("Plan-Setup")
plan_name = st.sidebar.text_input("Plan-Name", value=f"PlanKW_{datetime.now().strftime('%Y%m%d_%H%M')}")
plan_year = st.sidebar.number_input("Plan-Jahr", value=int(datetime.now().year), step=1)
plan_type = st.sidebar.selectbox("Plan-Typ", options=["BASE", "PROMO"], help="PROMO = Aktionsplanung (rabattiert etc.)")
base_year = st.sidebar.selectbox("Vorjahresbasis", options=hist_years or [datetime.now().year - 1])

# Week selection
st.sidebar.header("Kalenderwochen")
weeks = list(range(1, 53))
wk_start = st.sidebar.number_input("KW von", value=1, min_value=1, max_value=52, step=1)
wk_end = st.sidebar.number_input("KW bis", value=4, min_value=wk_start, max_value=52, step=1)
sel_weeks = list(range(int(wk_start), int(wk_end) + 1))

# Scope
st.sidebar.header("Scope (Kunde × Material)")
c_node = st.sidebar.selectbox(
    "Kunden-Knoten",
    options=customers["customer_id"],
    index=int(customers["customer_id"].tolist().index("C-GRP"))
    if "C-GRP" in customers["customer_id"].tolist()
    else 0,
    format_func=lambda x: f"{x} – {customers.set_index('customer_id').loc[x,'customer_name']}",
)
m_node = st.sidebar.selectbox(
    "Material-Knoten",
    options=materials["material_id"],
    index=int(materials["material_id"].tolist().index("M-ALL"))
    if "M-ALL" in materials["material_id"].tolist()
    else 0,
    format_func=lambda x: f"{x} – {materials.set_index('material_id').loc[x,'material_name']}",
)

grid = expand_scope(customers, materials, c_node, m_node, sel_weeks)
hist = db.read_df("SELECT * FROM fact_history WHERE year=:y", {"y": base_year})
df = join_history(grid, hist, base_year)

st.subheader("🔎 Grain (Kunde × Material × KW) inkl. Vorjahr")
st.dataframe(df.head(200), use_container_width=True, hide_index=True)

# Distribution
st.divider()
st.subheader("🎛️ Verteilung & Ziele")
mode = st.selectbox(
    "Modus",
    options=[
        ("equal", "A: Gleichmäßig"),
        ("manual_only", "B: Nur manuelle Auswahl"),
        ("last_year", "C: Proportional Vorjahr (wöchentlich)"),
        ("scenario_base", "D: Proportional zu anderem gespeicherten Plan"),
    ],
    format_func=lambda x: x[1],
)[0]

col = st.columns(4)
with col[0]:
    total_qty = st.number_input("Ziel-Gesamtmenge (über alle Zeilen & KWs)", value=0.0, step=1000.0)
with col[1]:
    default_price = st.number_input("Einheitspreis (optional)", value=0.0, step=0.01)
with col[2]:
    total_rev = st.number_input("Ziel-Gesamtumsatz (optional)", value=0.0, step=1000.0)
with col[3]:
    manual_str = st.text_input(
        "Manuelle Ziele (optional)",
        help="Format: customer|material|kw, Kommagetrennt (z. B. C-ALDI-01|P-100|12)",
    )

manual_series = None
if manual_str:
    manual_series = pd.Series([s.strip() for s in manual_str.split(",") if s.strip()])

base_plan_df = None
if mode == "scenario_base":
    plans = db.read_df("SELECT plan_id, plan_name, plan_type, year FROM plan_header ORDER BY created_at DESC")
    if len(plans) == 0:
        st.warning("Kein Referenz-Plan vorhanden.")
    else:
        ref = st.selectbox(
            "Referenz-Plan",
            options=plans["plan_id"],
            format_func=lambda x: f"{x} – {plans.set_index('plan_id').loc[x,'plan_name']} ({plans.set_index('plan_id').loc[x,'plan_type']})",
        )
        base_plan_df = db.read_df(
            "SELECT customer_id, material_id, iso_week, qty as qty_plan FROM plan_line WHERE plan_id=:p", {"p": ref}
        )

preview = distribute(
    df,
    mode=mode,
    total_qty=(None if total_qty == 0 else total_qty),
    total_rev=(None if total_rev == 0 else total_rev),
    default_price=(None if default_price == 0 else default_price),
    manual_selection=manual_series,
    base_plan_df=base_plan_df,
)

# Promo fields
promo_name = None
discount_pct = None
if plan_type == "PROMO":
    st.info(
        "Aktionsplanung aktiv: Optional Aktionsname & Rabatt eingeben. Preis wird nicht automatisch rabattiert, kann aber über 'Einheitspreis' gesetzt werden."
    )
    c = st.columns(2)
    with c[0]:
        promo_name = st.text_input("Aktionsname", value="Promo-Woche")
    with c[1]:
        discount_pct = st.number_input("Rabatt in % (Info-Feld)", value=10.0, step=1.0)

# ---- Editor & Auto-Revenue ----
st.subheader("📋 Vorschau – geplante Werte (editierbar vor Speichern)")

editable = preview[["customer_id", "material_id", "iso_week", "qty_plan", "price_plan"]].copy()

edited = st.data_editor(
    editable,
    key="planning_editor",
    use_container_width=True,
    num_rows="dynamic",
    disabled=["customer_id", "material_id", "iso_week"],
)

# Auto-Revenue: live berechnen
edited_calc = edited.copy()
edited_calc["qty_plan"] = pd.to_numeric(edited_calc["qty_plan"], errors="coerce").fillna(0.0)
edited_calc["price_plan"] = pd.to_numeric(edited_calc["price_plan"], errors="coerce").fillna(0.0)
edited_calc["revenue_plan"] = edited_calc["qty_plan"] * edited_calc["price_plan"]

st.caption("Berechnete Vorschau (Umsatz = Menge × Preis)")
st.dataframe(
    edited_calc[["customer_id", "material_id", "iso_week", "qty_plan", "price_plan", "revenue_plan"]],
    use_container_width=True,
    hide_index=True,
)

# ---- Speichern ----
st.divider()
st.subheader("💾 Speichern")
if st.button("Plan speichern"):
    plan_id = f"{plan_name.replace(' ','_')}_{datetime.now().strftime('%H%M%S')}"
    db.execute(
        "INSERT INTO plan_header(plan_id, plan_name, year, plan_type, base_ref, created_at) VALUES (:a,:b,:c,:d,:e,:f)",
        {
            "a": plan_id,
            "b": plan_name,
            "c": int(plan_year),
            "d": plan_type,
            "e": None,
            "f": datetime.now().isoformat(),
        },
    )

    # Aus dem berechneten DataFrame speichern (inkl. revenue_plan)
    out = edited_calc.copy()
    out = out.rename(
        columns={
            "qty_plan": "qty",
            "price_plan": "price",
            "revenue_plan": "revenue",
        }
    )
    out["plan_id"] = plan_id
    out["year"] = int(plan_year)
    out["plan_type"] = plan_type
    out["promo_name"] = promo_name if plan_type == "PROMO" else None
    out["discount_pct"] = discount_pct if plan_type == "PROMO" else None
    out["updated_at"] = datetime.now().isoformat()
    out["updated_by"] = "planner"
    out = out[
        [
            "plan_id",
            "year",
            "iso_week",
            "plan_type",
            "customer_id",
            "material_id",
            "qty",
            "revenue",
            "price",
            "promo_name",
            "discount_pct",
            "updated_at",
            "updated_by",
        ]
    ]
    db.write_df(out, "plan_line", if_exists="append")
    st.success(f"Plan gespeichert: {plan_id} ({len(out)} Zeilen)")

# ---- Export ----
st.divider()
st.subheader("📦 Gespeicherte Pläne & Export")
plans = db.read_df("SELECT plan_id, plan_name, plan_type, year, created_at FROM plan_header ORDER BY created_at DESC")
st.dataframe(plans, use_container_width=True, hide_index=True)
if len(plans) > 0:
    pid = st.selectbox("Plan exportieren", options=plans["plan_id"])
    if st.button("CSV exportieren"):
        lines = db.read_df("SELECT * FROM plan_line WHERE plan_id=:pid", {"pid": pid})
        st.download_button(
            "Download CSV", data=lines.to_csv(index=False).encode("utf-8"), file_name=f"{pid}.csv", mime="text/csv"
        )

st.caption("Hinweis: Wochen sind ISO-KWs (1–52). Für produktiven Einsatz DB-URL umstellen (PostgreSQL, MS SQL, etc.).")
