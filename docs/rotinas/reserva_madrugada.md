# Reserva da madrugada: a nuvem cobre a noite em que o PC falha

**Decisão do Rodrigo, 16/12/2026 ("Pode seguir o padrão"):** os cargos da
madrugada continuam no PC às 00h40, e a nuvem entra de reserva, **sem comprar
máquina**. Fica valendo a regra de 19/11: **nada da nuvem roda em horário
comercial**.

## Por que mudou

A reserva antiga dependia do agendador do GitHub (`cargos_nuvem.yml`). De 08 a
16/12 ele disparou cerca de 100 vezes, quase todas entre 19h e 4h, de 12 a 20
horas atrasadas. Só 6 caíram na janela das 04h às 08h; as outras terminaram em
segundos como "fora da janela". Na noite em que o PC falhou (atas de 08/12),
nenhum cargo saiu, e ninguém foi avisado.

O agendador do GitHub continua ligado (não custa nada quando o PC já fez), mas
quem garante a reserva agora é uma **tarefa agendada do Claude**, que segue
este roteiro e dispara o mesmo workflow na hora certa (`workflow_dispatch`
entra na fila em segundos; o agendado do GitHub não).

## Quando roda

Todo dia às **04h10** (horário de Brasília). Termina no máximo às **07h50**.
Depois das 08h não dispara mais nada.

## Passo a passo

1. Pegue o repositório (`git clone` ou `git pull` em
   `rodsballa12-cell/fast-dashboard-limao`) e veja o que falta do dia de
   referência, que é **ontem**:

   ```bash
   python3 scripts/agenda/faltam_atas.py --json
   ```

   Lista vazia: o PC fez tudo. Termine **sem postar nada**.

2. Para **cada cargo da lista, na ordem em que vem** (o conselho é sempre o
   último, porque lê os outros seis), dispare o workflow e espere terminar
   antes do próximo. O workflow guarda só uma execução na fila: dois disparos
   seguidos perdem um.

   ```bash
   gh api -X POST repos/rodsballa12-cell/fast-dashboard-limao/actions/workflows/cargos_nuvem.yml/dispatches \
     -f ref=main -f "inputs[agente]=<cargo>" -f "inputs[dia]=<dia de referência>"
   ```

   Para acompanhar, leia a execução mais recente desse workflow com evento
   `workflow_dispatch` e espere `status` virar `completed` (olhe a cada 2
   minutos; um cargo leva até 15 min, o conselho até 26).

3. No fim, rode de novo o passo 1 e poste **uma** mensagem curta no canal:
   quais cargos o PC deixou de fazer, quais a nuvem cobriu e quais ainda
   faltam. Exemplo: "A madrugada de 15/12 falhou no PC em 3 cargos; a nuvem
   cobriu Memória e Marketing, o Financeiro deu erro (ata de falha gravada)."

## Regras

- **Você nunca escreve parecer no lugar de um cargo** (regra do Rodrigo,
  16/12/2026). Se um cargo falhar, diga que falhou e por quê; não resuma a
  ata de ninguém.
- Se o `gh api` recusar o disparo (sem acesso ao GitHub, token, 403), poste
  numa linha o erro exato e quais cargos ficaram sem ata. Não tente outro
  caminho.
- Não mexa em segredo, configuração do repositório ou do Actions. A chave do
  cofre e o token do Claude já estão nos Secrets do GitHub desde 31/10 e 19/11.
- Não dispare nada antes das 04h (a fila do PC vai das 00h40 até ~03h e as duas
  gravam o mesmo arquivo de saúde) nem depois das 07h50.
