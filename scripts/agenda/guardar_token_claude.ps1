# Guarda o token de 1 ano do Claude (gerado com `claude setup-token`) no cofre do PC
# (.cofre\chaves.env). Le o token da area de transferencia (o que voce copiou com Ctrl+C),
# junta as linhas quebradas pelo terminal, confere o formato e limpa a area de transferencia.
# O token nunca aparece na tela nem vai para o chat.
# Quem usa: scripts\agenda\rodar_agente.ps1 (Rodada da madrugada), so no processo dele.
# Criado em 02/12/2026; ler da area de transferencia desde 02/12/2026 (colar em tela vazia falhou).
$arq = "C:\Users\rods_\dev\fast-dashboard-limao\.cofre\chaves.env"
$bruto = Get-Clipboard -Raw
if (-not $bruto) { Write-Host "A area de transferencia esta vazia. Copie o token (Ctrl+C) e rode de novo. Nada foi salvo."; exit 1 }
$tok = ($bruto -replace '\s', '')
if ($tok -notmatch '^sk-ant-oat01-[A-Za-z0-9_\-]+$' -or $tok.Length -lt 80) {
  $ini = if ($tok.Length -ge 6) { $tok.Substring(0, 6) } else { $tok }
  Write-Host ("O que esta copiado nao parece o token do Claude (comeca com '" + $ini + "...', tem " + $tok.Length + " caracteres; o token comeca com sk-ant-oat01- e tem mais de 80). Nada foi salvo.")
  exit 1
}
$linhas = @()
if (Test-Path $arq) { $linhas = @(Get-Content $arq -Encoding UTF8 | Where-Object { $_ -notmatch '^CLAUDE_CODE_OAUTH_TOKEN=' }) }
$linhas += "CLAUDE_CODE_OAUTH_TOKEN=$tok"
[IO.File]::WriteAllLines($arq, [string[]]$linhas, (New-Object Text.UTF8Encoding($false)))
Set-Clipboard -Value " "
Write-Host ("Pronto. Token guardado em .cofre\chaves.env (" + $tok.Length + " caracteres, validade de 1 ano). A area de transferencia foi limpa. Pode avisar o Claude.")
