# Piores campanhas da semana (toda sexta, Escova e Spa)

**Pedido do Rodrigo, 05/12/2026:** "Toda sexta me diga as 2 piores campanhas."
Quem faz é o cargo **Marketing**. Leia `.claude/skills/marketing/SKILL.md` antes
de começar. Roda **nas duas lojas e no consolidado**, nunca em uma loja só.
Esta rotina **só lê e escreve recado**: não mexe em campanha, verba ou valor
diário, porque isso é da Beleza Boost (Alçada da ficha do Marketing).

## Passo 1: dado fresco?

- Abra `data/midias_sociais.json` (Escova), `data/spa/midias_sociais.json` e
  `data/consolidado/midias_sociais.json`, e confira `gerado_em`.
- **Mais de 24 h de atraso:** diga isso na primeira linha e siga com o que tem.
- **Dia com campanha ativa e entrega zerada** em `meta_ads.serie_diaria_30d`:
  vira o primeiro item da mensagem, antes das piores (Passo 2 da ficha).

## Passo 2: quem concorre

O ranking usa `meta_ads.top_campanhas_30d` de cada loja (últimos 30 dias).

**Entram:**
- Campanhas de conversa com cliente: nome com `[MSG]` e sem `VAGA`.
- Impulsionamentos e campanhas de tráfego que gastaram **R$ 50 ou mais** em 30
  dias e trouxeram **0 conversa**. Exemplo de 05/12: o post "ESTAMOS ABERTOS"
  do Spa.

**Ficam de fora:**
- Branding (`[RECONHECIMENTO]`), que não tem conversa como objetivo.
- VAGA, que fala com candidata e não com cliente.
- Campanha com menos de R$ 50 de gasto no período. É cedo para julgar: cite
  numa linha ("SEG A QUARTA: R$ 81, 1 conversa, no ar há 4 dias").

## Passo 3: a régua

Use o **custo por conversa** (`gasto ÷ conversas_msg`) contra a meta da loja
em `data/config.json > metas_marketing` (`cpa_cliente_meta`: Escova R$ 8,
Spa R$ 15).

- **Piores** = as 2 com maior custo por conversa em **cada loja**.
- Gasto sem conversa nenhuma conta como pior que qualquer custo.
- Se `data/conversa_cliente.json` existir e tiver `por_campanha`, mostre também
  quantas conversas daquela campanha **viraram cliente**. Com conversa barata e
  nenhuma cliente, a campanha é pior do que parece; diga isso.

## Passo 4: o recado e a comparação

- Para cada pior, compare com a **melhor campanha de conversa da mesma loja**:
  - quanto a verba dela renderia na melhor, em conversas por mês;
  - a conta é `gasto da pior ÷ custo por conversa da melhor`, contra as
    conversas que a pior trouxe.
- Leia a ata da sexta anterior (`docs/atas/*-piores-campanhas.md`) e diga se as
  piores de lá **melhoraram, pioraram ou saíram do ar**. Na primeira semana não
  há ata anterior; diga isso.
- O recado à agência é **auditoria, não pedido de envio**: não pergunte se foi
  mandado e não repita a cobrança da semana anterior se nada mudou.

## Entrega (máximo 12 linhas)

```
📉 Piores campanhas · sexta DD/MM (30 dias, dado de DD/MM HHh)
Escova (meta R$ 8)
 1. COMBOS 1,2,3 · R$ 21,72 por conversa (R$ 260, 12 conversas) · na PLÁSTICA (R$ 5,61) seriam ~46
 2. ...
Spa (meta R$ 15)
 1. ESTAMOS ABERTOS · R$ 211 sem nenhuma conversa
 2. ...
Desde a sexta passada: <melhorou / piorou / saiu do ar>
✉️ Recado para a Beleza Boost: "<texto curto, pronto para colar>"
```

Grave a mesma mensagem em `docs/atas/AAAA-MM-DD-piores-campanhas.md`.
Mande para a main por PR (a ata não tem dado de cliente; não cite nome nem
telefone de cliente).
