param(
    [int]$Port = 8765
)

$ErrorActionPreference = "Stop"
$BaseDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$HtmlPath = Join-Path $BaseDir "index.html"
$JsonOutPath = Join-Path $BaseDir "dados.json"

function Get-StockConnectionString {
    $server = "ITAPEMA"
    $db = "Ardis_Stock"
    $user = "ardisstock"
    $pass = "@dm1n@ak"
    $winAuth = $false

    $cfgPath = Join-Path $env:APPDATA "STOCK\STOCK.config"
    if (Test-Path $cfgPath) {
        try {
            [xml]$xml = Get-Content $cfgPath -Raw -Encoding UTF8
            $settings = $xml.configuration.userSettings.'ASMS2.Properties.Settings'.setting
            foreach ($s in $settings) {
                switch ($s.name) {
                    "SQLInstanceName" { if ($s.value) { $server = $s.value } }
                    "DBName" { if ($s.value) { $db = $s.value } }
                    "Username" { if ($s.value) { $user = $s.value } }
                    "Password" { if ($s.value) { $pass = $s.value } }
                    "UseWindowsAuthentication" { $winAuth = ($s.value -eq "True") }
                }
            }
        } catch { }
    }

    if ($winAuth) {
        return @{
            Server = $server; Database = $db
            ConnStr = "Server=$server;Database=$db;Integrated Security=True;Encrypt=False;TrustServerCertificate=True;"
        }
    }
    return @{
        Server = $server; Database = $db
        ConnStr = "Server=$server;Database=$db;User Id=$user;Password=$pass;Encrypt=False;TrustServerCertificate=True;"
    }
}

function Get-DashboardPayload([int]$Days) {
    if ($Days -lt 1) { $Days = 30 }
    if ($Days -gt 365) { $Days = 365 }

    $cfg = Get-StockConnectionString
    $conn = New-Object System.Data.SqlClient.SqlConnection($cfg.ConnStr)
    $conn.Open()
    try {
        # 1. Estoque atual + ItemId e Barcode reais de View_ItemLocationBalance
        $cmdStock = $conn.CreateCommand()
        $cmdStock.CommandText = @"
SELECT
    vs.ProductId,
    p.Name AS ProductName,
    vs.LocationName,
    vs.Quantity AS QtdEstoque,
    ISNULL(tr.ReservedQty, 0) AS QtdReservada,
    ISNULL(m.P365_ColorCode, '') AS CodCor,
    ISNULL(NULLIF(LTRIM(RTRIM(m.P330_SheetRef)), ''), ISNULL(m.P331_SheetRemark, p.Name)) AS Material,
    ISNULL(m.P329_SheetThick, 0) AS Espessura,
    ISNULL(ltVeio.Label, '') AS Veio,
    ISNULL(sd.P181_SheetL, 0) AS Comprimento,
    ISNULL(sd.P182_SheetW, 0) AS Largura,
    ISNULL(si.ItemIds, '') AS ItemIds,
    ISNULL(si.Barcodes, '') AS Barcodes, ISNULL(lotes.LotesInfo, '') AS LotesInfo
FROM dbo.view_Stock vs
JOIN dbo.Product p ON vs.ProductId = p.Id
LEFT JOIN dbo.Mat m ON p.P251_Mat = m.Id
LEFT JOIN dbo.LookupTableItems ltVeio ON m.P406_Veio = ltVeio.Id
LEFT JOIN dbo.SheetDim sd ON p.P252_SheetDim = sd.Id
LEFT JOIN (
    SELECT a.ProductId, SUM(a.ReservedQuantity - a.UsedQuantity) AS ReservedQty
    FROM dbo.Reservation a
    INNER JOIN dbo.Project b ON a.ProjectId = b.Id
    WHERE b.ReservationDate <= GETDATE()
    GROUP BY a.ProductId
    HAVING SUM(a.ReservedQuantity - a.UsedQuantity) > 0
) tr ON vs.ProductId = tr.ProductId
OUTER APPLY (
    SELECT
        STUFF((
            SELECT DISTINCT ', ' + CAST(s.ItemId AS VARCHAR(20))
            FROM dbo.View_ItemLocationBalance s
            WHERE s.ProductId = vs.ProductId AND s.LocationId = vs.LocationId AND s.ItemLocationQuantity > 0
            FOR XML PATH(''), TYPE
        ).value('.', 'NVARCHAR(MAX)'), 1, 2, '') AS ItemIds,
        STUFF((
            SELECT DISTINCT ', ' + LTRIM(RTRIM(CAST(s.P33x6_Barcode AS VARCHAR(50))))
            FROM dbo.View_ItemLocationBalance s
            WHERE s.ProductId = vs.ProductId AND s.LocationId = vs.LocationId AND s.ItemLocationQuantity > 0
              AND s.P33x6_Barcode IS NOT NULL AND LTRIM(RTRIM(CAST(s.P33x6_Barcode AS VARCHAR(50)))) <> ''
            FOR XML PATH(''), TYPE
        ).value('.', 'NVARCHAR(MAX)'), 1, 2, '') AS Barcodes
) si
OUTER APPLY (
    SELECT STUFF((
        SELECT ', ' + b.Name + ' (' + CAST(SUM(a.ReservedQuantity - a.UsedQuantity) AS VARCHAR(10)) + ' un.)'
        FROM dbo.Reservation a
        INNER JOIN dbo.Project b ON a.ProjectId = b.Id
        WHERE a.ProductId = vs.ProductId AND b.ReservationDate <= GETDATE()
          AND (a.ReservedQuantity - a.UsedQuantity) > 0
        GROUP BY b.Name
        FOR XML PATH(''), TYPE
    ).value('.', 'NVARCHAR(MAX)'), 1, 2, '') AS LotesInfo
) lotes
ORDER BY vs.LocationName, m.P329_SheetThick DESC, Material, sd.P181_SheetL DESC
"@
        $ad1 = New-Object System.Data.SqlClient.SqlDataAdapter($cmdStock)
        $dtStock = New-Object System.Data.DataTable
        $null = $ad1.Fill($dtStock)

        # 2. Movimentações (Entradas e Saídas)
        $cmdMov = $conn.CreateCommand()
        $cmdMov.CommandText = @"
SELECT
    q.QueueId, q.CreatedAt,
    CASE
        WHEN q.GavIdEntrada IS NOT NULL AND q.GavIdSaida IS NULL THEN 'ENTRADA'
        WHEN q.GavIdSaida IS NOT NULL AND q.GavIdEntrada IS NULL THEN 'SAIDA'
        WHEN q.GavIdSaida IS NOT NULL AND q.GavIdEntrada IS NOT NULL THEN 'TRANSFERENCIA'
        ELSE 'OUTRO'
    END AS Tipo,
    ISNULL(ls.Name, '') AS LocalSaida, ISNULL(le.Name, '') AS LocalEntrada,
    ISNULL(q.Qtde, 0) AS Qtde, q.ProdId AS ProductId,
    ISNULL(m.P365_ColorCode, '') AS CodCor,
    ISNULL(NULLIF(LTRIM(RTRIM(m.P330_SheetRef)), ''), ISNULL(m.P331_SheetRemark, ISNULL(p.Name, ''))) AS Material,
    ISNULL(m.P329_SheetThick, 0) AS Espessura,
    ISNULL(sd.P181_SheetL, 0) AS Comprimento,
    ISNULL(sd.P182_SheetW, 0) AS Largura
FROM dbo.StockUpdateQueue q
LEFT JOIN dbo.Location ls ON q.GavIdSaida = ls.Id
LEFT JOIN dbo.Location le ON q.GavIdEntrada = le.Id
LEFT JOIN dbo.Product p ON q.ProdId = p.Id
LEFT JOIN dbo.Mat m ON p.P251_Mat = m.Id
LEFT JOIN dbo.SheetDim sd ON p.P252_SheetDim = sd.Id
WHERE q.CreatedAt >= DATEADD(day, -@Days, CAST(GETDATE() AS date))
ORDER BY q.QueueId DESC
"@
        $null = $cmdMov.Parameters.Add("@Days", [System.Data.SqlDbType]::Int)
        $cmdMov.Parameters["@Days"].Value = $Days
        $ad2 = New-Object System.Data.SqlClient.SqlDataAdapter($cmdMov)
        $dtMov = New-Object System.Data.DataTable
        $null = $ad2.Fill($dtMov)
    } finally {
        $conn.Close()
    }

    $seenRes = @{}
    $stockList = New-Object System.Collections.Generic.List[object]
    foreach ($r in $dtStock.Rows) {
        $pidVal = [int]$r.ProductId
        $qtdEst = [int]$r.QtdEstoque
        $qtdResRaw = [int]$r.QtdReservada
        if (-not $seenRes.ContainsKey($pidVal)) { $seenRes[$pidVal] = $qtdResRaw }
        $remRes = $seenRes[$pidVal]
        $resAloc = [Math]::Min($qtdEst, $remRes)
        $seenRes[$pidVal] = $remRes - $resAloc
        $disp = $qtdEst - $resAloc

        $comp = [double]$r.Comprimento
        $larg = [double]$r.Largura
        $areaUnit = [Math]::Round(($comp / 1000.0) * ($larg / 1000.0), 4)
        $veioRaw = "$($r.Veio)".Trim()
        $veioFmt = if ($veioRaw -match "^(Comp|Length)") { "Comp." } elseif ($veioRaw -match "^(Larg|Width)") { "Larg." } else { "—" }

        $itemIdStr = "$($r.ItemIds)".Trim()
        if (-not $itemIdStr) { $itemIdStr = "$pidVal" }

        $stockList.Add([PSCustomObject]@{
            pid = $pidVal; itemId = $itemIdStr; barcode = "$($r.Barcodes)".Trim()
            name = "$($r.ProductName)"; loc = "$($r.LocationName)"
            cod = "$($r.CodCor)"; mat = "$($r.Material)"; esp = [double]$r.Espessura
            comp = $comp; larg = $larg; area = $areaUnit; veio = $veioFmt
            est = $qtdEst; res = $resAloc; disp = $disp; lotes = "$($r.LotesInfo)".Trim()
        })
    }

    $movList = New-Object System.Collections.Generic.List[object]
    foreach ($m in $dtMov.Rows) {
        $comp = [double]$m.Comprimento
        $larg = [double]$m.Largura
        $areaUnit = [Math]::Round(($comp / 1000.0) * ($larg / 1000.0), 4)
        $dt = [datetime]$m.CreatedAt
        $loc = if ("$($m.Tipo)" -eq "ENTRADA") { "$($m.LocalEntrada)" } elseif ("$($m.Tipo)" -eq "SAIDA") { "$($m.LocalSaida)" } else { "$($m.LocalSaida) -> $($m.LocalEntrada)" }

        $movList.Add([PSCustomObject]@{
            id = [int]$m.QueueId; pid = [int]$m.ProductId
            dt = $dt.ToString("yyyy-MM-dd HH:mm:ss"); day = $dt.ToString("yyyy-MM-dd")
            tipo = "$($m.Tipo)"; loc = $loc; cod = "$($m.CodCor)"; mat = "$($m.Material)"
            esp = [double]$m.Espessura; comp = $comp; larg = $larg; area = $areaUnit; qtd = [int]$m.Qtde
        })
    }

    $payload = [PSCustomObject]@{
        server = $cfg.Server; database = $cfg.Database
        generatedAt = (Get-Date).ToString("dd/MM/yyyy HH:mm:ss")
        days = $Days; stock = $stockList; movements = $movList
    }
    $jsonStr = ($payload | ConvertTo-Json -Depth 4 -Compress)
    [System.IO.File]::WriteAllText($JsonOutPath, $jsonStr, [System.Text.Encoding]::UTF8)
    return $jsonStr
}

function Send-Response($ctx, [int]$StatusCode, [string]$ContentType, [byte[]]$Bytes) {
    $resp = $ctx.Response
    $resp.StatusCode = $StatusCode
    $resp.ContentType = $ContentType
    $resp.Headers.Add("Cache-Control", "no-store, no-cache, must-revalidate")
    $resp.ContentLength64 = $Bytes.Length
    $resp.OutputStream.Write($Bytes, 0, $Bytes.Length)
    $resp.OutputStream.Close()
}

try { $null = Get-DashboardPayload -Days 90 } catch { Write-Warning $_.Exception.Message }

$listener = New-Object System.Net.HttpListener
$listener.Prefixes.Add("http://localhost:$Port/")
$listener.Start()
Write-Output "ARDIS Stock Dashboard listening on http://localhost:$Port/"

try {
    while ($listener.IsListening) {
        $ctx = $listener.GetContext()
        try {
            $path = $ctx.Request.Url.AbsolutePath
            if ($path -eq "/" -or $path -eq "/index.html") {
                Send-Response $ctx 200 "text/html; charset=utf-8" ([System.IO.File]::ReadAllBytes($HtmlPath))
            } elseif ($path -eq "/dados.json") {
                Send-Response $ctx 200 "application/json; charset=utf-8" ([System.IO.File]::ReadAllBytes($JsonOutPath))
            } elseif ($path -eq "/api/data") {
                $daysStr = $ctx.Request.QueryString["days"]
                $days = if ($daysStr -and ($daysStr -as [int])) { [int]$daysStr } else { 30 }
                $json = Get-DashboardPayload -Days $days
                Send-Response $ctx 200 "application/json; charset=utf-8" ([System.Text.Encoding]::UTF8.GetBytes($json))
            } else {
                Send-Response $ctx 404 "text/plain; charset=utf-8" ([System.Text.Encoding]::UTF8.GetBytes("Not Found"))
            }
        } catch {
            $errJson = (@{ error = $_.Exception.Message } | ConvertTo-Json -Compress)
            Send-Response $ctx 500 "application/json; charset=utf-8" ([System.Text.Encoding]::UTF8.GetBytes($errJson))
        }
    }
} finally {
    $listener.Stop()
}
