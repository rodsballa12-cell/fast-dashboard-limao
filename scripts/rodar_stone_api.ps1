# Baixa as vendas no cartao da conexao com a Stone (so leitura), sobe os 2 arquivos cifrados e pede o refresh da nuvem.
# Tarefa agendada nao tem console: o rastro vai para _execucoes.log, no vault.
$Projeto = "C:\Users\rods_\dev\fast-dashboard-limao"
$log = "C:\Users\rods_\OneDrive\Documentos\Obsidian Vault\Cerebro_Claude\02-PROJETOS\Franquia_FAST_Limao\76_Briefings_Agentes\_execucoes.log"
function Registrar([string]$m) { Add-Content -Path $log -Value "$(Get-Date -Format 'yyyy-MM-dd HH:mm') [stone-api] $m" -Encoding UTF8 }
# Programa externo nao dispara try/catch: confira $LASTEXITCODE (e Continue local para o stderr do git nao virar erro).
function Passo([string]$Desc, [string]$Exe, [string[]]$Args2) {
  $ant = $ErrorActionPreference; $ErrorActionPreference = "Continue"
  try {
    $s = (& $Exe @Args2 2>&1 | Out-String).Trim()
    if ($LASTEXITCODE -ne 0) { Registrar "FALHOU: $Desc (codigo $LASTEXITCODE). $($s.Substring([Math]::Max(0, $s.Length - 400)))"; return $false }
    return $true
  } finally { $ErrorActionPreference = $ant }
}
Registrar "Inicio."
Set-Location $Projeto
if (-not (Passo "git pull" "git" @("pull", "--rebase", "--autostash", "-q"))) { exit 1 }
if (-not (Passo "abrir cofre" "python" @("-X", "utf8", "scripts\cofre.py", "abrir"))) { exit 1 }
# Se a conexao falhar, nada e gravado (tudo ou nada): o painel segue com o ultimo dado bom.
if (-not (Passo "baixar da Stone" "python" @("-X", "utf8", "scripts\stone_api.py"))) { exit 1 }
$arqs = @("data/stone_cartao.json.enc", "data/spa/stone_cartao.json.enc")
& git add -- @arqs
& git diff --cached --quiet -- @arqs
if ($LASTEXITCODE -eq 0) { Registrar "Sem novidade; nada a subir."; exit 0 }
if (-not (Passo "commit" "git" (@("commit", "-q", "-m", "stone: vendas no cartao pela conexao (rotina diaria)", "--") + $arqs))) { exit 1 }
if (-not (Passo "push" "git" @("push", "-q"))) { exit 1 }
Passo "refresh da nuvem" "gh" @("workflow", "run", "refresh.yml") | Out-Null
Registrar "Ok: vendas no cartao atualizadas e refresh pedido."
