$ErrorActionPreference = 'Stop'

$docPath = 'D:\2\TalentMatch2_仅第六章测试内容版_字体及精简表格.docx'
$outDir = 'D:\2\.tmp\chapter6_reformat\word-render-v3'
$pdfPath = Join-Path $outDir 'chapter6-reformatted-v3.pdf'

New-Item -ItemType Directory -Path $outDir -Force | Out-Null

$word = $null
$doc = $null
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $doc = $word.Documents.Open($docPath, $false, $true)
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
