param(
    [Parameter(Mandatory = $true)]
    [string]$InputDocx,
    [Parameter(Mandatory = $true)]
    [string]$OutputPdf
)

$inputPath = (Resolve-Path -LiteralPath $InputDocx).Path
$outputDirectory = Split-Path -Parent $OutputPdf
if (-not (Test-Path -LiteralPath $outputDirectory)) {
    New-Item -ItemType Directory -Path $outputDirectory | Out-Null
}
$outputPath = [System.IO.Path]::GetFullPath($OutputPdf)

$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0

try {
    $doc = $word.Documents.Open($inputPath, $false, $false)
    foreach ($toc in $doc.TablesOfContents) {
        $toc.Update()
    }
    foreach ($story in $doc.StoryRanges) {
        $current = $story
        while ($null -ne $current) {
            $current.Fields.Update() | Out-Null
            $current = $current.NextStoryRange
        }
    }
    $doc.Repaginate()
    $doc.Save()
    $doc.ExportAsFixedFormat(
        $outputPath,
        17,
        $false,
        0,
        0,
        1,
        9999,
        0,
        $true,
        $true,
        1,
        $true,
        $true,
        $false
    )
    $pages = $doc.ComputeStatistics(2)
    Write-Output "PAGES=$pages"
    Write-Output "PDF=$outputPath"
    $doc.Close($false)
}
finally {
    $word.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
