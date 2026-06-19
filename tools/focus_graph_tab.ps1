# focus_graph_tab.ps1
# Generalized helper — no hardcoded username, broker or terminal ID.
# Edits terminal.ini so the next MT5 launch opens the tester on the Graph tab
# (equity curve), with side panes hidden. Optionally positions the window.
#
# Usage:
#   powershell -File tools\focus_graph_tab.ps1 -DataFolder "C:\Users\you\AppData\Roaming\MetaQuotes\Terminal\<ID>"
#   powershell -File tools\focus_graph_tab.ps1 -DataFolder "<...>" -Left 1600 -Top 0 -Right 3200 -Bottom 1902
#
# Prefer the Python equivalent (bridge/mt5_window.py / the focus_graph_view MCP tool),
# which reads the data folder from your config automatically.

param(
    [Parameter(Mandatory=$true)][string]$DataFolder,
    [int]$Left = -1, [int]$Top = -1, [int]$Right = -1, [int]$Bottom = -1
)

$iniPath = Join-Path $DataFolder "config\terminal.ini"
if (-not (Test-Path $iniPath)) { Write-Host "terminal.ini not found at $iniPath"; exit 1 }

$enc = [System.Text.Encoding]::Unicode
$content = [System.IO.File]::ReadAllText($iniPath, $enc)

# Graph tab = 4 (Overview=0, Settings=1, Inputs=2, Backtest=3, Graph=4)
$content = $content -replace '(?m)^TesterTab=\d+', 'TesterTab=4'

# Optional window position (only if all four provided)
if ($Left -ge 0 -and $Top -ge 0 -and $Right -ge 0 -and $Bottom -ge 0) {
    $content = $content -replace '(?m)^Left=\d+',       "Left=$Left"
    $content = $content -replace '(?m)^Right=\d+',      "Right=$Right"
    $content = $content -replace '(?m)^Top=\d+',        "Top=$Top"
    $content = $content -replace '(?m)^Bottom=\d+',     "Bottom=$Bottom"
    $content = $content -replace '(?m)^Fullscreen=\d+', 'Fullscreen=0'
    $content = $content -replace '(?m)^Type=\d+',       'Type=1'
}

# Hide Navigator / left panes for a clean equity view
$content = $content -replace '(?s)(\[Pane-32843\][^\[]{0,400}?)IsVisible=\d+', '${1}IsVisible=0'
$content = $content -replace '(?s)(\[Pane-32845\][^\[]{0,400}?)IsVisible=\d+', '${1}IsVisible=0'
$content = $content -replace '(?s)(\[BarState-Bar7\][^\[]{0,400}?)Visible=\d+', '${1}Visible=0'

[System.IO.File]::WriteAllText($iniPath, $content, $enc)

if ($content -match 'TesterTab=4') { Write-Host "TesterTab=4 OK (Graph)" } else { Write-Host "FAIL TesterTab" }
