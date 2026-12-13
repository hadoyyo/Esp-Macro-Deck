param([Parameter(Mandatory = $true)][string]$Sketch)

$ErrorActionPreference = 'Stop'
$ide  = 'C:\Program Files (x86)\Arduino'
$data = Join-Path $env:LOCALAPPDATA 'Arduino15'
$docs = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Arduino'

$folder = (Resolve-Path $Sketch).Path
$name   = Split-Path $folder -Leaf
$ino    = Join-Path $folder "$name.ino"
$out    = Join-Path $env:TEMP "esp_macro_deck_build\$name"
New-Item -ItemType Directory -Force $out | Out-Null

& "$ide\arduino-builder.exe" -compile `
    -hardware "$ide\hardware" -hardware "$data\packages" `
    -tools "$ide\tools-builder" -tools "$ide\hardware\tools\avr" -tools "$data\packages" `
    -built-in-libraries "$ide\libraries" -libraries "$docs\libraries" `
    -fqbn 'esp32:esp32:esp32wrover' -ide-version=10819 `
    -build-path $out -warnings=default $ino
exit $LASTEXITCODE
