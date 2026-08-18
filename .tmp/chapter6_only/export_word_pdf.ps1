$ErrorActionPreference = 'Stop'
$inputDocx = (Resolve-Path -LiteralPath 'D:\2\TalentMatch2_仅第六章测试内容版.docx').Path
$outputDir = 'D:\2\.tmp\chapter6_only\word-render-v1'
$outputPdf = Join-Path $outputDir 'TalentMatch2_仅第六章测试内容版.pdf'
New-Item -ItemType Directory -Path $outputDir -Force | Out-Null

$word = $null
$document = $null
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $document = $word.Documents.Open($inputDocx, $false, $true)
    $document.ExportAsFixedFormat($outputPdf, 17)
}
finally {
    if ($null -ne $document) { $document.Close($false) }
    if ($null -ne $word) { $word.Quit() }
}

Get-Item -LiteralPath $outputPdf | Select-Object FullName, Length, LastWriteTime
