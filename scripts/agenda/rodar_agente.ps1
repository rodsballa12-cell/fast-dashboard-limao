# ATENCAO AO SALVAR: este arquivo precisa de BOM UTF-8.
# O Windows PowerShell 5.1 - o unico instalado na maquina do Rodrigo - le
# arquivo sem BOM usando a codepage do sistema, e isso quebra acento e
# travessao. Em 15/09/2026 o instalar_tarefas.ps1 foi gravado sem BOM de um
# Linux e nao rodou; este aqui rodaria, mas escreveria o cabecalho de todo
# briefing com caractere corrompido. Editor que salva "UTF-8 sem BOM" reintroduz
# o problema em silencio.
#
# Roda um cargo da empresa digital sem ninguem na frente do computador e
# grava o resultado no Obsidian, que sincroniza pro celular via OneDrive.
#
# Uso:  powershell -File rodar_agente.ps1 -Agente operacao-diaria
#
# Por que grava no vault e nao no repositorio: o briefing e leitura do
# Rodrigo, nao dado da empresa. Repositorio guarda o que a empresa sabe;
# vault guarda o que o dono leu.

param(
  [Parameter(Mandatory=$true)][string]$Agente,
  [switch]$Publicar,   # roda o cargo /publicar depois da ata (so o Conselho usa)
  [switch]$Ontem,      # rodada da madrugada: antes do meio-dia, o dia de referencia e ontem
  [string]$Projeto = "C:\Users\rods_\dev\fast-dashboard-limao",
  [string]$Destino = "C:\Users\rods_\OneDrive\Documentos\Obsidian Vault\Cerebro_Claude\02-PROJETOS\Franquia_FAST_Limao\76_Briefings_Agentes"
)

$ErrorActionPreference = "Stop"
# Dia de referencia. Desde 18/11/2026 os sete cargos rodam em fila as 00h40
# (instalar_tarefas.ps1 passa -Ontem), numa janela de cota em que nenhuma outra
# rotina do Rodrigo roda, e falam do dia que acabou de fechar: antes do
# meio-dia, a ata leva a data de ONTEM. Rodado a mao, sem -Ontem, vale hoje.
$agora = Get-Date
$data = if ($Ontem -and $agora.Hour -lt 12) { $agora.AddDays(-1).ToString("yyyy-MM-dd") } else { $agora.ToString("yyyy-MM-dd") }
$hora = $agora.ToString("HH:mm")

if (-not (Test-Path $Destino)) { New-Item -ItemType Directory -Path $Destino -Force | Out-Null }
$arquivo = Join-Path $Destino "$data-$Agente.md"

Set-Location $Projeto

# --- Onde a execucao deixa rastro -----------------------------------------
# Tarefa agendada nao tem console: tudo que este script escreve com
# Write-Output se perde no ar. Em 15/09/2026 a Operacao das 11h30 rodou, a ata
# nao apareceu em docs/atas/ e nao havia um unico lugar onde olhar por que.
# O log fica ao lado dos briefings, no vault, onde o Rodrigo alcanca do celular.
$log = Join-Path $Destino "_execucoes.log"
function Registrar([string]$linha) {
  $stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
  Add-Content -Path $log -Value "$stamp [$Agente] $linha" -Encoding UTF8
  # Write-Host, nao Write-Output: dentro de Git-Passo o Write-Output entraria
  # no valor de retorno da funcao e o $true/$false viraria um array.
  Write-Host $linha
}

# --- Por que git nao pode ficar dentro de try/catch ------------------------
# Programa externo nao dispara try/catch no PowerShell: ele so seta
# $LASTEXITCODE. Todo o bloco de publicacao daqui vivia dentro de um catch que
# nunca disparava - pull, commit e push podiam falhar e o script seguia como se
# tivesse dado certo, sem escrever uma linha sequer.
#
# E o oposto tambem morde: com $ErrorActionPreference = "Stop", a forma
# "git ... 2>&1" transforma qualquer coisa que o git escreva em stderr
# (progresso, aviso de rebase) em erro terminante, mesmo com o comando tendo
# tido sucesso. Por isso o Continue local, so durante a chamada.
function Git-Passo([string]$Desc, [string[]]$GitArgs) {
  $anterior = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try {
    $saidaGit = (& git -C $Projeto @GitArgs 2>&1 | Out-String).Trim()
    if ($LASTEXITCODE -ne 0) {
      Registrar "FALHOU: $Desc (codigo $LASTEXITCODE). $saidaGit"
      return $false
    }
    return $true
  } finally { $ErrorActionPreference = $anterior }
}

Registrar "Inicio."

# Traz o que as rotinas da nuvem publicaram desde a ultima execucao.
# Se falhar (sem rede, conflito), segue com o dado local e avisa no briefing.
# pull --rebase --autostash: guarda e devolve as mudancas locais numa operacao
# so. Antes eram tres passos (stash, pull, pop) e as rotinas das 09h disparam
# juntas quando o PC acorda: uma mexia na arvore entre o stash e o pull da
# outra e o pull falhava com "cannot pull with rebase: You have unstaged
# changes" (13/10, 15/10, 16/10, 18/10 e 20/10/2026). Se ainda assim falhar,
# espera um pouco e tenta de novo uma vez, que e o caso de outra rotina
# estar com o git ocupado.
#
# Rebase que parou no meio trava TODA rodada seguinte ("unmerged files"): de
# 30/10 a 04/11/2026 nenhum pull passou e o painel ficou parado em 23/10.
# Quem chega e encontra um rebase aberto desfaz e avisa - a rodada perde no
# maximo a ata dela, nunca a semana.
#
# -X theirs: no rebase, "theirs" e o commit DESTA maquina. O PC e a nuvem
# carimbam o mesmo data/saude.json, e foi esse conflito que abriu o rebase de
# 30/10. Carimbo de saude se refaz a cada rodada; perder um e melhor que travar.
$pullArgs = @("pull","--rebase","--autostash","-X","theirs")
if ((Test-Path (Join-Path $Projeto ".git\rebase-merge")) -or (Test-Path (Join-Path $Projeto ".git\rebase-apply"))) {
  if (Git-Passo "desfazer rebase travado de rodada anterior" @("rebase","--abort")) {
    Registrar "Havia um rebase travado de rodada anterior; desfiz."
  }
}
$avisoGit = ""
$atualizou = Git-Passo "atualizar o repositorio antes de rodar" $pullArgs
if (-not $atualizou) {
  Start-Sleep -Seconds (15 + (Get-Random -Maximum 20))
  $atualizou = Git-Passo "atualizar o repositorio antes de rodar (2a tentativa)" $pullArgs
}
if (-not $atualizou) {
  $avisoGit = "> [!warning] Nao consegui atualizar o repositorio. Os numeros podem estar atrasados.`n"
}

# --- Abre o cofre com o dado que o pull acabou de trazer -----------------------
# Desde 21/10/2026 o dado chega criptografado (*.enc). Sem este passo os cargos
# liam a ultima copia aberta a mao: em 12/11 os pareceres usavam o painel de
# 10/11 21:54 enquanto o refresh ja tinha publicado o de 12/11.
$eaCofre = $ErrorActionPreference
$ErrorActionPreference = "Continue"
$pyCofre = (Get-Command python -ErrorAction SilentlyContinue).Source
if ($pyCofre) {
  $env:PYTHONUTF8 = "1"
  $saidaCofre = (& $pyCofre -X utf8 (Join-Path $Projeto "scripts\cofre.py") abrir 2>&1 | Out-String).Trim()
  if ($LASTEXITCODE -ne 0) {
    Registrar "FALHOU: abrir o cofre (codigo $LASTEXITCODE). $saidaCofre"
    $avisoGit += "> [!warning] O cofre nao abriu. Os numeros podem ser de uma leitura anterior.`n"
  } else { Registrar "Cofre aberto com o dado do pull." }
}
$ErrorActionPreference = $eaCofre

# --- Reserva Stone no Excel -------------------------------------------------
# O extrato Stone chega pelo repositorio; o Excel so existe neste PC. Depois
# do pull, leva o saldo da Reserva Stone para o rodape da aba Conta_XP, que
# entra no saldo total da empresa. O script so abre o Excel quando o extrato
# e novo e pula se a planilha estiver aberta. Falha aqui nunca derruba o
# cargo: fica no log e a rodada segue. Pedido do Rodrigo em 16/09/2026.
function Stone-Para-Excel {
  $anterior = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try {
    $py = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $py) { Registrar "Reserva Stone no Excel: python nao encontrado, pulei."; return }
    $saidaPy = (& $py (Join-Path $Projeto "scripts\stone_reserva_excel.py") 2>&1 | Out-String).Trim()
    if ($LASTEXITCODE -ne 0) { Registrar "FALHOU: Reserva Stone no Excel (codigo $LASTEXITCODE). $saidaPy" }
    else { Registrar "Reserva Stone no Excel: $saidaPy" }
  } catch {
    Registrar ("FALHOU: Reserva Stone no Excel. " + $_.Exception.Message)
  } finally { $ErrorActionPreference = $anterior }
}
Stone-Para-Excel

# --- Conta Stone do Spa no razao (Conta_XP) ----------------------------------
# O Spa recebe e paga pela propria conta Stone. Decisao do Rodrigo em 20/10/2026:
# caixa um so, sem aba nova - os movimentos entram num bloco "STONE SPA" dentro
# da aba Conta_XP (mesmo razao) e o rodape soma o saldo do bloco. So grava
# quando o extrato muda; pula se a planilha estiver aberta. Falha aqui nunca
# derruba o cargo.
function StoneSpa-Para-Razao {
  $anterior = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try {
    $py = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $py) { Registrar "Stone Spa no razao: python nao encontrado, pulei."; return }
    $envAntes = $env:PYTHONUTF8
    $env:PYTHONUTF8 = "1"
    try {
      $saidaPy = (& $py (Join-Path $Projeto "scripts\stone_spa_razao.py") 2>&1 | Out-String).Trim()
      if ($LASTEXITCODE -ne 0) { Registrar "FALHOU: Stone Spa no razao (codigo $LASTEXITCODE). $saidaPy" }
      else { Registrar $saidaPy }
    } finally { $env:PYTHONUTF8 = $envAntes }
  } catch {
    Registrar ("FALHOU: Stone Spa no razao. " + $_.Exception.Message)
  } finally { $ErrorActionPreference = $anterior }
}
StoneSpa-Para-Razao

# --- Dados frescos na DRE e no Fluxo ----------------------------------------
# Leva a receita apurada do Trinks e o que a Stone liquidou para o bloco
# MES EM CURSO da DRE e para o bloco DADOS FRESCOS do Fluxo de Caixa, e fecha
# no P&L o mes que ja terminou. Mesmas travas do script da Reserva: nao abre o
# Excel sem novidade e pula se a planilha estiver aberta. Falha aqui nunca
# derruba o cargo. Pedido do Rodrigo em 30/09/2026.
function Frescos-Para-Excel {
  $anterior = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try {
    $py = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $py) { Registrar "Dados frescos no Excel: python nao encontrado, pulei."; return }
    $saidaPy = (& $py (Join-Path $Projeto "scripts\atualiza_painel.py") 2>&1 | Out-String).Trim()
    if ($LASTEXITCODE -ne 0) { Registrar "FALHOU: dados frescos no Excel (codigo $LASTEXITCODE). $saidaPy" }
    else { Registrar "Dados frescos no Excel: $saidaPy" }
  } catch {
    Registrar ("FALHOU: dados frescos no Excel. " + $_.Exception.Message)
  } finally { $ErrorActionPreference = $anterior }
}
Frescos-Para-Excel

# --- DRE/financeiro.json atualizado a partir do Excel ---------------------
# atualiza_painel.py grava no Excel; gerar_financeiro.py le o Excel e produz
# data/financeiro.json + data/spa/financeiro.json + data/consolidado/financeiro.json
# que o painel online le na aba Financeiro. Sem este passo o DRE no painel so
# atualiza quando o Rodrigo roda manualmente — baseline fica dias defasada.
# Pedido do Rodrigo em 13/10/2026 apos o briefing dele mostrar baseline 11/10.
function DRE-Para-JSON {
  $anterior = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try {
    $py = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $py) { Registrar "DRE para JSON: python nao encontrado, pulei."; return }
    # PYTHONUTF8=1 evita UnicodeDecodeError cp1252 em open() sem encoding.
    $envAntes = $env:PYTHONUTF8
    $env:PYTHONUTF8 = "1"
    try {
      $saidaPy = (& $py (Join-Path $Projeto "scripts\gerar_financeiro.py") 2>&1 | Out-String).Trim()
      if ($LASTEXITCODE -ne 0) { Registrar "FALHOU: DRE para JSON (codigo $LASTEXITCODE). $saidaPy" }
      else {
        # Pegar so as 3 linhas-chave do gerar_financeiro (uma por unidade) pra nao poluir o log.
        $resumo = ($saidaPy -split "`r?`n" | Where-Object { $_ -match "gerado|principal" } | Select-Object -First 6) -join " | "
        if (-not $resumo) { $resumo = "ok" }
        Registrar "DRE para JSON: $resumo"
        # Sem fechar o cofre a DRE nova morria aqui: o proximo "abrir" trazia de volta
        # a do git. De 15 a 22/12/2026 o painel publicou a DRE de 15/12 por isso.
        $saidaCofre = (& $py (Join-Path $Projeto "scripts\cofre.py") fechar "data/financeiro.json" "data/spa/financeiro.json" "data/consolidado/financeiro.json" 2>&1 | Out-String).Trim()
        if ($LASTEXITCODE -ne 0) { Registrar "FALHOU: cofre da DRE (codigo $LASTEXITCODE). $saidaCofre" }
      }
    } finally { $env:PYTHONUTF8 = $envAntes }
  } catch {
    Registrar ("FALHOU: DRE para JSON. " + $_.Exception.Message)
  } finally { $ErrorActionPreference = $anterior }
}
DRE-Para-JSON

# --- Comissoes: Trinks x Pix pagos -----------------------------------------
# Confere a comissao devida (Trinks, taxa por categoria) contra os Pix de
# comissao do razao, por profissional e quinzena fechada, e grava a aba
# "11 Comissoes x Trinks" no arquivo de pendencias do OneDrive. So regrava
# quando o resultado muda; pula se o arquivo estiver aberto. Pedido do Rodrigo
# em 16/10/2026. Desde 17/11/2026 tambem grava data/comissoes_pagas.json (coluna
# "Pago" da aba Comissoes do painel) - arquivo do cofre, so vai cifrado ao git.
function Comissoes-Trinks {
  $anterior = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try {
    $py = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $py) { Registrar "Comissoes x Trinks: python nao encontrado, pulei."; return }
    $envAntes = $env:PYTHONUTF8
    $env:PYTHONUTF8 = "1"
    try {
      $saidaPy = (& $py (Join-Path $Projeto "scripts\conciliacao_comissoes.py") 2>&1 | Out-String).Trim()
      if ($LASTEXITCODE -ne 0) { Registrar "FALHOU: Comissoes x Trinks (codigo $LASTEXITCODE). $saidaPy" }
      else { Registrar $saidaPy }
    } finally { $env:PYTHONUTF8 = $envAntes }
  } catch {
    Registrar ("FALHOU: Comissoes x Trinks. " + $_.Exception.Message)
  } finally { $ErrorActionPreference = $anterior }
}
Comissoes-Trinks

# --- Pix que caiu direto na conta XP -> conciliacao do painel --------------
# Pedido do Rodrigo em 02/12/2026: "eu sempre subo XP e Stone juntos; puxe os
# dados da XP para fazer a verificacao". O extrato da XP vive na aba Conta_XP
# do Excel, que so este PC alcanca. Aqui ele vira data/xp_pix_entradas.json
# (so entradas que podem ser de cliente) e vai cifrado ao git junto com a ata;
# o refresh da nuvem usa para achar a venda Pix que nao caiu na Stone.
# Nao e receita: so confirma recebimento.
function Xp-Pix-Para-Painel {
  $anterior = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try {
    $py = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $py) { Registrar "Pix da XP: python nao encontrado, pulei."; return }
    $envAntes = $env:PYTHONUTF8
    $env:PYTHONUTF8 = "1"
    try {
      $saidaPy = (& $py (Join-Path $Projeto "scripts\xp_pix_entradas.py") 2>&1 | Out-String).Trim()
      if ($LASTEXITCODE -ne 0) { Registrar "FALHOU: Pix da XP (codigo $LASTEXITCODE). $saidaPy"; return }
      Registrar $saidaPy
      # Fecha SO este arquivo: os outros .enc da pasta nao sao desta rodada.
      $saidaCofre = (& $py (Join-Path $Projeto "scripts\cofre.py") fechar "data/xp_pix_entradas.json" 2>&1 | Out-String).Trim()
      if ($LASTEXITCODE -ne 0) { Registrar "FALHOU: cofre do Pix da XP (codigo $LASTEXITCODE). $saidaCofre" }
    } finally { $env:PYTHONUTF8 = $envAntes }
  } catch {
    Registrar ("FALHOU: Pix da XP. " + $_.Exception.Message)
  } finally { $ErrorActionPreference = $anterior }
}
Xp-Pix-Para-Painel

# --- Notas fiscais das profissionais (Forms) -> aba Comissoes do painel -------
# Le a planilha de respostas do Forms "Envio de notas - Profissionais" (a mais
# nova em OneDrive\Franquia - FAST\Claude\Notas profissionais) e grava
# data/notas_profissionais.json, que a aba Comissoes cruza com o Trinks. Codigo 3
# = ainda nao ha planilha na pasta (nao e falha). Pedido do Rodrigo em 17/11/2026.
function Notas-Forms {
  $anterior = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try {
    $py = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $py) { Registrar "Notas do Forms: python nao encontrado, pulei."; return }
    $envAntes = $env:PYTHONUTF8
    $env:PYTHONUTF8 = "1"
    try {
      $saidaPy = (& $py (Join-Path $Projeto "scripts\notas_forms.py") 2>&1 | Out-String).Trim()
      if ($LASTEXITCODE -eq 3) { Registrar $saidaPy }
      elseif ($LASTEXITCODE -ne 0) { Registrar "FALHOU: Notas do Forms (codigo $LASTEXITCODE). $saidaPy" }
      else { Registrar $saidaPy }
    } finally { $env:PYTHONUTF8 = $envAntes }
  } catch {
    Registrar ("FALHOU: Notas do Forms. " + $_.Exception.Message)
  } finally { $ErrorActionPreference = $anterior }
}
Notas-Forms

# --- SULTS (franqueadora): chamados, pedidos, comunicados, checklists --------
# So leitura (GET) e so das lojas Limao: o token enxerga a rede inteira, o
# script filtra e descarta o resto. O resultado NAO vai para o repositorio
# (publico): fica em OneDrive\Franquia - FAST\Claude\SULTS\sults_limao.json.
# --se-velho 180: as sete rodadas do dia nao precisam repetir a leitura (cada
# uma leva ~1 minuto pelo limite de 2 consultas/s). Codigo 3 = pulado, nao e
# falha. Pedido do Rodrigo em 21/10/2026.
function SULTS-Leitura {
  $anterior = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try {
    $py = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $py) { Registrar "SULTS: python nao encontrado, pulei."; return }
    $envAntes = $env:PYTHONUTF8
    $env:PYTHONUTF8 = "1"
    try {
      $saidaPy = (& $py (Join-Path $Projeto "scripts\sults_leitura.py") --se-velho 180 2>&1 | Out-String).Trim()
      if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne 3) { Registrar "FALHOU: SULTS (codigo $LASTEXITCODE). $saidaPy" }
      else { Registrar $saidaPy }
    } finally { $env:PYTHONUTF8 = $envAntes }
  } catch {
    Registrar ("FALHOU: SULTS. " + $_.Exception.Message)
  } finally { $ErrorActionPreference = $anterior }
}
SULTS-Leitura

# --- A nuvem ja fez o parecer de hoje? ----------------------------------------
# Desde 31/10/2026 os cargos rodam primeiro no GitHub (cargos_nuvem.yml), com o
# PC ligado ou nao. Se a ata de hoje ja chegou pelo pull e e um parecer de
# verdade, este PC so leva a copia para o vault. O Excel, o DRE e o SULTS acima
# continuam rodando aqui, porque so este PC alcanca.
$eaNuvem = $ErrorActionPreference
$ErrorActionPreference = "Continue"   # python com 2>&1 nao pode derrubar o script
$pyAta = (Get-Command python -ErrorAction SilentlyContinue).Source
$ataNuvem = Join-Path $Projeto "docs\atas\$data-$Agente.md"
if ($pyAta -and (Test-Path $ataNuvem)) {
  $env:PYTHONUTF8 = "1"
  $temParecer = (& $pyAta (Join-Path $Projeto "scripts\agenda\gravar_ata.py") --ja-tem $Agente $data 2>&1 | Out-String).Trim()
  if ($temParecer -eq "sim") {
    Copy-Item -Path $ataNuvem -Destination $arquivo -Force
    Registrar "Parecer da nuvem ja estava pronto; copiado para o vault sem rodar o claude aqui."
    Registrar "Fim."
    exit 0
  }
}
$ErrorActionPreference = $eaNuvem

# Login do claude: usa o token de 1 ano do cofre (claude setup-token), so neste
# processo, para a rodada nao depender do login normal do PC, que vence a cada
# ~4 semanas (em 13/10/2026 isso derrubou os pareceres por dias). Sem o token,
# segue com o login normal. Guardar/renovar: scripts\agenda\guardar_token_claude.ps1
$chavesEnv = Join-Path $Projeto ".cofre\chaves.env"
if (Test-Path $chavesEnv) {
  $linhaTok = Get-Content $chavesEnv -Encoding UTF8 | Where-Object { $_ -match '^CLAUDE_CODE_OAUTH_TOKEN=' } | Select-Object -First 1
  if ($linhaTok) {
    $env:CLAUDE_CODE_OAUTH_TOKEN = ($linhaTok -split '=', 2)[1].Trim()
    Registrar "Login do claude: token de 1 ano do cofre."
  } else {
    Registrar "Login do claude: login normal do PC (sem token no cofre)."
  }
}

# 'claude' pode nao estar no PATH de uma tarefa agendada.
$claude = (Get-Command claude -ErrorAction SilentlyContinue).Source
if (-not $claude) {
  foreach ($p in @("$env:APPDATA\npm\claude.cmd",
                   "$env:LOCALAPPDATA\Programs\claude\claude.exe",
                   "$env:ProgramFiles\Claude\claude.exe")) {
    if (Test-Path $p) { $claude = $p; break }
  }
}
# Smoke test: valida que o claude CLI responde (sessao autenticada). Sem
# isso, se o login caiu, o /conselho e /publicar falham silenciosamente no
# fim do dia e Rodrigo so descobre no dia seguinte.
if ($claude) {
  $anterior = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try {
    $smokeJob = Start-Job -ScriptBlock { param($cli) & $cli -p "diga apenas: ok" 2>&1 } -ArgumentList $claude
    # 60s (09/12/2026): com o plugin ECC a sessao leva ~36s para abrir.
    $pronto = Wait-Job $smokeJob -Timeout 60
    if ($pronto) {
      $smokeOut = (Receive-Job $smokeJob -ErrorAction SilentlyContinue | Out-String).Trim()
      if ($smokeOut -match "ok") {
        Registrar "Smoke test claude CLI: ok"
      } else {
        Registrar "ALERTA: smoke test claude CLI respondeu diferente de 'ok' (sessao pode ter caido): $($smokeOut.Substring(0, [Math]::Min(100, $smokeOut.Length)))"
      }
    } else {
      Stop-Job $smokeJob -ErrorAction SilentlyContinue
      Registrar "ALERTA: smoke test claude CLI timeout 60s — sessao pode ter caido"
    }
    Remove-Job $smokeJob -Force -ErrorAction SilentlyContinue
  } catch {
    Registrar ("Smoke test claude CLI falhou: " + $_.Exception.Message)
  } finally { $ErrorActionPreference = $anterior }
}

if (-not $claude) {
  Registrar "FALHOU: nao encontrei o comando 'claude' no PATH nem nos caminhos conhecidos."
  [System.IO.File]::WriteAllText($arquivo,
    "# ERRO - $Agente - $data $hora`n`nNao encontrei o comando 'claude'. Rode 'where claude' no terminal e me diga o caminho.",
    (New-Object System.Text.UTF8Encoding($false)))
  exit 1
}

# O PowerShell 5.1 decodifica a saida de programa externo usando
# [Console]::OutputEncoding, que por padrao e a codepage OEM (850 no Brasil).
# O claude devolve UTF-8, entao sem esta linha todo acento e emoji chegam como
# lixo: "ESCOVA ·" virou "ESCOVA ┬À" no briefing de 15/09/2026 as 09h09.
# Mesmo problema do BOM, do outro lado do cano - la era leitura de arquivo,
# aqui e leitura de saida de processo.
$encAnterior = [Console]::OutputEncoding
$eaAnterior  = $ErrorActionPreference
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = "Continue"   # mesma armadilha do 2>&1 explicada acima
# Com limite de tempo: a tarefa agendada tem 20 min e, em 23/10/2026, a
# Operacao das 11h30 foi morta pelo Agendador no meio do `claude -p` (codigo
# 0xC000013A) sem escrever ata nem log. Sem este limite o script morria calado;
# com ele, vira uma ata de erro e uma linha FALHOU no log.
# Pede para ler a ficha em vez de "/<cargo>": desde a noite de 23/10/2026 o
# claude deste PC respondia "o comando /conselho nao existe nesta sessao".
# O Conselho le dois scripts que o claude da madrugada nao tem permissao para
# rodar (de 27 a 30/11/2026 as atas diziam "a fila de decisoes e o mapa de
# horarios nao rodaram nesta sessao"). Roda os dois aqui, grava em .insumos\
# (fora do git) e o gravar_ata.py --pedido manda o claude ler os arquivos.
if ($Agente -eq "conselho" -and $pyAta) {
  $eaIns = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  $env:PYTHONUTF8 = "1"
  $ins = Join-Path $Projeto ".insumos"
  New-Item -ItemType Directory -Path $ins -Force | Out-Null
  Remove-Item (Join-Path $ins "*.txt") -ErrorAction SilentlyContinue
  $dec = (& $pyAta -X utf8 (Join-Path $Projeto "scripts\decisoes_abertas.py") conselho 2>&1 | Out-String)
  if ($LASTEXITCODE -eq 0 -and $dec.Trim()) {
    [IO.File]::WriteAllText((Join-Path $ins "decisoes_abertas.txt"), $dec, (New-Object Text.UTF8Encoding $false))
  } else { Registrar "Fila de decisoes nao rodou (codigo $LASTEXITCODE); o Conselho segue sem ela." }
  $den = ""
  foreach ($u in @("escova", "spa")) {
    $den += (& $pyAta -X utf8 (Join-Path $Projeto "scripts\densidade_dow.py") --unidade $u 2>&1 | Out-String) + "`n"
  }
  if ($den.Trim()) {
    [IO.File]::WriteAllText((Join-Path $ins "densidade_dow.txt"), $den, (New-Object Text.UTF8Encoding $false))
  }
  Registrar "Insumos do Conselho prontos em .insumos (fila de decisoes e mapa de horarios)."
  $ErrorActionPreference = $eaIns
}

$pedido = "/$Agente"
$eaNuvem = $ErrorActionPreference
$ErrorActionPreference = "Continue"
if ($pyAta) {
  $env:PYTHONUTF8 = "1"
  $p = (& $pyAta (Join-Path $Projeto "scripts\agenda\gravar_ata.py") --pedido $Agente $data 2>&1 | Out-String).Trim()
  if ($LASTEXITCODE -eq 0 -and $p) { $pedido = $p }
}
$ErrorActionPreference = $eaNuvem
# Conserto sozinho (02/12/2026): se o parecer volta vazio ou fora do formato
# por um tropeco (resposta cortada, comentario em vez de entrega), tenta UMA vez
# mais com um lembrete. Limite de cota, chave recusada e tempo estourado NAO
# repetem: repetir so gasta a cota que ja acabou.
$estourou = $false
$pedidoBase = $pedido
for ($tentativa = 1; $tentativa -le 2; $tentativa++) {
  $estourou = $false
  [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
  $ErrorActionPreference = "Continue"
  try {
    # Start-Job abre um PowerShell novo, que NAO herda o Set-Location do script:
    # sem o Set-Location abaixo o claude rodava em Documentos, longe de
    # .claude/skills, e respondia "o comando /<cargo> nao existe" (29/10/2026).
    $jobClaude = Start-Job -ScriptBlock {
      param($cli, $ag, $dir)
      Set-Location $dir
      [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
      & $cli -p $ag 2>&1 | Out-String
    } -ArgumentList $claude, $pedido, $Projeto
    if (Wait-Job $jobClaude -Timeout 840) {
      $saida = (Receive-Job $jobClaude | Out-String)
    } else {
      Stop-Job $jobClaude -ErrorAction SilentlyContinue
      $estourou = $true
      $saida = ""
    }
    Remove-Job $jobClaude -Force -ErrorAction SilentlyContinue
  }
  finally {
    [Console]::OutputEncoding = $encAnterior
    $ErrorActionPreference = $eaAnterior
  }
  if ($tentativa -ge 2 -or $estourou -or -not $pyAta) { break }
  if ($saida -match "limit|credit balance|401|Invalid bearer|Failed to authenticate") { break }
  $eaTent = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  $tmpTent = Join-Path $env:TEMP "fast-$Agente-tentativa.txt"
  [System.IO.File]::WriteAllText($tmpTent, [string]$saida, (New-Object System.Text.UTF8Encoding($false)))
  $avTent = (& $pyAta (Join-Path $Projeto "scripts\agenda\gravar_ata.py") --avaliar $Agente $tmpTent 2>&1 | Out-String).Trim()
  $ErrorActionPreference = $eaTent
  if ($avTent -notlike "falha*") { break }
  Registrar "Tentativa 1 fora do formato ($avTent). Repetindo uma vez."
  $pedido = $pedidoBase + " ATENCAO: a tentativa anterior voltou fora do formato da ficha. Responda SOMENTE a entrega final, completa, no formato da ficha."
}
if ($estourou) {
  Registrar "FALHOU: o claude passou de 14 min em /$Agente e foi interrompido."
  $saida = "O comando ``claude -p /$Agente`` passou de 14 minutos e foi interrompido. Nao ha parecer hoje - veja _execucoes.log."
}

# Briefing vazio e uma falha, nao um dia sem noticia. Sem esta checagem ele
# viraria um arquivo so com cabecalho, indistinguivel de um parecer curto.
if ([string]::IsNullOrWhiteSpace($saida)) {
  Registrar "FALHOU: o claude terminou sem devolver texto (codigo $LASTEXITCODE)."
  $saida = "O comando ``claude -p /$Agente`` terminou sem devolver nenhum texto (codigo $LASTEXITCODE). Nao ha parecer hoje - veja _execucoes.log."
}

$cabecalho = @"
---
agente: $Agente
data: $data
hora: $hora
gerado_por: tarefa agendada
---

# $Agente · $data às $hora

↑ [[76_Briefings_Agentes/00-INDEX|Briefings dos Agentes]]

$avisoGit
"@

# UTF-8 SEM BOM aqui, ao contrario do proprio .ps1: um BOM antes do '---'
# quebra o frontmatter YAML que o Obsidian le. Set-Content -Encoding UTF8 no
# PS 5.1 sempre poe BOM, por isso vai pelo .NET.
$semBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($arquivo, ($cabecalho + $saida), $semBom)
Registrar "Gravado em $arquivo"

# --- Carimbo de saude -------------------------------------------------------
# Falha aqui nunca derruba o briefing. Carimba tambem quando deu errado: quem so
# carimba no sucesso nao registra o que interessa (ver scripts/saude.py).
$chaveSaude = if ($Agente -eq "conselho") { "conselho" } else { "cargos" }
# Cargo que nao carregou: o claude responde que o comando nao existe. De 26 a
# 30/10/2026 isso saiu em toda ata e o carimbo marcou "ok" (texto curto).
$falhouCargo = $estourou -or [string]::IsNullOrWhiteSpace($saida) -or
               (($saida -match "credit balance|too low|rate limit") -and $saida.Length -lt 400) -or
               (($saida -match "(n.o existe|n.o est. instalad|not installed|unknown (slash )?command|Unknown skill)") -and $saida.Length -lt 1500)
# Regra principal desde 31/10/2026: vale o FORMATO do parecer (PROTOCOLO.md),
# nao a frase do erro. O mesmo verificador que a nuvem usa.
if (-not $falhouCargo -and $pyAta) {
  $eaAval = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  $tmpSaida = Join-Path $env:TEMP "fast-$Agente-saida.txt"
  [System.IO.File]::WriteAllText($tmpSaida, $saida, (New-Object System.Text.UTF8Encoding($false)))
  $aval = (& $pyAta (Join-Path $Projeto "scripts\agenda\gravar_ata.py") --avaliar $Agente $tmpSaida 2>&1 | Out-String).Trim()
  Registrar "Formato do parecer: $aval"
  if ($aval -like "falha*") { $falhouCargo = $true }
  $ErrorActionPreference = $eaAval
}
$resSaude = if ($falhouCargo) { "falha" } else { "ok" }
$anteriorEA = $ErrorActionPreference
$ErrorActionPreference = "Continue"
try {
  $py = (Get-Command python -ErrorAction SilentlyContinue).Source
  if ($py) {
    $env:PYTHONUTF8 = "1"
    $saidaSaude = (& $py (Join-Path $Projeto "scripts\saude.py") carimbar $chaveSaude $resSaude "$Agente $data $hora" 2>&1 | Out-String).Trim()
    Registrar "Saude: $saidaSaude"
  }
} catch { Registrar ("Carimbo de saude falhou: " + $_.Exception.Message) }
finally { $ErrorActionPreference = $anteriorEA }

# --- Copia pro repositorio ------------------------------------------------
# O briefing no vault so existe nesta maquina. Uma copia em docs/atas/ da a
# ele tres coisas que o vault nao da: historico versionado, leitura por
# qualquer sessao (inclusive as que rodam na nuvem) e consulta pela Memoria.
#
# Escopo estreito de proposito: so docs/atas/, so um markdown que este script
# acabou de gerar. Nao toca em mais nada do repositorio.
$atasDir = Join-Path $Projeto "docs\atas"
if (-not (Test-Path $atasDir)) { New-Item -ItemType Directory -Path $atasDir -Force | Out-Null }
$ata = Join-Path $atasDir "$data-$Agente.md"

# Falha aqui nunca derruba o briefing: ele ja esta salvo no vault. Mas agora
# cada passo diz em qual ponto parou, no log.
# --autostash: DRE-Para-JSON reescreve os tres financeiro.json a cada rodada
# (o gerado_em muda mesmo sem novidade), entao a arvore chega suja neste pull
# e ele falhava com "unstaged changes" desde 13/10/2026.
#
# PULL ANTES DA COPIA, nunca depois. A nuvem roda o mesmo cargo na mesma hora
# e grava o mesmo nome de arquivo. Com a copia antes, a ata do PC ficava solta
# na pasta enquanto a da nuvem chegava pelo pull, e o git recusava sobrescrever
# ("untracked working tree files would be overwritten") - em 04/11/2026 com a
# ata de Pessoas. Depois do pull, a ata da nuvem ja esta aqui e quem decide e a
# regra abaixo, nao o git.
$rel = "docs/atas/$data-$Agente.md"
$puxou = Git-Passo "pull antes de publicar" $pullArgs
$nuvemVenceu = $false
if ($puxou -and (Test-Path $ata) -and $pyAta) {
  # A nuvem publicou enquanto o claude rodava aqui. Parecer valido dela fica;
  # ata dela que so registra falha da lugar a desta maquina.
  $eaCol = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  $env:PYTHONUTF8 = "1"
  $nuvemValida = (& $pyAta (Join-Path $Projeto "scripts\agenda\gravar_ata.py") --ja-tem $Agente $data 2>&1 | Out-String).Trim()
  $ErrorActionPreference = $eaCol
  if ($nuvemValida -eq "sim") {
    $nuvemVenceu = $true
    Registrar "A nuvem publicou um parecer valido de hoje durante esta rodada; mantive o dela no repositorio (o vault fica com o deste PC)."
  }
}
if (-not $nuvemVenceu) { Copy-Item -Path $arquivo -Destination $ata -Force }
$addArgs = if ($nuvemVenceu) { @("add","--","data/saude.json") } else { @("add","--",$rel,"data/saude.json") }
# O Pix da XP sobe junto com a ata (Xp-Pix-Para-Painel, acima). Sem mudanca, o
# cofre mantem o .enc antigo e o add nao muda nada.
# A DRE (DRE-Para-JSON) sobe do mesmo jeito, nas tres unidades.
foreach ($enc in @("data/xp_pix_entradas.json.enc","data/financeiro.json.enc","data/spa/financeiro.json.enc","data/consolidado/financeiro.json.enc")) {
  if (Test-Path (Join-Path $Projeto $enc)) { $addArgs += $enc }
}
if ($puxou -and (Git-Passo "add da ata" $addArgs)) {

  $ErrorActionPreference = "Continue"
  & git -C $Projeto diff --cached --quiet
  $temMudanca = ($LASTEXITCODE -ne 0)   # 1 = ha algo staged
  $ErrorActionPreference = "Stop"

  if (-not $temMudanca) {
    Registrar "Nada novo para publicar em $rel (conteudo identico ao que ja esta no repositorio)."
  }
  elseif (Git-Passo "commit da ata" @("-c","user.name=FAST Agenda","-c","user.email=noreply@anthropic.com",
                                      "commit","-m","ata: $Agente $data $hora")) {
    # A nuvem pode ter empurrado entre o pull e o push: puxa de novo e tenta
    # mais uma vez, em vez de deixar o commit para a proxima rodada brigar.
    if ((Git-Passo "push da ata" @("push")) -or
        ((Git-Passo "pull depois do push recusado" $pullArgs) -and (Git-Passo "push da ata (2a tentativa)" @("push")))) {
      Registrar "Publicado em $rel"
    }
    else { Registrar "Commit feito, push falhou. A ata sobe no proximo briefing." }
  }
}

# --- Leva o painel pro celular ----------------------------------------------
# So o Conselho passa -Publicar. Publicar a cada refresh seriam sete vezes por
# dia para mudar centavos, e sete notificacoes no celular do Rodrigo; na rodada da madrugada
# o dia ja fechou e o numero e o final.
#
# Chamada SEPARADA do claude, de proposito: se a publicacao falhar, o briefing
# ja esta salvo no vault e commitado. Um nao derruba o outro.
#
# O GitHub Actions nao consegue fazer isto: a ferramenta de Artifact so existe
# dentro de uma sessao do Claude. Por isso mora aqui, na maquina que roda a
# agenda, e nao no workflow.
# 10/12/2026: o `claude -p` desta tarefa nao tem a ferramenta de Artifact, entao
# este bloco falhava toda madrugada. Quem publica e a rotina publicar-app das 05h.
if ($Publicar) {
  Registrar "Publicacao do painel fica com a rotina publicar-app (05h)."
}
if ($false) {
  Registrar "Publicando o painel no artefato..."
  $encAnt2 = [Console]::OutputEncoding
  $eaAnt2  = $ErrorActionPreference
  [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
  $ErrorActionPreference = "Continue"
  # Pela ficha, nao pelo atalho "/publicar" (mesmo motivo do pedido dos cargos).
  try   { $pub = & $claude -p "Leia .claude/skills/publicar/SKILL.md e execute a rotina dessa ficha agora: republique o painel no mesmo artefato de sempre com os dados atuais do repositorio. Responda em uma linha com o resultado." 2>&1 | Out-String }
  finally {
    [Console]::OutputEncoding = $encAnt2
    $ErrorActionPreference = $eaAnt2
  }
  if ([string]::IsNullOrWhiteSpace($pub)) {
    Registrar "FALHOU: /publicar nao devolveu nada (codigo $LASTEXITCODE)."
  } else {
    Registrar ("/publicar: " + ($pub.Trim() -split "`r?`n" | Select-Object -Last 1))
  }
}

Registrar "Fim."
