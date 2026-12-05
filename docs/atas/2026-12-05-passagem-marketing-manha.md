---
data: 2026-12-05
para: Marketing
de: sessão da nuvem (manhã)
assunto: o que foi feito em mídia na manhã de 05/12 e o que falta configurar
---

# Passagem para o Marketing · manhã de 05/12/2026

## O que ficou pronto (tudo já está na main)

| PR | O que faz |
|---|---|
| #110 | Metas de mídia aprovadas pelo Rodrigo, em `config.json > metas_marketing`: custo por conversa de cliente, CTR de link, frequência e placar mensal. A meta é a mesma régua para a agência e para o painel. |
| #111 | Placar de mídia no Mapa de Campanhas, para as duas lojas (artifact "Mapa de Campanhas Fast Limão", coleção `metas`). |
| #112 / #113 | O placar e o relatório completo passam a ser **capturados automaticamente**, direto da Meta, do Instagram e do Google. Decisão do Rodrigo: **nada baseado em relatório externo**; o PDF da Beleza Boost serviu só como lista de indicadores. |
| #114 | Cada indicador mostra a tendência semana a semana (minigráfico, mais as setas de semana e mês). |
| #115 | O relatório cobre **todos** os indicadores do modelo da agência, em seis blocos: perfil, posts, reels, stories, anúncios e Google. Tem também listas (top posts, reels e stories) e gráficos. |
| #116 | Uma foto de perfil única para Facebook, Instagram e WhatsApp: `docs/marketing/marca/perfil/escova-perfil-1080.png` e `spa-perfil-1080.png`. |
| #117 | Foto de Natal do Spa (`spa-perfil-natal-1080.png`), por ordem do Rodrigo: "use o de Natal para o spa". Vale até o fim da campanha de fim de ano; depois volta a verde-água. |

**O que a coleta automática passou a trazer.** As mudanças estão em `scripts/refresh_midias.py` e `scripts/refresh_google.py`:

- **Feed e reels:** visualizações e visitas ao perfil por post, mais o histórico de 90 dias.
- **Stories:** cliques no perfil, saídas, retenção e respostas. O histórico (`stories_hist`) é guardado por 120 dias.
- **Seguidores:** a divisão por sexo.
- **Comparação e séries:**
  - os 30 dias anteriores, para comparar;
  - a série diária de 90 dias do Instagram e dos anúncios.
- **Google:** busca e mapa separados em computador e celular, e o histórico de avaliações novas.

**Quem monta o placar.** O placar sai de `scripts/mapa_metas_midia.py`. São 24 docs `{e|s}-mk-*` e o `{e|s}-relatorio`. A rotina da nuvem que grava isso no Mapa está em `docs/rotinas/prompt_midias.md`.

Última gravação no Mapa: 05/12, 11h42 (BRT), com 26 docs na versão 3.

## Placar de hoje (30 dias)

| | Escova | Spa | Meta |
|---|---|---|---|
| Custo por conversa de cliente | R$ 11,27 | R$ 14,63 | R$ 8 / R$ 15 |
| CTR de link | 0,64% | 0,45% | 0,8% |
| CPM | R$ 13,63 | R$ 10,92 | R$ 13 |
| Frequência | 2,38 | 1,68 | até 3 |
| Visualizações por reel | 483 | 316 | 1.000 |
| Salvos + compartilhamentos | 21 | 38 | 60 |
| Rotas no Google | 130 | 92 | 180 |
| Ligações pelo Google | 29 | 14 | 45 |
| Retenção dos stories | 89,4% | 82% | 85% |

## O que falta configurar ou decidir

1. **Conversa que virou cliente**: aparece como "Falta informar" nas duas lojas.
   - A API da Meta não entrega o telefone de quem conversou, então não dá para cruzar com o Trinks de forma automática.
   - **Caminhos a estudar:**
     - o campo "como conheceu" no Trinks;
     - uma etiqueta na conversa do WhatsApp Business, marcada pela recepção;
     - o código no texto do anúncio.
   - Propor ao Rodrigo **um** caminho, com dono.
2. **WhatsApp Business sem ID** no `config.json`, nas duas lojas: `whatsapp_business_account_id` e `whatsapp_phone_number_id` estão vazios. O **Spa também não tem `hubspot_portal_id`**. Sem isso não há métrica de WhatsApp no placar.
3. **Stories e avaliações novas do Google ainda não são confiáveis.**
   - O histórico começou em 04 e 05/12. Hoje o Mapa mostra 1 clique no perfil por loja (meta 100) e 0 avaliações novas (meta 10).
   - **Não tratar como alarme** até completar 30 dias (marcado como `completo: false`).
4. **Trocar a foto de perfil à mão** nas três plataformas de cada loja: Escova amarela; Spa com a de Natal.
   - A Meta não deixa trocar a foto do Instagram por API. É tarefa do celular ou do PC.
   - Pedir ao Rodrigo ou à agência o **arquivo original** da versão de Natal; a atual foi refeita a partir de um print.
5. **Ficha de documentos v1** (`docs/marketing/FICHA-DOCUMENTOS.md`): ainda aguarda a conferência do Marketing no PC (`docs/marketing/ORDEM-kit-de-documentos.md`).
6. **Gravar no Obsidian** (`Cerebro_Claude`) o resumo desta manhã. Isso só a sessão do PC alcança.
7. **Auditar a agência com o placar novo.**
   - Custo por conversa da Escova em R$ 11,27, contra a meta de R$ 8. Separar as campanhas de VAGA antes de concluir (Passo 3 da ficha).
   - CTR abaixo da meta nas duas lojas.
   - Dar o veredito de auditoria, que é diferente de pedir verba.

## Fora do Marketing (só para contexto)

Também nesta manhã, do Relacionamento (#104 a #109):

- conferência diária do parabéns de aniversário;
- CRM das recepções conferido no WhatsApp;
- proposta de primeira abordagem pelo WhatsApp feita pelo agente: **não ligada, aguarda aprovação**.

## Andamento (Marketing, 05/12 à tarde)

- **Entrega:** nenhum dia com campanha ativa e entrega zerada nos 30 dias, nas duas lojas.
- **Custo por conversa de cliente na Escova (sem VAGA):** R$ 11,27. A conta é (R$ 2.716 − R$ 855) ÷ (339 − 174) e bate com o placar.
  - Melhor campanha: PLÁSTICA, R$ 5,61.
  - Piores: COMBOS 1,2,3 (R$ 21,72), BLACK (R$ 30,27), RETOQUE (R$ 11,85, a que mais gasta) e COMBOS 4 E 5 (R$ 11,07).
  - Se os R$ 260 do COMBOS 1,2,3 rodassem no PLÁSTICA, seriam cerca de 46 conversas em vez de 12.
- **Spa:** MIOFACIAL R$ 12,10 e RENOVE-SE R$ 9,50, dentro da meta de R$ 15.
  - WELLNESS FRIDAY: R$ 19,12.
  - SEG A QUARTA: 1 conversa por R$ 81. Está no ar desde 01/12; é cedo para julgar.
  - Impulsionamento "ESTAMOS ABERTOS": R$ 211 em 30 dias e 0 conversas.
- **CTR de link:** fica abaixo da meta só por causa das campanhas de branding, que não têm link. Elas são 34% das impressões na Escova e 64% no Spa.
  - Sem branding, o CTR de link é 0,97% na Escova e 1,23% no Spa, os dois acima da meta de 0,8%.
  - Proposta ao Rodrigo: medir o CTR de link só nas campanhas de conversa.
- **Conversa que virou cliente:** proposta de caminho único.
  - O agente que já lê as conversas do WhatsApp das duas lojas marca as que chegaram por anúncio (mensagem padrão do anúncio).
  - Depois cruza o telefone com as vendas do Trinks em até 30 dias.
  - A recepção não ganha trabalho novo. Aguarda o sim do Rodrigo.
