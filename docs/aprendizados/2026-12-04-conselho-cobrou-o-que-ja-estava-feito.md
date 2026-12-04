---
data: 2026-12-04
autor: Memória
status: vigente
---
# O Conselho cobrou duas coisas que já estavam feitas

**O que aconteceu.** De 26/11 a 03/12 o Conselho levou ao Rodrigo duas decisões que
não existiam:

1. **"A Carollina cadastra a comissão no Trinks."** A comissão já estava cadastrada,
   por tipo de serviço (Escova 30/40/50%, Spa 25%), e copiada em `data/comissoes.json`
   desde 08/09. O agente leu `comissoes.habilitado = false`, que é só o endpoint
   *por profissional* da API, e concluiu "sem regra". A frase errada estava escrita
   na ficha da Pessoas, no CLAUDE.md e na tabela de cruzamentos do Conselho.
2. **"A Carollina responde o Reclame Aqui."** Já tinha sido respondido, no Reclame
   Aqui e com a franquia. O SULTS continuou mostrando "vez da loja", e a Operação
   repetiu o que o SULTS dizia.

**Custo.** Duas das três decisões da noite de 03/12 foram desperdiçadas, e a
confiança do Rodrigo no Conselho caiu.

**O que mudou (04/12).**
- Ficha da Pessoas, CLAUDE.md, Conselho e `comissao_quinzena.py`: a regra existe.
  O trabalho agora é comparar o pago com a tabela, não pedir cadastro.
- `SULTS.md` ganhou a lista "Encerrados pelo Rodrigo". Operação e Conselho conferem
  essa lista antes de cobrar um chamado.

**A regra que vale para todos.** Campo vazio ou `false` de uma API não é prova de que
a coisa não existe. Antes de transformar ausência em decisão, procure no repositório
uma segunda fonte (`grep -ril "<assunto>" data/ docs/`).
