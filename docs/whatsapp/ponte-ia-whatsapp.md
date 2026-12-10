# Ponte IA ↔ WhatsApp pelo WhatsApp Web (caminho NÃO oficial)

**Decisão do Rodrigo, 10/12/2026.** Ele viu um reel ensinando a conectar uma IA ao WhatsApp por um
"MCP do WhatsApp", foi avisado dos riscos abaixo e **decidiu seguir nos números das próprias lojas**.
Este documento executa essa decisão e deixa o risco por escrito.

> Isto **não é** a API oficial da Meta e **não substitui** o caminho do
> [briefing de conexão](briefing-conexao-whatsapp.md). São trilhos diferentes, e o oficial continua
> sendo o que leva a template aprovado, medição de tempo de resposta e nota fiscal.

## O que é, em uma frase

Um programa roda no PC, entra no seu WhatsApp como se fosse mais um "dispositivo conectado" (o mesmo
pareamento por QR do WhatsApp Web) e oferece ao Claude as funções de **ler** conversas e **enviar**
mensagens pelo número da loja.

## O risco, sem rodeio

O WhatsApp Web foi feito para uma pessoa usando o computador, não para um programa. As bibliotecas
que essas pontes usam (whatsmeow, Baileys) falam o protocolo do WhatsApp Web **sem autorização da
Meta**. Nenhum dos dois projetos avisa sobre isso no site deles — mas é o que são.

O que pode acontecer, do mais provável ao mais caro:

| O que acontece | Com que frequência |
|---|---|
| A sessão cai e precisa parear de novo | A cada ~20 dias, segundo o próprio projeto |
| A ponte para de funcionar numa atualização do WhatsApp | Acontece; é software de terceiro correndo atrás |
| **O número é banido** | O gatilho clássico é envio em massa para quem não falou com você primeiro |

Se o 96612-9197 ou o 99024-3927 for banido, não se perde um robô: perde-se o canal de atendimento,
o histórico das conversas e a agenda que chega por ali. Não há suporte para ligar e resolver.

## Ordem obrigatória de instalação

Esta ordem não é burocracia — é o que limita o estrago se der errado.

### 1. Backup antes de qualquer coisa
No celular da loja: **WhatsApp Business → Configurações → Conversas → Backup de conversas** →
fazer backup agora. Se o número cair, o histórico existe em algum lugar.

### 2. Um número só, e comece pelo Spa
Pareie **apenas o 99024-3927 (Spa)** primeiro. O Spa abriu em 25/09/2026 e tem menos histórico
acumulado que a Escova (23/07/2026): se der errado, a perda é menor. Só depois de semanas estáveis
vale considerar a Escova. **Nunca os dois no mesmo dia.**

### 3. A ponte entra como dispositivo conectado, não como troca de número
O pareamento é o mesmo do WhatsApp Web: **Configurações → Dispositivos conectados → Conectar
dispositivo**. O número **continua funcionando normalmente no app do celular**. Em nenhum momento
desta instalação você desloga, exclui conta ou migra número — se alguma instrução mandar fazer isso,
pare: é a instrução errada.

### 4. Leitura primeiro, envio depois
A trava já está no repositório: `.claude/settings.json` nega `mcp__whatsapp__send_message`,
`send_file` e `send_audio_message`. Com ela, o Claude lê as conversas e **não consegue enviar nada**,
nem por engano. Rode assim por pelo menos uma semana. Para liberar envio depois, é preciso tirar
essas três linhas do `deny` à mão — e isso é uma decisão sua, não um detalhe de configuração.

### 5. Nada de disparo em massa. Nunca.
A reativação dos clientes sumidos e os aniversários **continuam no trilho oficial**, com template
aprovado. Mandar 500 mensagens por esta ponte é o jeito mais rápido conhecido de perder o número.

## Os dois caminhos possíveis

Nenhum dos dois projetos documenta a instalação funcionando no Windows — **a sessão do PC vai ter
que confirmar na prática.** Comece pelo A, que tem uma dependência só.

### Caminho A · `jlucaso1/whatsapp-mcp-ts` (recomendado para começar)
- **Precisa:** Node.js 23.10.0 ou mais novo. Só isso.
- **Faz:** ler conversas e enviar texto.
- **Não faz:** mídia (foto, áudio, documento).
- **Porte:** projeto pequeno (76 estrelas) — menos gente testando, mais chance de esbarrar em bug.
- **Passos:** clonar → `npm install` → `node src/main.ts` → ele abre um QR no navegador → escanear
  pelo celular em Dispositivos conectados → deixar o terminal aberto até sincronizar.
- As credenciais ficam em `auth_info/` e as mensagens em `data/whatsapp.db`. **Essas duas pastas dão
  acesso ao WhatsApp da loja**: ficam fora do git, como o cofre.

### Caminho B · `lharries/whatsapp-mcp` (o mais usado, mais trabalhoso)
- **Precisa:** Go **+ um compilador C** (MSYS2, com `ucrt64\bin` no PATH) **+ CGO ligado**
  (`go env -w CGO_ENABLED=1`) **+ Python 3.6+ + uv**. O próprio projeto avisa que no Windows, sem
  compilador C, não compila.
- **Faz:** ler, enviar texto, enviar e baixar mídia, mensagem de voz (com FFmpeg).
- **Porte:** 7.000 estrelas — bem mais rodado.
- **Passos:** clonar → `cd whatsapp-bridge` → `go env -w CGO_ENABLED=1` → `go run main.go` → escanear
  o QR → configurar o servidor MCP com uv.

O modelo de configuração dos dois está em [`ponte-ia/mcp-whatsapp-exemplo.json`](ponte-ia/mcp-whatsapp-exemplo.json).

## Depois de instalado

- **O PC precisa ficar ligado.** A ponte morre junto com o computador — e com ela, qualquer resposta
  automática. O Task Scheduler do painel já exige isso, então não muda sua rotina.
- **Reautenticação a cada ~20 dias:** o QR vai precisar ser escaneado de novo. Se as respostas
  pararem do nada, é o primeiro lugar para olhar.
- **Antes da conexão oficial por coexistência**, com o parceiro, **desconecte esta ponte** no celular
  (Dispositivos conectados → remover). Duas coisas disputando o mesmo número na hora do pareamento
  oficial é pedir confusão.

## Se o número for banido

1. No celular, o próprio app oferece **"Solicitar análise"** — peça na hora, é o único recurso.
2. Avise a recepção para atender pelo telefone e pelo Instagram enquanto isso.
3. O caminho oficial do briefing passa a ser urgente, não mais opcional.

## O que esta ponte não resolve

Nada do que o briefing pede: sem template aprovado pela Meta, sem as 1.000 mensagens de atendimento
grátis por mês, sem medição de tempo de resposta, sem fila organizada, sem nota fiscal do parceiro.
Ela serve para um assistente ler e responder conversa a conversa — não para operar campanha.
