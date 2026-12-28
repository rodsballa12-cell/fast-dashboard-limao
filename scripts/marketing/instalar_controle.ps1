# Instala a tarefa "Controle Publicacao Fast" (a cada 10 minutos): confere a fila antes da hora, captura o que nao subiu e corrige no mesmo dia.
$acao = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File C:\Users\rods_\dev\fast-dashboard-limao\scripts\marketing\rodar_controle.ps1"
$gatilho = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 10) -RepetitionDuration (New-TimeSpan -Days 90)
$cfg = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 9)
Register-ScheduledTask -TaskName "Controle Publicacao Fast" -Action $acao -Trigger $gatilho -Settings $cfg -Force | Out-Null
Write-Host "Tarefa instalada. Para desligar:  Unregister-ScheduledTask -TaskName 'Controle Publicacao Fast' -Confirm:`$false"
