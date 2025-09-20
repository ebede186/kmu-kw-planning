
from __future__ import annotations
import pandas as pd
import numpy as np

def get_leaves(df_dim: pd.DataFrame, node_id_col: str, parent_col: str, start_node: str) -> pd.Series:
    children = df_dim.set_index(node_id_col)[parent_col].to_dict()
    child_map = {}
    for nid, pid in children.items():
        child_map.setdefault(pid, []).append(nid)
    leaves = []
    stack = [start_node]
    while stack:
        nid = stack.pop()
        kids = child_map.get(nid, [])
        if len(kids)==0:
            leaves.append(nid)
        else:
            stack.extend(kids)
    return pd.Series(leaves)

def expand_scope(customers: pd.DataFrame, materials: pd.DataFrame, c_node: str, m_node: str, weeks: list[int]) -> pd.DataFrame:
    c_ids = get_leaves(customers, "customer_id", "parent_id", c_node)
    m_ids = get_leaves(materials, "material_id", "parent_id", m_node)
    grid = pd.MultiIndex.from_product([c_ids, m_ids, weeks], names=["customer_id","material_id","iso_week"]).to_frame(index=False)
    return grid

def join_history(grid: pd.DataFrame, history: pd.DataFrame, base_year: int) -> pd.DataFrame:
    hist = history.loc[history["year"]==base_year].copy()
    m = grid.merge(hist, on=["customer_id","material_id","iso_week"], how="left", suffixes=("","_hist"))
    m["qty_hist"] = m["qty"].fillna(0.0)
    m["rev_hist"] = m["revenue"].fillna(0.0)
    m["price_hist"] = m["price"].fillna(np.nan)
    m = m.drop(columns=[c for c in ["year","qty","revenue","price"] if c in m.columns])
    return m

def distribute(df: pd.DataFrame, mode: str, total_qty: float | None, total_rev: float | None, default_price: float | None, manual_selection: pd.Series | None, base_plan_df: pd.DataFrame | None) -> pd.DataFrame:
    out = df.copy()
    if manual_selection is not None and len(manual_selection)>0:
        key = out["customer_id"].astype(str)+"|"+out["material_id"].astype(str)+"|"+out["iso_week"].astype(str)
        mask_targets = key.isin(manual_selection.astype(str))
    else:
        mask_targets = pd.Series(True, index=out.index)

    targets = out[mask_targets].copy()
    n = len(targets)
    if n == 0:
        return out.assign(qty_plan=0.0, price_plan=np.nan, revenue_plan=0.0)

    if mode == "equal":
        w = np.ones(n)
    elif mode == "last_year":
        w = targets["qty_hist"].to_numpy(dtype=float)
        if w.sum()==0: w = np.ones(n)
    elif mode == "scenario_base":
        if base_plan_df is None or "qty_plan" not in base_plan_df.columns:
            w = np.ones(n)
        else:
            key_base = base_plan_df["customer_id"].astype(str)+"|"+base_plan_df["material_id"].astype(str)+"|"+base_plan_df["iso_week"].astype(str)
            base_plan_df = base_plan_df.set_index(key_base)
            key_t = targets["customer_id"].astype(str)+"|"+targets["material_id"].astype(str)+"|"+targets["iso_week"].astype(str)
            base_qty = base_plan_df.reindex(key_t)["qty_plan"].fillna(0.0).to_numpy(dtype=float)
            w = base_qty if base_qty.sum()>0 else np.ones(n)
    elif mode == "manual_only":
        w = np.zeros(n)
    else:
        w = np.ones(n)

    qty = np.zeros(n) if mode=="manual_only" else (w / w.sum()) * float(total_qty if total_qty is not None else 0.0)

    if default_price is not None and not np.isnan(default_price):
        price = np.full(n, float(default_price))
        revenue = qty * price
    elif total_rev is not None and not np.isnan(total_rev):
        unit_price = float(total_rev) / float(total_qty) if (total_qty and total_qty>0) else np.nan
        price = np.full(n, unit_price)
        revenue = qty * price
    else:
        price = targets["price_hist"].to_numpy()
        revenue = qty * np.nan_to_num(price, nan=0.0)

    targets = targets.assign(qty_plan=qty, price_plan=price, revenue_plan=revenue)
    out = out.merge(targets[["customer_id","material_id","iso_week","qty_plan","price_plan","revenue_plan"]], on=["customer_id","material_id","iso_week"], how="left")
    out[["qty_plan","price_plan","revenue_plan"]] = out[["qty_plan","price_plan","revenue_plan"]].fillna(0)
    return out
