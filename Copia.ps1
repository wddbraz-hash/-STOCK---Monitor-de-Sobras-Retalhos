Conversation Log

Criei o painel HTML conectado ao vivo ao banco do ARDIS Stock e iniciei o servidor local em http://localhost:8765/. Estou validando agora a exibição das abas de Visão Geral, Entradas e Saídas e Estoque Atual no navegador.

Criei um painel HTML conectado em tempo real ao banco Ardis_Stock (ITAPEMA) para você acompanhar o estoque atual e todas as entradas e saídas de sobras/retalhos sempre que quiser.

Como acessar agora e no dia a dia
Já está no ar agora: acesse http://localhost:8765/ no seu navegador (o servidor local já está rodando em segundo plano).
Para abrir em qualquer dia (com 1 clique): dê um duplo clique em Abrir_Painel_Estoque.bat — ele inicia o servidor local se ainda não estiver ativo e abre o painel automaticamente no navegador.
O que o painel acompanha
Visão Geral & Fluxo:
Cards com Estoque Atual, Saldo Livre (Disponível), Entradas e Saídas no período (7, 30 ou 90 dias).
Gráfico diário comparando Entradas × Saídas (lidas de dbo.StockUpdateQueue).
Distribuição por endereço em SOBRAS, espessuras, porte dos retalhos e feed das 15 últimas movimentações.
Entradas e Saídas (Histórico completo):
Filtros por Tipo (Entradas, Saídas, Transferências), Recorte rápido (Hoje, Últimos 7 dias), Endereço, Espessura e Busca por código/material/medida.
Resumo dinâmico do total de peças e m² que entraram e saíram + botão Exportar CSV.
Estoque Atual (Sobras):
Alternância entre Por Posição (Detalhado) e Consolidado por Material, com ordenação por coluna, filtros por Porte (Grande >= 1,00 m², Médio, Pequeno), Disponibilidade e exportação para CSV ou Imprimir / PDF.
Atualização automática: a barra superior possui atualização automática a cada 30 segundos (Auto 30s) e botão Atualizar Agora.
Arquivos criados na pasta do projeto
Abrir_Painel_Estoque.bat — atalho para iniciar e abrir o painel.
Start-Dashboard.ps1 — servidor local que lê a configuração de STOCK.config e consulta o SQL Server (somente leitura).
index.html — interface visual do painel.
Relatorio_Estoque_Sobras_ARDIS_2026-12-17.pdf — relatório estático em PDF gerado anteriormente.

Durante a validação no navegador, o painel conectou corretamente (Online · ITAPEMA / Ardis_Stock), carregando as movimentações em tempo real (inclusive saídas registradas hoje, 17/12/2026). Se quiser, você pode criar um atalho do arquivo Abrir_Painel_Estoque.bat na sua Área de Trabalho ou fixar http://localhost:8765/ nos favoritos.

quero que  trasforme e mostre tambem a area de metros  em  quantidade de chapa  medida padrao  é 2750 x 1850 pra mdf 15 , 9 , 6 ,  e para   espesssura de 8mm é 2850 x 1850 ,  saber quantas chapas tenho juntando os retalhos.  as soma delas  como se fosse a chapa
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
