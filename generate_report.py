import json
import html
import subprocess
import urllib.request
from pathlib import Path
from datetime import datetime
import pandas as pd


def fmt_int(n: float | int) -> str:
    return f"{int(round(n)):,}".replace(",", ".")


def fmt_dec(n: float, decimals: int = 2) -> str:
    s = f"{n:,.{decimals}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_dim(val: float) -> str:
    if abs(val - round(val)) < 1e-6:
        return fmt_int(val)
    return fmt_dec(val, 1)


def sheet_std(esp: float) -> tuple[str, float]:
    if abs(float(esp) - 8.0) < 1e-6:
        return ("2850×1850", 2.85 * 1.85)
    return ("2750×1850", 2.75 * 1.85)


def normalize_veio(v: str) -> str:
    v = (v or "").strip()
    if not v:
        return "—"
    if v.lower().startswith("comp") or v.lower() == "length":
        return "Comp."
    if v.lower().startswith("larg") or v.lower() == "width":
        return "Larg."
    return v


def classify_band(area_m2: float) -> tuple[str, str]:
    if area_m2 >= 1.0:
        return ("Grande", "badge-green")
    if area_m2 >= 0.30:
        return ("Médio", "badge-blue")
    return ("Pequeno", "badge-gray")


def load_data(json_path: Path) -> pd.DataFrame:
    # Prefer live local API if running; fall back to cached JSON
    try:
        with urllib.request.urlopen("http://localhost:8765/api/data?days=7", timeout=5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        rows = []
        for r in payload["stock"]:
            rows.append({
                "ProductId": r["pid"],
                "ProductName": r["name"],
                "LocationName": r["loc"],
                "QtdEstoque": r["est"],
                "QtdReservada": r.get("resRaw", r["res"]),
                "CodCor": r["cod"],
                "RefMaterial": r["mat"],
                "DescMaterial": r["mat"],
                "Espessura": r["esp"],
                "Veio": r["veio"],
                "Comprimento": r["comp"],
                "Largura": r["larg"],
            })
        df = pd.DataFrame(rows)
    except Exception:
        with open(json_path, encoding="utf-8-sig") as f:
            data = json.load(f)
        df = pd.DataFrame(data)

    df["AreaUnitM2"] = (df["Comprimento"] / 1000.0) * (df["Largura"] / 1000.0)
    df["AreaTotalM2"] = df["AreaUnitM2"] * df["QtdEstoque"]

    # Allocate reservations across locations without double-counting shared ProductIds
    df["ResAloc"] = 0
    for _, grp in df.groupby("ProductId"):
        rem = int(grp["QtdReservada"].iloc[0])
        for idx in grp.index:
            take = min(int(df.at[idx, "QtdEstoque"]), rem)
            df.at[idx, "ResAloc"] = take
            rem -= take
    df["DispAloc"] = df["QtdEstoque"] - df["ResAloc"]
    df["AreaDispM2"] = df["AreaUnitM2"] * df["DispAloc"]
    df["SheetAreaStd"] = df["Espessura"].apply(lambda e: sheet_std(e)[1])
    df["ChapasEq"] = df["AreaTotalM2"] / df["SheetAreaStd"]
    df["ChapasDisp"] = df["AreaDispM2"] / df["SheetAreaStd"]
    df["VeioFmt"] = df["Veio"].apply(normalize_veio)
    bands = df["AreaUnitM2"].apply(classify_band)
    df["Faixa"] = [b[0] for b in bands]
    df["FaixaClass"] = [b[1] for b in bands]
    df["MatDisplay"] = df.apply(
        lambda r: (str(r["RefMaterial"]).strip() or str(r["DescMaterial"]).strip() or str(r["ProductName"]).strip()),
        axis=1,
    )
    return df


def build_location_svg(loc_df: pd.DataFrame) -> str:
    width = 680
    bar_h = 18
    row_h = 26
    pad_top = 10
    label_w = 72
    right_w = 185
    chart_w = width - label_w - right_w
    max_qty = max(int(loc_df["Pecas"].max()), 1)
    height = pad_top + len(loc_df) * row_h + 12

    lines = [
        f'<svg viewBox="0 0 {width} {height}" width="100%" xmlns="http://www.w3.org/2000/svg" style="font-family: \'Segoe UI\', Arial, sans-serif;">'
    ]
    for i, row in enumerate(loc_df.itertuples()):
        y = pad_top + i * row_h
        disp_w = (row.Disp / max_qty) * chart_w
        res_w = (row.Res / max_qty) * chart_w
        loc_name = html.escape(str(row.LocationName))
        lines.append(
            f'<text x="{label_w - 8}" y="{y + 13}" text-anchor="end" font-size="10.5" font-weight="600" fill="#1E293B">{loc_name}</text>'
        )
        lines.append(
            f'<rect x="{label_w}" y="{y}" width="{chart_w}" height="{bar_h}" rx="3" fill="#F1F5F9"/>'
        )
        if disp_w > 0:
            lines.append(
                f'<rect x="{label_w}" y="{y}" width="{disp_w:.1f}" height="{bar_h}" rx="3" fill="#059669"/>'
            )
        if res_w > 0:
            lines.append(
                f'<rect x="{label_w + disp_w:.1f}" y="{y}" width="{res_w:.1f}" height="{bar_h}" rx="2" fill="#F59E0B"/>'
            )
        text_x = label_w + chart_w + 8
        lines.append(
            f'<text x="{text_x}" y="{y + 13}" font-size="9.8" fill="#334155" font-weight="600">{fmt_int(row.Pecas)} un. · {fmt_dec(row.AreaM2, 1)} m² · {fmt_dec(row.ChapasEq, 1)} ch.</text>'
        )
    lines.append("</svg>")
    return "\n".join(lines)


def build_thickness_svg(thick_df: pd.DataFrame, total_area: float) -> str:
    width = 345
    row_h = 36
    bar_h = 15
    label_w = 46
    right_w = 138
    chart_w = width - label_w - right_w
    max_area = max(float(thick_df["AreaM2"].max()), 1.0)
    height = 10 + len(thick_df) * row_h + 6
    colors = ["#2563EB", "#0EA5E9", "#14B8A6", "#6366F1"]

    lines = [
        f'<svg viewBox="0 0 {width} {height}" width="100%" xmlns="http://www.w3.org/2000/svg" style="font-family: \'Segoe UI\', Arial, sans-serif;">'
    ]
    for i, row in enumerate(thick_df.itertuples()):
        y = 8 + i * row_h
        bw = (row.AreaM2 / max_area) * chart_w
        pct = (row.AreaM2 / total_area * 100.0) if total_area else 0.0
        col = colors[i % len(colors)]
        std_lbl, _ = sheet_std(row.Espessura)
        lines.append(
            f'<text x="{label_w - 6}" y="{y + 12}" text-anchor="end" font-size="11" font-weight="700" fill="#1E293B">{fmt_dim(row.Espessura)} mm</text>'
        )
        lines.append(
            f'<rect x="{label_w}" y="{y}" width="{chart_w}" height="{bar_h}" rx="3" fill="#F1F5F9"/>'
        )
        lines.append(
            f'<rect x="{label_w}" y="{y}" width="{bw:.1f}" height="{bar_h}" rx="3" fill="{col}"/>'
        )
        lines.append(
            f'<text x="{label_w + chart_w + 7}" y="{y + 12}" font-size="9.5" font-weight="700" fill="#1E40AF">{fmt_dec(row.AreaM2, 1)} m² · {fmt_dec(row.ChapasEq, 1)} ch.</text>'
        )
        lines.append(
            f'<text x="{label_w}" y="{y + 27}" font-size="8.6" fill="#64748B">{fmt_int(row.Pecas)} un. ({fmt_dec(row.ChapasDisp, 1)} ch. liv.) · chapa {std_lbl}</text>'
        )
    lines.append("</svg>")
    return "\n".join(lines)


def build_html(df: pd.DataFrame) -> str:
    total_pecas = int(df["QtdEstoque"].sum())
    total_disp = int(df["DispAloc"].sum())
    total_res = int(df["ResAloc"].sum())
    raw_res_dedup = int(df.drop_duplicates("ProductId")["QtdReservada"].sum())
    total_skus = int(df["ProductId"].nunique())
    total_linhas = len(df)
    total_area = float(df["AreaTotalM2"].sum())
    total_area_disp = float(df["AreaDispM2"].sum())
    total_chapas = float(df["ChapasEq"].sum())
    total_chapas_disp = float(df["ChapasDisp"].sum())

    loc_df = (
        df.groupby("LocationName", as_index=False)
        .agg(
            Linhas=("ProductId", "count"),
            Pecas=("QtdEstoque", "sum"),
            Res=("ResAloc", "sum"),
            Disp=("DispAloc", "sum"),
            AreaM2=("AreaTotalM2", "sum"),
            AreaDispM2=("AreaDispM2", "sum"),
            ChapasEq=("ChapasEq", "sum"),
            ChapasDisp=("ChapasDisp", "sum"),
        )
        .sort_values(["Pecas", "AreaM2"], ascending=[False, False])
    )

    thick_df = (
        df.groupby("Espessura", as_index=False)
        .agg(
            Linhas=("ProductId", "count"),
            Pecas=("QtdEstoque", "sum"),
            Disp=("DispAloc", "sum"),
            AreaM2=("AreaTotalM2", "sum"),
            ChapasEq=("ChapasEq", "sum"),
            ChapasDisp=("ChapasDisp", "sum"),
        )
        .sort_values("AreaM2", ascending=False)
    )

    band_order = ["Grande", "Médio", "Pequeno"]
    band_df = (
        df.groupby("Faixa", as_index=False)
        .agg(
            Linhas=("ProductId", "count"),
            Pecas=("QtdEstoque", "sum"),
            Disp=("DispAloc", "sum"),
            AreaM2=("AreaTotalM2", "sum"),
            ChapasEq=("ChapasEq", "sum"),
        )
    )
    band_df["Order"] = band_df["Faixa"].apply(lambda x: band_order.index(x))
    band_df = band_df.sort_values("Order")

    # Material consolidation (CodCor + Espessura)
    mat_df = (
        df.groupby(["CodCor", "Espessura"], as_index=False)
        .agg(
            MatDesc=("MatDisplay", lambda s: s.mode().iloc[0] if len(s.mode()) else s.iloc[0]),
            SKUs=("ProductId", "nunique"),
            Pecas=("QtdEstoque", "sum"),
            Res=("ResAloc", "sum"),
            Disp=("DispAloc", "sum"),
            AreaM2=("AreaTotalM2", "sum"),
            ChapasEq=("ChapasEq", "sum"),
            ChapasDisp=("ChapasDisp", "sum"),
            MaxArea=("AreaUnitM2", "max"),
        )
        .sort_values("AreaM2", ascending=False)
    )
    # Find largest dimensions per (CodCor, Espessura)
    max_dims = {}
    for (cod, esp), grp in df.groupby(["CodCor", "Espessura"]):
        best = grp.sort_values("AreaUnitM2", ascending=False).iloc[0]
        max_dims[(cod, esp)] = f"{fmt_dim(best['Comprimento'])} × {fmt_dim(best['Largura'])}"

    loc_svg = build_location_svg(loc_df)
    thick_svg = build_thickness_svg(thick_df, total_area)

    # Stacked bar widths for size bands
    band_colors = {"Grande": "#059669", "Médio": "#2563EB", "Pequeno": "#94A3B8"}
    band_labels = {
        "Grande": "Grande (≥ 1,00 m²)",
        "Médio": "Médio (0,30–0,99 m²)",
        "Pequeno": "Pequeno / Tira (< 0,30 m²)",
    }
    band_bar_segments = []
    band_cards_html = []
    for row in band_df.itertuples():
        pct = (row.AreaM2 / total_area * 100.0) if total_area else 0.0
        col = band_colors[row.Faixa]
        band_bar_segments.append(
            f'<div style="width:{pct:.2f}%;background:{col};height:100%;" title="{band_labels[row.Faixa]}"></div>'
        )
        band_cards_html.append(
            f"""
            <div class="band-row">
              <div class="band-dot" style="background:{col};"></div>
              <div class="band-name">{band_labels[row.Faixa]}</div>
              <div class="band-vals"><strong>{fmt_int(row.Pecas)}</strong> un. · <strong>{fmt_dec(row.AreaM2, 1)} m²</strong> · <strong>{fmt_dec(row.ChapasEq, 1)} ch.</strong> ({fmt_dec(pct, 1)}%)</div>
            </div>
            """
        )

    # Material summary rows
    mat_rows_html = []
    for idx, row in enumerate(mat_df.itertuples(), start=1):
        pct = (row.AreaM2 / total_area * 100.0) if total_area else 0.0
        maior = max_dims.get((row.CodCor, row.Espessura), "—")
        disp_cls = "zero-disp" if row.Disp == 0 else "ok-disp"
        mat_rows_html.append(
            f"""
            <tr>
              <td class="num muted">{idx}</td>
              <td class="code">{html.escape(str(row.CodCor))}</td>
              <td class="mat">{html.escape(str(row.MatDesc))}</td>
              <td class="num">{fmt_dim(row.Espessura)} mm</td>
              <td class="num">{fmt_int(row.SKUs)}</td>
              <td class="num bold">{fmt_int(row.Pecas)}</td>
              <td class="num amber">{fmt_int(row.Res) if row.Res > 0 else "—"}</td>
              <td class="num {disp_cls}">{fmt_int(row.Disp)}</td>
              <td class="num bold">{fmt_dec(row.AreaM2, 2)}</td>
              <td class="num bold" style="color:#1E40AF;">{fmt_dec(row.ChapasEq, 2)}</td>
              <td class="num {disp_cls}">{fmt_dec(row.ChapasDisp, 2)}</td>
              <td class="num nowrap">{maior}</td>
            </tr>
            """
        )

    # Detailed inventory grouped by location
    loc_sections_html = []
    for loc_row in loc_df.itertuples():
        sub = df[df["LocationName"] == loc_row.LocationName].sort_values(
            ["Espessura", "MatDisplay", "AreaUnitM2", "Comprimento"],
            ascending=[False, True, False, False],
        )
        detail_rows = []
        for r in sub.itertuples():
            disp_cls = "zero-disp" if r.DispAloc == 0 else "ok-disp"
            res_str = fmt_int(r.ResAloc) if r.ResAloc > 0 else "—"
            detail_rows.append(
                f"""
                <tr>
                  <td class="code">{html.escape(str(r.CodCor))}</td>
                  <td class="mat">{html.escape(str(r.MatDisplay))}</td>
                  <td class="num">{fmt_dim(r.Espessura)}</td>
                  <td class="num">{fmt_dim(r.Comprimento)}</td>
                  <td class="num">{fmt_dim(r.Largura)}</td>
                  <td class="num">{fmt_dec(r.AreaUnitM2, 2)}</td>
                  <td class="num" style="color:#1E40AF;font-weight:700;">{fmt_dec(r.ChapasEq, 2)}</td>
                  <td class="num bold">{fmt_int(r.QtdEstoque)}</td>
                  <td class="num amber">{res_str}</td>
                  <td class="num {disp_cls}">{fmt_int(r.DispAloc)}</td>
                  <td class="center"><span class="badge {r.FaixaClass}">{r.Faixa}</span></td>
                </tr>
                """
            )
        loc_sections_html.append(
            f"""
            <div class="loc-block">
              <div class="loc-header">
                <div class="loc-title">
                  <span class="loc-pill">SOBRAS</span>
                  <span>Endereço: <strong>{html.escape(str(loc_row.LocationName))}</strong></span>
                </div>
                <div class="loc-stats">
                  <span><strong>{fmt_int(loc_row.Linhas)}</strong> SKUs</span>
                  <span>·</span>
                  <span><strong>{fmt_int(loc_row.Pecas)}</strong> peças</span>
                  <span>·</span>
                  <span class="amber-txt"><strong>{fmt_int(loc_row.Res)}</strong> res.</span>
                  <span>·</span>
                  <span class="green-txt"><strong>{fmt_int(loc_row.Disp)}</strong> disp.</span>
                  <span>·</span>
                  <span><strong>{fmt_dec(loc_row.AreaM2, 2)} m²</strong></span>
                  <span>·</span>
                  <span style="color:#1E40AF;"><strong>≈ {fmt_dec(loc_row.ChapasEq, 2)} ch.</strong></span>
                </div>
              </div>
              <table class="data-table detail-table">
                <thead>
                  <tr>
                    <th style="width:10mm;">Cód.</th>
                    <th style="width:55mm;">Material / Padrão</th>
                    <th class="num" style="width:10mm;">Esp.</th>
                    <th class="num" style="width:15mm;">Comp.</th>
                    <th class="num" style="width:15mm;">Larg.</th>
                    <th class="num" style="width:15mm;">Área m²</th>
                    <th class="num" style="width:12mm;">Chapas</th>
                    <th class="num" style="width:10mm;">Est.</th>
                    <th class="num" style="width:10mm;">Res.</th>
                    <th class="num" style="width:10mm;">Disp.</th>
                    <th class="center" style="width:18mm;">Porte</th>
                  </tr>
                </thead>
                <tbody>
                  {''.join(detail_rows)}
                </tbody>
              </table>
            </div>
            """
        )

    top2_qty = int(loc_df.head(2)["Pecas"].sum())
    top2_area = float(loc_df.head(2)["AreaM2"].sum())
    top2_pct_area = top2_area / total_area * 100.0
    grande_row = band_df[band_df["Faixa"] == "Grande"].iloc[0]
    grande_pct = grande_row["AreaM2"] / total_area * 100.0
    generated_at = datetime.now().strftime("%d/%m/%Y às %H:%M")

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8" />
<title>Relatório de Estoque - ARDIS STOCK (Sobras e Retalhos)</title>
<style>
  @page {{
    size: A4 portrait;
    margin: 13mm 11mm 14mm 11mm;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Arial, sans-serif;
    color: #0F172A;
    font-size: 9.5px;
    line-height: 1.38;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}
  .hero {{
    background: linear-gradient(135deg, #0F172A 0%, #1E293B 65%, #1E3A8A 100%);
    color: #FFFFFF;
    border-radius: 8px;
    padding: 16px 20px;
    margin-bottom: 12px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .hero h1 {{
    margin: 0 0 4px 0;
    font-size: 18px;
    font-weight: 700;
    letter-spacing: -0.2px;
  }}
  .hero .sub {{
    font-size: 10.5px;
    color: #CBD5E1;
  }}
  .hero-meta {{
    text-align: right;
    font-size: 9.5px;
    color: #E2E8F0;
    line-height: 1.5;
  }}
  .hero-pill {{
    display: inline-block;
    background: rgba(59, 130, 246, 0.28);
    border: 1px solid rgba(147, 197, 253, 0.45);
    color: #DBEAFE;
    padding: 2px 8px;
    border-radius: 99px;
    font-size: 9px;
    font-weight: 600;
    margin-bottom: 4px;
  }}
  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 10px;
    margin-bottom: 12px;
  }}
  .kpi {{
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-top: 3px solid #2563EB;
    border-radius: 7px;
    padding: 10px 12px;
  }}
  .kpi.green {{ border-top-color: #059669; }}
  .kpi.amber {{ border-top-color: #D97706; }}
  .kpi.slate {{ border-top-color: #475569; }}
  .kpi-label {{
    font-size: 8.5px;
    text-transform: uppercase;
    letter-spacing: 0.4px;
    color: #64748B;
    font-weight: 700;
  }}
  .kpi-val {{
    font-size: 18px;
    font-weight: 800;
    color: #0F172A;
    margin: 2px 0;
    font-variant-numeric: tabular-nums;
  }}
  .kpi-sub {{
    font-size: 8.5px;
    color: #475569;
  }}
  .panel {{
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 7px;
    padding: 11px 13px;
    margin-bottom: 11px;
  }}
  .panel-title {{
    font-size: 11px;
    font-weight: 700;
    color: #0F172A;
    margin: 0 0 8px 0;
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 1px solid #F1F5F9;
    padding-bottom: 5px;
  }}
  .legend {{
    font-size: 8.5px;
    font-weight: 600;
    color: #475569;
    display: flex;
    gap: 10px;
  }}
  .legend span {{ display: inline-flex; align-items: center; gap: 4px; }}
  .dot {{ width: 8px; height: 8px; border-radius: 2px; display: inline-block; }}
  .two-col {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
    margin-bottom: 11px;
  }}
  .stacked-bar {{
    height: 14px;
    border-radius: 5px;
    overflow: hidden;
    display: flex;
    background: #F1F5F9;
    margin: 4px 0 10px 0;
  }}
  .band-row {{
    display: flex;
    align-items: center;
    gap: 7px;
    padding: 4px 0;
    border-bottom: 1px dashed #F1F5F9;
    font-size: 9px;
  }}
  .band-row:last-child {{ border-bottom: none; }}
  .band-dot {{ width: 9px; height: 9px; border-radius: 2px; flex-shrink: 0; }}
  .band-name {{ flex: 1; font-weight: 600; color: #1E293B; }}
  .band-vals {{ color: #475569; font-variant-numeric: tabular-nums; }}
  .insights {{
    background: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-left: 3.5px solid #2563EB;
    border-radius: 6px;
    padding: 9px 12px;
  }}
  .insights-title {{
    font-size: 10px;
    font-weight: 700;
    color: #1E3A8A;
    margin-bottom: 4px;
  }}
  .insights ul {{
    margin: 0;
    padding-left: 16px;
    color: #334155;
    font-size: 9px;
  }}
  .insights li {{ margin-bottom: 2px; }}

  .page-break {{ page-break-before: always; break-before: page; }}
  .section-heading {{
    font-size: 13px;
    font-weight: 800;
    color: #0F172A;
    margin: 0 0 3px 0;
  }}
  .section-sub {{
    font-size: 9px;
    color: #64748B;
    margin: 0 0 10px 0;
  }}

  table.data-table {{
    width: 100%;
    border-collapse: collapse;
    font-variant-numeric: tabular-nums;
  }}
  table.data-table thead {{ display: table-header-group; }}
  table.data-table tr {{ break-inside: avoid; page-break-inside: avoid; }}
  table.data-table th {{
    background: #1E293B;
    color: #FFFFFF;
    font-size: 8px;
    font-weight: 700;
    text-align: left;
    padding: 5px 4px;
    border-bottom: 1.5px solid #0F172A;
  }}
  table.data-table th.num, table.data-table td.num {{ text-align: right; }}
  table.data-table th.center, table.data-table td.center {{ text-align: center; }}
  table.data-table td {{
    padding: 3.6px 4px;
    border-bottom: 1px solid #E2E8F0;
    font-size: 8px;
    color: #1E293B;
    vertical-align: middle;
  }}
  table.data-table tbody tr:nth-child(even) {{ background: #F8FAFC; }}
  table.detail-table td {{ font-size: 7.7px; padding: 3px 3.5px; }}
  td.code {{ font-family: Consolas, monospace; font-weight: 700; color: #0F172A; }}
  td.mat {{ font-weight: 500; }}
  td.bold {{ font-weight: 700; }}
  td.muted {{ color: #64748B; }}
  td.nowrap {{ white-space: nowrap; }}
  td.amber {{ color: #B45309; font-weight: 600; }}
  td.ok-disp {{ color: #047857; font-weight: 700; }}
  td.zero-disp {{ color: #DC2626; font-weight: 700; }}

  .badge {{
    display: inline-block;
    padding: 1px 5px;
    border-radius: 99px;
    font-size: 7px;
    font-weight: 700;
  }}
  .badge-green {{ background: #D1FAE5; color: #065F46; }}
  .badge-blue {{ background: #DBEAFE; color: #1E40AF; }}
  .badge-gray {{ background: #E2E8F0; color: #334155; }}

  .loc-block {{ margin-bottom: 14px; }}
  .loc-header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    background: #F1F5F9;
    border: 1px solid #CBD5E1;
    border-left: 4px solid #0F172A;
    border-radius: 5px;
    padding: 6px 10px;
    margin-bottom: 5px;
    break-after: avoid;
    page-break-after: avoid;
  }}
  .loc-title {{
    display: flex;
    align-items: center;
    gap: 7px;
    font-size: 10.5px;
    color: #0F172A;
  }}
  .loc-pill {{
    background: #0F172A;
    color: #FFFFFF;
    font-size: 7.5px;
    font-weight: 700;
    padding: 2px 6px;
    border-radius: 4px;
    letter-spacing: 0.4px;
  }}
  .loc-stats {{
    display: flex;
    gap: 6px;
    font-size: 8.5px;
    color: #334155;
    font-variant-numeric: tabular-nums;
  }}
  .amber-txt {{ color: #B45309; }}
  .green-txt {{ color: #047857; }}
  .footnote {{
    margin-top: 8px;
    font-size: 8px;
    color: #64748B;
  }}
</style>
</head>
<body>

  <!-- PÁGINA 1: PAINEL EXECUTIVO -->
  <div class="hero">
    <div>
      <div class="hero-pill">ARDIS STOCK · INVENTÁRIO DE SOBRAS E RETALHOS</div>
      <h1>Relatório Visual de Estoque</h1>
      <div class="sub">Visão gerencial e inventário completo de chapas/retalhos armazenados no depósito SOBRAS</div>
    </div>
    <div class="hero-meta">
      <div><strong>Servidor:</strong> ITAPEMA</div>
      <div><strong>Banco:</strong> Ardis_Stock</div>
      <div><strong>Extração:</strong> {generated_at}</div>
      <div><strong>Escopo:</strong> 100% Retalhos (-R)</div>
    </div>
  </div>

  <div class="kpi-grid">
    <div class="kpi">
      <div class="kpi-label">Estoque Físico Total</div>
      <div class="kpi-val">{fmt_int(total_pecas)} un.</div>
      <div class="kpi-sub">{fmt_int(total_skus)} SKUs · ≈ <strong>{fmt_dec(total_chapas, 1)} chapas eq.</strong></div>
    </div>
    <div class="kpi slate">
      <div class="kpi-label">Área &amp; Chapas Equivalentes</div>
      <div class="kpi-val">{fmt_dec(total_area, 2)} m²</div>
      <div class="kpi-sub"><strong>≈ {fmt_dec(total_chapas, 2)} ch.</strong> (2750×1850 / 8mm 2850×1850)</div>
    </div>
    <div class="kpi green">
      <div class="kpi-label">Saldo Livre (Disponível)</div>
      <div class="kpi-val">{fmt_int(total_disp)} un.</div>
      <div class="kpi-sub">{fmt_dec(total_area_disp, 2)} m² · <strong>≈ {fmt_dec(total_chapas_disp, 1)} ch. livres</strong></div>
    </div>
    <div class="kpi amber">
      <div class="kpi-label">Reservas &amp; Variedade</div>
      <div class="kpi-val">{fmt_int(total_res)} un.</div>
      <div class="kpi-sub">{fmt_int(len(mat_df))} materiais · {fmt_int(len(loc_df))} endereços</div>
    </div>
  </div>

  <div class="panel">
    <div class="panel-title">
      <span>Distribuição por Endereço de Armazenagem (SOBRAS)</span>
      <div class="legend">
        <span><i class="dot" style="background:#059669;"></i> Disponível</span>
        <span><i class="dot" style="background:#F59E0B;"></i> Reservado</span>
      </div>
    </div>
    {loc_svg}
  </div>

  <div class="two-col">
    <div class="panel" style="margin-bottom:0;">
      <div class="panel-title"><span>Área e Peças por Espessura</span></div>
      {thick_svg}
    </div>
    <div class="panel" style="margin-bottom:0;">
      <div class="panel-title"><span>Aproveitamento por Porte do Retalho</span></div>
      <div class="stacked-bar">
        {''.join(band_bar_segments)}
      </div>
      {''.join(band_cards_html)}
    </div>
  </div>

  <div class="insights" style="margin-top:11px;">
    <div class="insights-title">Destaques Operacionais do Estoque Atual</div>
    <ul>
      <li><strong>Concentração física:</strong> Os endereços <strong>CH-ESP</strong> e <strong>AMD</strong> reúnem <strong>{fmt_int(top2_qty)} peças</strong> ({fmt_dec(top2_area, 1)} m² — <strong>{fmt_dec(top2_pct_area, 1)}%</strong> de toda a área em estoque).</li>
      <li><strong>Alto potencial de reaproveitamento:</strong> Os <strong>{fmt_int(grande_row['Pecas'])} retalhos grandes (≥ 1,00 m²)</strong> representam <strong>{fmt_dec(grande_pct, 1)}%</strong> da área total ({fmt_dec(grande_row['AreaM2'], 1)} m²), sendo prioritários para otimização de corte.</li>
      <li><strong>Reservas ativas:</strong> Há <strong>{fmt_int(raw_res_dedup)} un.</strong> em reservas de projetos vigentes (<strong>{fmt_int(total_res)} un.</strong> alocadas sobre o saldo físico atual), restando <strong>{fmt_int(total_disp)} peças</strong> imediatamente disponíveis.</li>
    </ul>
  </div>

  <!-- PÁGINA 2: CONSOLIDADO POR MATERIAL -->
  <div class="page-break">
    <div class="section-heading">Consolidado por Material e Espessura ({fmt_int(len(mat_df))} Materiais)</div>
    <div class="section-sub">Ordenado por área total (m²). Conversão em chapas: padrão 2.750×1.850 mm (6/9/15 mm = 5,0875 m²) e 2.850×1.850 mm (8 mm = 5,2725 m²).</div>
    <table class="data-table">
      <thead>
        <tr>
          <th class="num" style="width:7mm;">#</th>
          <th style="width:12mm;">Cód.</th>
          <th style="width:55mm;">Material / Padrão</th>
          <th class="num" style="width:11mm;">Esp.</th>
          <th class="num" style="width:9mm;">SKUs</th>
          <th class="num" style="width:10mm;">Est.</th>
          <th class="num" style="width:9mm;">Res.</th>
          <th class="num" style="width:10mm;">Disp.</th>
          <th class="num" style="width:15mm;">Área m²</th>
          <th class="num" style="width:14mm;">Ch. Tot.</th>
          <th class="num" style="width:13mm;">Ch. Liv.</th>
          <th class="num" style="width:21mm;">Maior Peça</th>
        </tr>
      </thead>
      <tbody>
        {''.join(mat_rows_html)}
      </tbody>
    </table>
    <div class="footnote">Nota: Alguns materiais possuem reservas em projetos abertos superiores ao saldo físico pontual; nesses casos o saldo disponível é exibido como 0.</div>
  </div>

  <!-- PÁGINAS SEGUINTES: INVENTÁRIO COMPLETO POR LOCALIZAÇÃO -->
  <div class="page-break">
    <div class="section-heading">Inventário Completo de Retalhos por Endereço ({fmt_int(total_linhas)} Posições)</div>
    <div class="section-sub">Listagem integral ordenada por endereço, espessura, material e área decrescente. Unidades dimensionais em milímetros (mm).</div>
    {''.join(loc_sections_html)}
  </div>

</body>
</html>
"""


def main():
    base_dir = Path(r"C:\Users\wilian.braz\.gemini\antigravity\scratch\relatorio-estoque-ardis")
    base_dir.mkdir(parents=True, exist_ok=True)
    src_json = Path(r"C:\Users\wilian.braz\.gemini\antigravity\brain\304b4bbf-34f6-499f-a261-d60b5321c6ab\scratch\stock_data.json")
    df = load_data(src_json)

    html_content = build_html(df)
    html_path = base_dir / "relatorio_estoque_sobras.html"
    pdf_path = base_dir / "Relatorio_Estoque_Sobras_ARDIS_2026-12-17.pdf"
    html_path.write_text(html_content, encoding="utf-8")

    edge_exe = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    cmd = [
        edge_exe,
        "--headless=new",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}",
        html_path.as_uri(),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    print("Edge exit code:", res.returncode)
    if res.stderr:
        print("Stderr:", res.stderr.strip())
    if pdf_path.exists():
        print(f"PDF generated: {pdf_path} ({pdf_path.stat().st_size:,} bytes)")
    else:
        raise RuntimeError("PDF file was not created")


if __name__ == "__main__":
    main()
