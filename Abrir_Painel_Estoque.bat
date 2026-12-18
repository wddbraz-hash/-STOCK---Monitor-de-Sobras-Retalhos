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
@echo off
setlocal
set "DIR=%~dp0"
set "URL=http://localhost:8765/"

powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $r = Invoke-WebRequest -Uri '%URL%api/health' -TimeoutSec 2 -UseBasicParsing; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }"
if %errorlevel% neq 0 (
    echo Iniciando servidor do Painel ARDIS Stock...
    start "ARDIS Stock Dashboard" /min powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%DIR%Start-Dashboard.ps1" -Port 8765
    powershell -NoProfile -ExecutionPolicy Bypass -Command "for ($i=0; $i -lt 20; $i++) { try { $r = Invoke-WebRequest -Uri '%URL%api/health' -TimeoutSec 1 -UseBasicParsing; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; Start-Sleep -Milliseconds 300 }"
)

start "" "%URL%"