"""Preço em comentário público (Rodrigo, 07/12/2026: "Sim para tudo").

Só responde quando o comentário INTEIRO é a pergunta do valor de UM serviço desta tabela.
Termo genérico ("escova", "massagem", "unha"), pacote, combo ou qualquer frase a mais: sem resposta.
Valores: resposta do diretor de marketing de 07/12 (PRECOS_vigentes_para_respostas.md). A cada
rodada o valor é conferido com o cadastro do Trinks; se divergir, não responde.
"""
import json, os, re, unicodedata

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = {'ESCOVA': 'data/servicos_cache.json', 'SPA': 'data/spa/servicos_cache.json'}

# (formas de escrever, como respondemos, valor, nome no Trinks)
TABELA = {
    'ESCOVA': [
        (r'(fast )?escova lisa', 'Escova lisa', 89, 'FAST ESCOVA - LISA'),
        (r'(fast )?escova modelada', 'Escova modelada', 109, 'FAST ESCOVA - MODELADA'),
        (r'trancas?', 'Tranças', 89, 'FAST TRANÇAS'),
        (r'penteados?', 'Penteado', 129, 'FAST PENTEADOS'),
        (r'(fast )?retoque( de raiz| da raiz)?', 'Fast Retoque', 189, 'FAST RETOQUE'),
        (r'premium repair', 'Premium Repair', 199, 'PREMIUM REPAIR'),
        (r'pes? e maos?', 'Pés e mãos', 106, 'PÉS E MÃOS'),  # Rodrigo 09/12: 106; Trinks ainda 96, então não responde até bater
        (r'plastica dos pes', 'Plástica dos pés', 99, 'PLÁSTICA DOS PÉS'),
        (r'plastica dos pes vip', 'Plástica dos pés VIP', 129, 'PLÁSTICA DOS PÉS VIP'),
        (r'design de sobrancelhas?', 'Design de sobrancelha', 60, 'DESIGN SOBRANCELHAS'),
        (r'(make|maquiagem) casual', 'Make casual', 159, 'FAST MAKE CASUAL'),
        (r'(make|maquiagem) vip', 'Make VIP', 189, 'FAST MAKE VIP'),
        (r'ozonioterapia', 'Ozonioterapia', 79, 'OZONIOTERAPIA'),
    ],
    'SPA': [
        (r'(fast )?spa casual', 'Fast Spa Casual (1h)', 179, 'FAST SPA CASUAL'),
        (r'((fast )?spa|massagem) detox', 'Fast Spa Detox', 199, 'FAST SPA DETOX'),
        (r'renove se', 'Renove-se (45 min)', 149, 'RENOVE-SE EM 45'),
        (r'(massagem )?neuro relax', 'Neuro Relax', 149, 'FAST ALIVIO NEURO RELAX'),
        (r'(massagem )?(para )?pernas e pes cansad[oa]s', 'Pernas e pés cansados', 149, 'MASSAGEM PERNAS E PÉS CANSADAS'),
        (r'reflexologia( podal)?', 'Reflexologia podal', 149, 'REFLEXOLOGIA PODAL'),
        (r'(fast )?spa kids', 'Fast Spa Kids', 129, 'FAST SPA KIDS'),
        (r'(quick massagem|massagem quick)', 'Quick massagem (15 min)', 99, 'QUICK MASSAGEM'),
        (r'limpeza de pele casual', 'Limpeza de pele casual', 159, 'LIMPEZA DE PELE CASUAL'),
        (r'banho de lua', 'Banho de lua', 249, 'BANHO DE LUA (novo)'),
    ],
}
SAUDA = r'((oi+|ola|bom dia|boa tarde|boa noite|tudo bem|em media) )*'
ARTIGO = r'( (o|a|os|as|um|uma|de|da|do|das|dos))*'
ANTES = (r'((qual|quais)( e| o| os| seria)*( o| os)? (valor|valores|preco|precos)'
         r'|(quanto|qto)( que)?( (e|custa|fica|sai|esta|ta))?'
         r'|(gostaria|queria)( de)? saber o (valor|preco)'
         r'|(valor|valores|preco|precos))' + ARTIGO + ' ')
DEPOIS = r' (e )?(quanto|qto)( que)?( (e|custa|fica|sai|esta|ta))?'
FIM = r'( (por favor|pfv|pf|ai|com voces|com vcs))*'


def _limpa(texto):
    s = ''.join(c for c in unicodedata.normalize('NFD', texto.lower()) if unicodedata.category(c) != 'Mn')
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', s).split())


def _no_trinks(loja, nome, valor):
    try:
        d = json.load(open(os.path.join(RAIZ, CACHE[loja]), encoding='utf-8'))
    except (OSError, ValueError):
        return False
    achados, pilha = [], [d]
    while pilha:
        x = pilha.pop()
        if isinstance(x, dict):
            if x.get('nome', x.get('name', x.get('descricao'))) == nome:
                achados += [x[k] for k in ('preco', 'valor', 'price', 'precoVenda') if isinstance(x.get(k), (int, float))]
            if isinstance(x.get(nome), (int, float)):
                achados.append(x[nome])
            pilha += x.values()
        elif isinstance(x, list):
            pilha += x
    return bool(achados) and all(v == valor for v in achados)


def servico(texto, loja):
    """(nome, valor) se o comentário é a pergunta do valor de um único serviço; senão None."""
    s = _limpa(texto)
    for formas, nome, valor, trinks in TABELA[loja]:
        alvo = '(%s)' % formas
        if re.fullmatch(SAUDA + '(' + ANTES + alvo + '|' + alvo + DEPOIS + ')' + FIM, s):
            return (nome, valor) if _no_trinks(loja, trinks, valor) else None
    return None
