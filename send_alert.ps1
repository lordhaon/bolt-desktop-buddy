# Usage:  .\send_alert.ps1 "Backup finished"          (shows the text as-is)
#         .\send_alert.ps1 "Backup finished" -AI      (bot rephrases it in character)
param([Parameter(Mandatory)][string]$Text, [switch]$AI, [int]$Port = 5005)
$body = @{ text = $Text; ai = [bool]$AI } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:$Port/alert" -Body $body -ContentType "application/json" | Out-Null
