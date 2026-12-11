# Guarda a chave da API de Conciliacao Stone no cofre do PC (.cofre\chaves.env). A chave nao aparece na tela nem vai para o chat.
# Uso: sem nada = chave da Escova; com "-Loja spa" = chave do Spa (cada loja tem a sua, uma nao apaga a outra).
param([ValidateSet("escova", "spa")][string]$Loja = "escova")
$arq = "C:\Users\rods_\dev\fast-dashboard-limao\.cofre\chaves.env"
$nome = if ($Loja -eq "spa") { "STONE_CONCILIACAO_CHAVE_SPA" } else { "STONE_CONCILIACAO_CHAVE" }
Write-Host "Cole a chave da API de Conciliacao Stone ($Loja) e aperte Enter (nada aparece na tela):"
$seg = Read-Host -AsSecureString
$tok = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($seg)).Trim()
if ($tok.Length -lt 10) { Write-Host "A chave parece curta demais. Nao salvei nada."; exit 1 }
$linhas = @()
if (Test-Path $arq) { $linhas = Get-Content $arq | Where-Object { $_ -notmatch "^$nome=" } }
$linhas += "$nome=$tok"
Set-Content -Path $arq -Value $linhas -Encoding UTF8
Write-Host "Pronto. Chave do $Loja guardada em .cofre\chaves.env. Pode avisar o Claude."
