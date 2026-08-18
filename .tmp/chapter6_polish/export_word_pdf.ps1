param(
    [Parameter(Mandatory = $true)]
    [string]$DocPath
)

$ErrorActionPreference = 'Stop'

$outDir = 'D:\2\.tmp\chapter6_polish\word-render-v1'
$pdfPath = Join-Path $outDir 'chapter6-polished-v1.pdf'

New-Item -ItemType Directory -Path $outDir -Force | Out-Null

$word = $null
$doc = $null
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $doc = $word.Documents.Open($DocPath, $false, $true)
    $doc.ExportAsFixedFormat($pdfPath, 17)
    Write-Output $pdfPath
}
finally {
    if ($null -ne $doc) {
        $doc.Close($false)
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($doc)
    }
    if ($null -ne $word) {
        $word.Quit()
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($word)
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
