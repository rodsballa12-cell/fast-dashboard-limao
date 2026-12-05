# Primeira abordagem pelo WhatsApp, feita pelo agente (PROPOSTA, aguarda o "aprovado" do Rodrigo)

**Ideia do Rodrigo, 05/12/2026.** O agente de atendimento manda **só a primeira
mensagem** dos grupos da página da recepção. Quando a recepção chega, a cliente
já respondeu ou está respondendo, e a equipe continua a conversa.

**Status: NÃO LIGADO.** Enquanto o Rodrigo não aprovar os textos e as regras
abaixo, vale a regra do projeto: nenhuma mensagem a cliente sem aprovação dele.

## Como o envio funciona

É o mesmo que o botão "💬" da página da recepção faz, só que feito pelo agente
no Chrome do PC:

1. A recepção de cada loja conecta o **WhatsApp Web** da loja no Chrome do PC
   (Aparelhos conectados no app da loja). O número continua no celular da
   recepção, e as conversas aparecem nos dois.
2. O agente pega a lista do dia com `python scripts/conferir_recepcao.py`.
3. Para cada cliente, abre `https://wa.me/<telefone>?text=<texto>` no WhatsApp
   Web **da loja certa**, confere nome e loja e aperta enviar.
4. Registra cada envio em `...\Atendimento_DMs\Funil\primeira_abordagem.md`
   (data, hora, loja, grupo, primeiro nome) e os números em `data/recepcao_crm.json`.

O Business Suite (Direct e Messenger) **não serve** para isso: ele só responde
quem já escreveu, e as listas da recepção são por telefone.

## Regras (todas obrigatórias)

- **Só os textos aprovados abaixo.** O agente troca só o primeiro nome. Não inventa
  preço, desconto nem brinde.
- **Horário:** de segunda a sábado, **entre 9h e 11h**, antes da recepção engrenar.
  Nunca à noite e nunca de madrugada.
- **Limite:** no máximo **15 mensagens por loja por dia**, com 1 a 3 minutos entre
  uma e outra. Volume baixo protege o número da loja contra bloqueio do WhatsApp.
- **Uma vez só:** a mesma cliente não recebe a mesma mensagem de novo. Se já
  existir conversa nos últimos 7 dias, ela fica para a recepção.
- **Não responde.** Se a cliente responder, quem continua é a recepção. O agente
  não segue a conversa.
- **Para tudo** se o WhatsApp Web mostrar qualquer aviso da Meta, se o número for
  da loja errada ou se aparecer erro de envio. Avisa o Rodrigo na hora.
- **Recepção avisada:** os grupos que o agente cobre saem da tarefa da recepção.
  Ela só continua as conversas e cuida dos grupos que ficarem de fora.

## Fases

1. **Piloto de 7 dias:** aniversário e pós-venda, nas duas lojas.
2. Se a régua subir: retoque (Escova) e pacote acabando.
3. Clientes sumidas por último, porque é o grupo maior e o de mais risco de
   parecer spam.

**Régua do piloto:** quantas responderam e quantas voltaram em 30 dias, comparado
com as semanas anteriores (no Spa, hoje voltam 29% das clientes novas).

## Textos para aprovar (os mesmos da página da recepção)

**Aniversário, Escova**
> Oi, {nome}, parabéns pelo seu dia! 🎂 Vem comemorar com a gente. Sem hora marcada, é só chegar.

**Aniversário, Spa**
> Oi, {nome}, parabéns pelo seu dia! 🎂 Vem comemorar com a gente no Fast Spa. Pode vir como está, sem hora marcada.

Se houver brinde de aniversário, o Rodrigo diz qual, por loja, e ele entra na frase.

**Pós-venda (dia seguinte ao atendimento), as duas lojas**
> Oi, {nome}, aqui é da {Fast Escova Limão | Fast Spa Limão}. Obrigada por ter vindo ontem. Gostou do atendimento? Se postar, marca a gente: @{perfil da loja}

**Retoque, 15 a 25 dias (fase 2)**
> Oi, {nome}, tudo bem? Já deve estar na hora de retocar a raiz. O Fast Retoque leva 30 minutos. Se vier até amanhã, a hidratação é por nossa conta: é só mostrar esta mensagem na recepção.

**Pacote acabando (fase 2)**
> Oi, {nome}, tudo bem? Seu pacote de {pacote} está no fim: {falta só 1 sessão | faltam só 2 sessões}. Se quiser, já deixo a renovação pronta para a sua próxima vinda.
