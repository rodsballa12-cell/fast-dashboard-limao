# Instala a tarefa "Stone Conexao Fast" (todo dia 05:00). Para desligar: Unregister-ScheduledTask -TaskName 'Stone Conexao Fast' -Confirm:$false
$acao = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File C:\Users\rods_\dev\fast-dashboard-limao\scripts\rodar_stone_api.ps1"
$gatilho = New-ScheduledTaskTrigger -Daily -At 5:00am
$cfg = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 15)
Register-ScheduledTask -TaskName "Stone Conexao Fast" -Action $acao -Trigger $gatilho -Settings $cfg -Force | Out-Null
Write-Host "Tarefa instalada."
