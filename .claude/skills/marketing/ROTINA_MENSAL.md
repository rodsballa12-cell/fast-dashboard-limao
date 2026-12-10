# Rotina mensal · chegada do manual de marketing e alinhamento da campanha

**Objetivo:** todo mês a franqueadora publica o Manual de Marketing (Escova e Spa). Esta rotina pega o manual assim que ele chega, resume as regras, aponta o que falta e entrega ao Rodrigo um **alinhamento da campanha do mês** para ele aprovar. Só depois disso a rotina diária cria material.

Quem roda: sessão agendada no PC do Rodrigo (Claude Desktop). Nunca publica, nunca agenda, nunca gasta verba.

## Quando
Do dia 20 ao dia 5 de cada mês, às 9h. O **mês-alvo** é o próximo mês se o dia for 15 ou mais, ou o mês corrente se for 14 ou menos.
Para sem fazer nada **só se** o `Marketing\Campanha_AAAA-MM\ALINHAMENTO.md` do mês-alvo já existir **e** as duas lojas tiverem o seu `RESUMO_Manual_<Escova|Spa>_<mês>.md` em `Manuais_Franqueadora\AAAA-MM\`. Se o alinhamento existe mas falta o manual de uma loja, a rotina continua procurando só o manual que falta e, quando ele chegar, faz o resumo e **acrescenta uma nota datada** ao alinhamento (não refaz o calendário nem apaga o que o Rodrigo já aprovou). Em 05/11/2026 o alinhamento de novembro dizia "manual do Spa não chegou" uma semana depois de o PDF ter chegado, porque a rotina parava antes de olhar.

## Quando e por onde o manual chega (confirmado em 21/10/2026)
O manual de outubro foi publicado em **02/10/2026, às 17h29, no grupo de WhatsApp "[Fast Escova] - Post do Dia"** (PDF de 45 páginas com um resumo das frentes do mês), e depois apareceu no aplicativo Marketing do SULTS. Ou seja: **o manual do mês chega nos primeiros dias do mês, e o WhatsApp é o primeiro lugar**. O mesmo grupo traz, nas semanas seguintes, o **"post do dia"** com a arte e a legenda prontas (hashtag `#PostFastEscova`). O Spa tem o grupo "[Fast Spa] - Post do Dia".
Como a leitura do WhatsApp só é possível pelo aplicativo do WhatsApp no PC com o Rodrigo presente, a rotina **não lê o WhatsApp sozinha**: no dia 2 de cada mês ela pede ao Rodrigo que encaminhe ou deixe o PDF em `_entrada`, e confere o SULTS.

## ONDE O MANUAL REALMENTE FICA NO SULTS (descoberto em 21/10/2026)
O manual de marketing **não vem pelos Comunicados**. Ele fica no **aplicativo Marketing do SULTS**, na biblioteca de materiais: `fastescova.sults.com.br/marketing` > **Materiais** > **Campanhas e Ações 2026** > pasta **do mês** (por exemplo "10. Outubro") > arquivo **"Fast Escova - Manual de Marketing - <Mês> 2026"** (PDF). A pasta do mês também traz subpastas por campanha (em outubro: Premium Repair Home Care, Dia das Crianças, Dia dos Professores, Outubro Rosa - Avatar e Espelho). A biblioteca tem outras pastas úteis: Redes Sociais, Logos, Eventos, Tabelas de Preço Atualizadas, Campanhas e Ações 2025, Combos Editáveis, Produtos Home Care.
A SULTS **não tem API para esse aplicativo** (a API v2 só cobre Compras, Comunicados, Chamados e Checklist). Por isso a busca é feita **pelo Chrome do Rodrigo** (ferramenta Claude in Chrome), só olhando: ao ver que a pasta do mês novo existe e tem o manual, **avisar o Rodrigo e pedir o aval para baixar** (nome do arquivo e origem). Baixar arquivo sem aval é proibido. Com o aval, baixar e guardar em `Manuais_Franqueadora\_entrada\`.
O Spa tem o seu aplicativo em `fastspa.sults.com.br/marketing` (ainda não explorado).

## Limite desta rotina (anotado em 21/10/2026)
- **Dois caminhos, cada um para uma coisa.** A **API** da SULTS (token, só leitura) lê os **Comunicados** das duas lojas. O **navegador** (Chrome do PC do Rodrigo, sessão dele já logada) lê o **aplicativo Marketing**, onde o manual do mês fica, porque a API v2 só cobre Compras, Comunicados, Chamados e Checklist.
- Por isso a busca do manual **só funciona com o app do Claude e o Chrome abertos no PC, e com o Rodrigo logado no SULTS**. Se o app Marketing não carregar (aconteceu no Spa em 21/10: a janela embutida `app.sults.com.br` ficou parada na autenticação), registrar no log, avisar o Rodrigo que precisa entrar de novo e usar a pasta `_entrada`.
- **Pergunta aberta para a franqueadora/SULTS:** existe API (ou exportação automática) para a biblioteca do aplicativo Marketing? Se existir, esta busca passa a ser direta, sem navegador. Fazer a pergunta ao suporte da SULTS pelo canal de chamados do Rodrigo.

## De onde vem o manual (entradas, em ordem)
0. **Aplicativo Marketing do SULTS pelo Chrome** (ver acima), a entrada principal.
1. **SULTS, módulo Comunicados** (API v2, só leitura): `python scripts/marketing/sults_comunicados.py manual --loja escova` e `--loja spa` (cada loja tem o seu token: `SULTS_TOKEN_V2` e `SULTS_TOKEN_V2_SPA`). Exige o token v2 na variável de ambiente `SULTS_TOKEN_V2` (ver "Pendência do token" abaixo). Baixa os anexos dos comunicados com "marketing" ou "manual" no título ou na categoria para `Marketing\Manuais_Franqueadora\AAAA-MM\`.
2. **Pasta de entrada** `Marketing\Manuais_Franqueadora\_entrada\`: o Rodrigo joga ali o PDF quando vier por e-mail ou WhatsApp. Vale também enviar o PDF na conversa.
3. **Pasta `Franquia - FAST\Claude\` (raiz)**: outras sessões já salvaram o manual ali (o do Spa de novembro chegou em 29/10 como `Fast Spa - Novembro 2026 - Manual de Marketing.pdf`). Procurar PDF com "Manual" e o mês no nome; achando, **copiar** (não mover) para `Manuais_Franqueadora\AAAA-MM\`.
O manual pode cobrir dois meses (o do Spa de novembro também cobre dezembro). Nesse caso, o resumo vale para os dois meses.
Extrair texto com `python` normal, sem a opção `-I`. Com `-I` o Python não acha o `pdfplumber` instalado.

Se as duas estiverem vazias: registrar "manual ainda não chegou" em `Marketing\Campanha_AAAA-MM\_log.txt`. **Só avisar o Rodrigo** (PushNotification) no dia 28 de cada mês e no dia 1, se ainda não chegou.

## O que fazer quando o manual chega
1. **Extrair o texto** com `pdfplumber` (não existe `pdftoppm` no PC; para ver as páginas, renderizar com `pypdfium2`). Guardar o texto ao lado do PDF.
2. **Resumo por loja**: `RESUMO_Manual_<Escova|Spa>_<mês>.md` no mesmo formato dos resumos de outubro (linha do mês, frentes e datas, regras do tema sensível, o que o manual **não** diz).
3. **Regras duras primeiro.** Anotar o que o manual proíbe ou limita (em outubro: "Outubro Rosa sem medo, sem doença em estética, sem promoção oportunista"; no Spa, "Rosa só como frase discreta, sem campanha separada"). Elas valem mais do que qualquer ideia criativa.
4. **Comparar com o mês anterior**: o que continua, o que sai, o que é novo. Datas que já passaram não viram peça.
5. **Montar o ALINHAMENTO** em `Marketing\Campanha_AAAA-MM\ALINHAMENTO.md`:
   - campanha-mãe de cada loja e as frentes secundárias, com datas;
   - **calendário editorial do mês**, dia a dia, nas duas páginas, respeitando horários de movimento, feriados e a cadência do Plano de Postagens;
   - **o que falta para criar** (regras de promoção, preços, validade, estoque, arquivos editáveis, vídeos da franqueadora) como `NÃO VEJO`, nunca como suposição;
   - **pontos que pedem aval** (preço, foto com rosto, uso de nome de cliente);
   - o que muda em relação às peças que já existem.
6. **Avisar o Rodrigo** (PushNotification, uma linha): "Manual de <mês> chegou. Alinhamento pronto para aprovar."
7. **Esperar o "aprovado" do alinhamento.** Ao receber, acrescentar ao ALINHAMENTO uma nota datada "APROVADO" com as respostas que o Rodrigo deu depois de montado (elas prevalecem) e registrar no `_log.txt`. **Desde dezembro/2026 a lista de peças do mês vive na aba do mês no Mapa** (artefato único, regra de 26/11), não em script novo: só criar `scripts/marketing/pecas_<AAAA>_<MM>.py` se o Mapa ainda não tiver a aba do mês. Em 02/12/2026 o alinhamento de dezembro foi aprovado com o mês já rodando no Mapa.

## Estado da conexão (testado em 21/10/2026)
- A conexão com o SULTS da **Fast Escova** funciona (token criado pelo Rodrigo, guardado em `SULTS_TOKEN_V2`). A leitura dos Comunicados devolveu 285 itens.
- O **Manual de Marketing de outubro não está nos Comunicados**: o último comunicado é de 06/10 (nº 413). O manual chegou por outro canal. Por isso a pasta `_entrada` continua sendo a entrada principal, e a rotina confere os Comunicados só como segunda chance.
- O **Spa** é outra empresa no SULTS (`fastspa.sults.com.br`) e tem token próprio (`SULTS_TOKEN_V2_SPA`), testado em 21/10: a leitura devolveu 16 comunicados (categorias Marketing e Operação), o último de 21/09 (nº 19, protocolo da Terapia Infantil). O **manual de outubro do Spa também não está nos Comunicados**.
- Comunicados úteis que a rotina pode ler: avisos de estoque e lançamento (por exemplo, o nº 412 sobre Premium Repair Home Care, com a arte do convite).

## Pendência do token (uma vez só)
O token v2 é criado por um **administrador** em `Segurança > API > Gestão de Tokens v2` no SULTS. Ele aparece **uma única vez**. A SULTS ainda não limita o token por módulo: **o mesmo token acessa Compras e Chamados**, inclusive para escrever. Por isso:
- criar um token só para isto, com o nome "Marketing Limão (leitura de comunicados)";
- guardar em variável de ambiente do Windows (`SULTS_TOKEN_V2`), **nunca** no repositório (é público), no vault ou em arquivo de credenciais;
- esta rotina só usa os endpoints `GET /api/v2/comunicado/...`. Desde 21/10/2026 o Rodrigo liberou **leitura** dos outros módulos (chamados, compras, checklists) pela leitura diária `scripts/sults_leitura.py`, ver `.claude/skills/SULTS.md`; escrever continua proibido.
Se o token vazar: criar outro e excluir o antigo.

## Nunca
- Enviar, publicar, agendar ou aceitar comunicado no SULTS (o "aceite" é ato do franqueado).
- Usar o token para escrever qualquer coisa (criar, responder, editar, concluir) em qualquer módulo.
- Inventar regra que o manual não traz.
