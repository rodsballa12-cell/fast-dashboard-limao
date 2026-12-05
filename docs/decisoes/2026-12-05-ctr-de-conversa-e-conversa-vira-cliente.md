---
data: 2026-12-05
estado: APROVADA
quem_decidiu: Rodrigo
revisar_em: 2027-01-05
---

# CTR de link só nos anúncios de conversa · conversa de anúncio que virou cliente

Rodrigo, 05/12/2026: **"1 sim, 2 sim, 3 sim, 4 não"**, em resposta à auditoria de mídia da tarde. As quatro perguntas estão em `docs/atas/2026-12-05-passagem-marketing-manha.md`.

1. **CTR de link só nos anúncios de conversa com cliente.**
   - Entram as campanhas com `[MSG]` no nome, menos as de VAGA.
   - Branding, impulsionamento de post e VAGA ficam de fora. O branding não tem link e era 34% das exibições da Escova e 64% das do Spa.
   - A conta está em `scripts/consolida_midias.py` (`conversa_cliente`, `ctr_link_conversa`).
   - O número com todos os anúncios continua guardado em `benchmarks.ctr_link_todas_30d`.
   - Em 05/12: Escova 0,94% e Spa 0,77% (meta 0,8%). Antes eram 0,64% e 0,45%.
2. **Conversa que virou cliente**, medida pelo agente que lê o WhatsApp das lojas.
   - O roteiro é o Passo 7 de `docs/rotinas/recepcao_crm_whatsapp.md`.
   - O cruzamento com as vendas do Trinks é feito por `scripts/conversa_virou_cliente.py`.
   - O arquivo público `data/conversa_cliente.json` guarda só números.
   - A meta continua vazia de propósito: medir dezembro primeiro.
3. **Desligar o impulsionamento "ESTAMOS ABERTOS" do Spa.**
   - Gastou R$ 211 em 30 dias e trouxe 0 conversas.
   - Quem desliga é a Beleza Boost. O recado vai pelo Rodrigo.
4. **Não há arquivo original da foto de Natal do Spa.** Fica a versão refeita a partir do print.
