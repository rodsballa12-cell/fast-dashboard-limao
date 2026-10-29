# Ficha de documentos · FAST Limão

**Versão 1 · 29/10/2026.** Montada na nuvem com os **logos oficiais** e as **peças aprovadas** da
abertura (ramo `claude/focused-keller-0bcwlw`, pasta `artes-abertura/`). **Aguarda o aval do Rodrigo**
e a conferência do Marketing no PC com o vault (`14_` e `15_`).

## Como usar

O código está em `modelos/kit.js`. Os modelos vazios ficam em `modelos/modelo-<pele>.docx` e são
gerados por `node docs/marketing/modelos/gerar_modelos.js`.

```js
const K = require('./docs/marketing/modelos/kit');
K.salvar(K.documento({ pele: 'escova' | 'spa' | 'consolidado', rotulo, titulo, blocos: [
  K.secao('1 · Seção', pele), K.p('texto', pele), K.lista([...], pele),
  K.sub('FAST Escova', 'escova'), K.tabela(larguras, linhas, { pele: 'escova', total: true }),
]}), 'saida.docx');
```

**Escova → `escova` · Spa → `spa` · as duas lojas → `consolidado`.** No documento consolidado, cada
bloco que é de uma loja usa a pele dela (`K.sub(..., 'escova')`, `K.tabela(..., {pele:'spa'})`).

Documento com salário ou dado de pessoa **não vai para o repositório**. Só o modelo vai.


## Padrão premium (oficial para documento que vai para alguém) · v1.1, 29/10/2026

O Rodrigo achou o Word "muito pobre". **Documento oficial sai em PDF pelo padrão premium**:
`modelos/premium/fast.css` + `modelos/premium/render.js` (Chromium + Montserrat do Google Fonts).
Word (`kit.js`) fica só para o que precisa ser editado por outra pessoa.

- **Capa:** faixa dupla de página inteira (preta com o logo da Escova, verde-água com o do Spa) com
  filete amarelo e petróleo, título em Montserrat 900 de 34 pt e três cartões de número.
- **Miolo:** cabeçalho com os dois logos em versão escura, rótulo da seção em verde-água
  espaçado, título de 20 pt com filete bicolor, regras em cartões numerados, tabelas com
  cabeçalho carvão e gráficos em HTML.
- **Bloco de loja:** cartão com topo na cor da loja (preto/amarelo ou verde-água), chips de valor
  e bônus em faixa clara.
- **Peles:** `<body class="escova|spa|consolidado">`.
- **Gerar:** `node docs/marketing/modelos/premium/render.js entrada.html saida.pdf [pasta_previas]`.
  Sempre abra as prévias e confira se nada invade o rodapé antes de entregar.
- **Variação formal** (`<body class="... formal">`) para proposta de emprego, contrato e carta:
  capa com faixa mais baixa, título em 24 pt sem destaque colorido, cartões brancos com filete,
  texto em cláusulas numeradas (`.clausula`), saudação "Prezada", "Atenciosamente" e linhas de
  assinatura. Rodapé: "Documento confidencial".
- **Referência viva:** a proposta da gerente (29/10). Ela não está no repositório porque traz salário.

## Cores (lidas dos arquivos de logo, pixel a pixel)

| | Hex | Onde |
|---|---|---|
| Amarelo FAST | `#FBD300` | logo Escova, acento, filete, barra |
| Amarelo claro | `#FFF6C2` | linha de total na Escova |
| Preto | `#000000` | faixa e cabeçalho de tabela da Escova |
| Verde-água | `#00A6A4` | logo Spa, faixa, cabeçalho de tabela do Spa |
| Verde-água escuro | `#006C6B` | títulos do Spa |
| Verde-água claro | `#DFF5F4` | linha de total no Spa |
| Grafite | `#2B3133` | "fast" do logo do Spa, texto e cabeçalho do consolidado |
| Cinza | `#5B6568` | legendas e rótulos |

> **Atenção (conferido no PC em 29/10/2026):** os valores acima são os que o kit usa hoje, mas **divergem
> dos arquivos oficiais** de `OneDrive\Franquia - FAST\Claude\Marketing\Marca\`. Os logos de `marca/`
> (760 px) são versões refeitas, não os originais (6.900 a 7.100 px). Vale o arquivo oficial.
>
> | | Kit (este documento) | Oficial | Onde se vê |
> |---|---|---|---|
> | Amarelo da Escova | `#FBD300` | `#FFD50C` (PNG oficial ≈ `#FCD40C`) | vault 14/15 e logo oficial |
> | Verde-água do Spa | `#00A6A4` | `#3FB1AF` | símbolo vetorial oficial (SVG) e vault 14 |
> | "fast" do Spa em fundo claro | grafite `#2B3133` | petróleo `#0E5A5F` (PNG oficial ≈ `#0C585C`) | logo oficial positivo e vault 14 |
> | Creme e oliva (materiais do Spa) | não consta | `#F7E6D5` e `#7FA845` | vault 14 |
>
> Os arquivos de logo do kit e o `fast.css` ainda usam os valores da coluna "Kit". **Trocar exige
> decisão do Rodrigo**, porque muda o visual de tudo que o kit gera (inclusive o contrato da gerente).

## Tipografia

O kit usa Montserrat em todo o documento. **Conferido em 29/10: não há regra de Montserrat no vault**
(`69_Padrao_Visual.md` não cita). A pasta oficial `Marca\Fontes\` traz **Nueva Std** (serifada, para
palavra de destaque) e **Poppins** (sem serifa), e o `LEIA-ME` dos modelos do Spa diz que a fonte oficial
"não é Montserrat". As peças da abertura usavam fonte do sistema e Georgia. **Decisão pendente do
Rodrigo:** manter Montserrat nos documentos ou trocar pela família oficial.

| Uso | Tamanho | Peso | Detalhe |
|---|---|---|---|
| Título do documento | 24 pt | Bold | CAIXA ALTA |
| Rótulo acima do título | 8,5 pt | Bold | CAIXA ALTA, espaçado |
| Título de seção | 13 pt | Bold | CAIXA ALTA, espaçado, filete na cor da pele |
| Subtítulo de bloco | 11 pt | Bold | barra lateral na cor da loja |
| Corpo | 10,5 pt | Regular | entrelinha 1,2 |
| Tabela | 9,5 pt | Regular, cabeçalho Bold | cabeçalho CAIXA ALTA |
| Legenda | 9 pt | Itálico | cinza |
| Rodapé | 8 pt | Bold + Regular | SEM HORA MARCADA · @perfil |

## Página

- A4 com margens de 2,5 cm nas laterais, 1,8 cm no topo e 1,9 cm embaixo.
- **Faixa de logo no topo:**
  - Escova: faixa preta com o logo `fastescova-claro`;
  - Spa: faixa verde-água com o logo `fastspa-branco`;
  - Consolidado: as duas lado a lado, metade preta e metade verde-água.
- **Rodapé:** SEM HORA MARCADA mais o perfil do Instagram, com filete na cor da pele. **Sem endereço
  até o número ser confirmado** (as peças dizem 358, outras peças 362 e o Google 382).

## Logos (`marca/`)

| Arquivo | Fundo |
|---|---|
| `fastescova-claro.png` | escuro (fast branco + escova amarelo) |
| `fastescova-escuro.png` | claro (fast grafite + escova amarelo) |
| `fastescova-preto.png` | claro, uma cor |
| `fastspa-branco.png` | verde-água ou escuro, uma cor |
| `fastspa-claro.png` | escuro (fast branco + spa verde-água) |
| `fastspa-escuro.png` | claro (fast grafite + spa verde-água) |

Nunca redesenhar nem recolorir logo.

**Foto de perfil das redes** (05/12/2026, pedido do Rodrigo: o mesmo ícone em Facebook,
Instagram e WhatsApp). `marca/perfil/escova-perfil-1080.png` (f preto do logo sobre amarelo
`#FBD300`) e `marca/perfil/spa-perfil-1080.png`
(f branco na folha verde-água `#3FB1AF` sobre creme `#F1E2D2`; Rodrigo, 05/12/2026).
O "f" é recortado do próprio arquivo de logo, sem redesenho. 1080×1080, as três plataformas
recortam em círculo. Troca é manual em cada app (a Meta não deixa trocar a foto do Instagram
por API).

**Spa no Natal:** a foto não muda; usa o mesmo `spa-perfil-1080.png`. O dourado de Natal é só da Escova
(Rodrigo, 05/12/2026).

## Pendências para o Marketing no PC

1. ~~Conferir com o vault `14_` e `15_`~~ **Feito em 29/10**: divergências de cor na tabela acima.
2. **Rodrigo decidir** cores e fonte (trocar o kit para o oficial ou manter), e então trocar os logos de `marca/` pelos originais reduzidos sem alterar a cor.
3. ~~Copiar o SVG da folha~~ **Feito**: `marca/fastspa-simbolo-folha.svg`.
4. Endereço: o contrato social registrado da Siibello usa **"Av. Deputado Emílio Carlos, 358, Anexo 362, Limão, CEP 02.720-000"**. Nos documentos da gerente foi esse. Para peças de mídia segue valendo "sem endereço até o número ser confirmado" (358, 362 e 382 aparecem).
