# Parcerias · rotina de segunda (aprende e expande a lista)

**Decisão do Rodrigo, 17/12/2026.** A aba Parcerias da página da recepção
(`recepcao.html`) não pode ser uma foto parada. Toda segunda esta rotina:
1. conta o que a recepção registrou e aprende o que dá resposta;
2. pesquisa de novo os contatos que envelheceram;
3. acrescenta lugares novos perto das lojas;
4. resume tudo para o Rodrigo.

**Responsável pela meta de 5 contatos por semana: Rodrigo** (a Carollina saiu em
19/12/2026; volta para a gerente nova quando houver), que confere o placar toda sexta. A rotina não cobra ninguém; ela só
mede e mostra.

**Só lê e grava a base.** Nunca manda mensagem, nunca liga, nunca preenche
formulário de parceria, nunca oferece preço (proposta é com o cargo Comercial).

## Passo 0: preparar

Na pasta do projeto, no PC:

```
git pull --rebase
python scripts/cofre.py abrir
```

## Passo 1: ler o registro da recepção

O endereço e a chave do registro ficam em `.cofre/chaves.env`
(`FAST_RECEPCAO_SYNC_URL` e `FAST_RECEPCAO_SYNC_TOKEN`). Leia por script, sem
imprimir a chave em lugar nenhum (nem no log, nem no resumo, nem em commit).

A resposta de `GET <URL>?token=<TOKEN>` traz `registros`. Use só as chaves
que começam com `parc|`. O id do lugar vem depois do `|`. O campo `n` é um
JSON com:
- `etapa`;
- `log`, uma lista de `{d: data, c: canal, r: resultado, n: nota, por: quem}`.

Se a leitura falhar, escreva **"registro: NÃO VEJO"** no resumo e siga para o
Passo 3. Nunca conte zero contatos quando a leitura falhou.

## Passo 2: aprender o que dá resposta

Considere todo o histórico (`log`) e cruze com `data/parcerias_base.json`
(campos `tipo`, `pub`, `km`).

- **Na semana** (de segunda a domingo passados): quantos contatos, quantos
  "Marcou conversa", "Pediu proposta" e "Interessado", e quem registrou.
- **Taxa de resposta** por tipo de lugar e por canal. Conta como resposta
  qualquer resultado diferente de "Mensagem enviada" e "Sem resposta".
  Mostre a taxa só com 3 contatos ou mais no grupo; abaixo disso, escreva
  "poucos dados".
- Escreva até 3 frases curtas de aprendizado, cada uma com o número.
  Ex.: "Academias responderam 3 de 5 pelo WhatsApp; colégios 0 de 4".
  Sem dado suficiente, escreva exatamente isso; não invente tendência.

Grave `data/parcerias_semana.json`:

```json
{"data": "AAAA-MM-DD", "semana": {"contatos": 0, "conversas": 0, "propostas": 0},
 "aprendizado": ["frase 1", "frase 2"], "pesquisados": ["p0xx"], "novos": ["p1xx"]}
```

A página mostra as frases de `aprendizado` no placar da aba Parcerias.

## Passo 3: pesquisar de novo 10 lugares

Escolha 10, nesta ordem:
1. `status` com "não confirmado", "mudou" ou "conferir";
2. sem `whatsapp` e sem `tel`;
3. `pesq` mais antigo;
4. os que a recepção marcou "Sem resposta" há mais de 14 dias, para achar
   outro canal.

Pule os parceiros ativos.

Regras da pesquisa, as mesmas de 17/12:
- Só entra dado que aparece escrito numa página que você abriu: site do lugar,
  Instagram, Google Maps, Wellhub/TotalPass, guia. Guarde a página em `fontes`.
- **Nunca nome de pessoa** (o repositório é público): em `quem`, só o cargo
  ("coordenação pedagógica", "dono", "RH").
- Preencha só campo vazio. Telefone diferente do que já está vai para `conf`
  como "outro telefone achado (AAAA-MM-DD): ... fonte ...".
- Lugar fechado, ou que não existe no endereço: `status` =
  "provavelmente fechado ou não existe: conferir antes de abordar".
  Achou que está aberto: limpe o `status` e anote em `conf`.
- Atualize `pesq` com a data de hoje.

## Passo 4: lugares novos (até 5 por semana)

Procure negócios abertos num raio de 5 km das lojas (Av. Dep. Emílio Carlos,
358 e 362, Limão), dos tipos que já estão na base: academia, estúdio, colégio,
clínica, faculdade, clube, empresa com muitas funcionárias.

- Não duplique: confira nome e endereço contra a base.
- Id novo: o próximo `pNNN` livre.
- `etapa` vazia (entra como Mapeado), `km` medido, `pub` de A a D como os
  demais, e os mesmos campos de contato e regras do Passo 3.

Grave a base com `json.dumps(L, ensure_ascii=False, indent=0) + '\n'`, para o
diff mostrar só o que mudou.

## Passo 5: publicar e resumir

```
git add data/parcerias_base.json data/parcerias_semana.json
git commit -m "parcerias: rotina de segunda AAAA-MM-DD"
git push
```

Se o push for recusado: `git pull --rebase` e push de novo. Nunca force-push.

Grave o resumo no vault, em
`02-PROJETOS/Franquia_FAST_Limao/76_Briefings_Agentes/parcerias-AAAA-MM-DD.md`.
No máximo 10 linhas:
- placar da semana contra a meta de 5;
- as frases de aprendizado;
- quantos lugares foram pesquisados e o que mudou (fechados, contatos novos);
- os lugares novos;
- **uma** coisa para o Rodrigo cobrar na sexta.

Escreva em lugares e pessoas, sem nome de arquivo.

## Ponto de decisão: segunda, 18/01/2027

A rotina de 18/01 compara as quatro semanas:
- **10 ou mais contatos registrados:** o aprendizado passa a ordenar os
  "5 desta semana". Proponha ao Rodrigo a mudança na ordem, sem aplicar.
- **Menos de 10:** o problema é uso, não lista. Diga isso na primeira linha do
  resumo.
