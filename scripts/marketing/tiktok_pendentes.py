#!/usr/bin/env python3
"""O que a fila do Instagram tem e o TikTok ainda não recebeu (não publica nada).

  python scripts/marketing/tiktok_pendentes.py                      # posts e reels de hoje e amanhã que faltam
  python scripts/marketing/tiktok_pendentes.py --marcar ID TENTANDO|PROGRAMADO|PULADO "nota"

Marque TENTANDO antes de clicar em Agendar: se a rodada cair no meio, a próxima
confere a lista do TikTok em vez de programar de novo (reel em dobro, 28/12/2026).
"""
import datetime, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import publicador as p

ESTADO = p.MARK + 'TikTok/tiktok_estado.json'
FOLGA_MIN = 30  # o TikTok exige antecedência para programar


def pendentes(itens, feito, agora):
    limite = datetime.datetime.combine(agora.date() + datetime.timedelta(days=2), datetime.time())
    return [i for i in itens if i['status'] == 'AUTO' and i['fmt'] in ('Feed', 'Reel') and not i['so_facebook']
            and agora + datetime.timedelta(minutes=FOLGA_MIN) <= i['quando'] < limite
            and feito.get(i['id'], {}).get('status') not in ('PROGRAMADO', 'PULADO')]


def demo():
    h = datetime.datetime(2026, 12, 29, 8)
    def it(id, **k):
        return dict(dict(id=id, status='AUTO', fmt='Reel', so_facebook=False, quando=h.replace(hour=20)), **k)
    itens = [it('ok'), it('story', fmt='Story'), it('seg', status='SEGURADO'), it('feito'), it('caiu'),
             it('passou', quando=h.replace(hour=7)), it('longe', quando=h + datetime.timedelta(days=2))]
    feito = {'feito': {'status': 'PROGRAMADO'}, 'caiu': {'status': 'TENTANDO'}}
    assert [i['id'] for i in pendentes(itens, feito, h)] == ['ok', 'caiu']


def main():
    demo()
    feito = json.load(open(ESTADO, encoding='utf-8')) if os.path.exists(ESTADO) else {}
    itens = p.carrega_fila(p.FILA)
    if '--marcar' in sys.argv:
        id_, status, nota = (sys.argv[sys.argv.index('--marcar') + 1:] + [''])[:3]
        if status not in ('TENTANDO', 'PROGRAMADO', 'PULADO') or id_ not in {i['id'] for i in itens}:
            sys.exit('NAO marcado: id fora da fila ou status inválido')
        feito[id_] = dict(status=status, nota=nota, em=datetime.datetime.now().isoformat(timespec='minutes'))
        p.grava_json(ESTADO, feito, ensure_ascii=False, indent=1)
        return print('marcado', id_, status)
    saida = [dict(id=i['id'], loja=i['loja'], quando=i['quando'].isoformat(timespec='minutes'), fmt=i['fmt'], nome=i['nome'],
                  legenda=i['legenda'], arquivos=i['arqs'], faltam_arquivos=[a for a in i['arqs'] if not os.path.exists(a)],
                  situacao=feito.get(i['id'], {}).get('status', 'NOVO')) for i in pendentes(itens, feito, datetime.datetime.now())]
    print(json.dumps(saida, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
