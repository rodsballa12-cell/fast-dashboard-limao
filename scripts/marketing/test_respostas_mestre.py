"""python test_respostas_mestre.py: confere a leitura do arquivo e a trava que acha o comentário. Não usa rede."""
import respostas_mestre as m

MD = '''# x
## Aguardando postagem

### 1. Fulana — Fast Escova — Instagram — 16/12
Comentário dela: "Quanto tá  um buquê" (e "Boa tarde" em seguida)
Post: https://www.instagram.com/reel/ABC/
TEXTO: Oi!

### 2. Fast Spa — Facebook — 26/12
Comentário dela: "Eu quero"
Post: https://www.facebook.com/1/videos/2?comment_id=99
TEXTO: Oi, tudo bem?
STATUS: POSTADO em 04/01/2027 09:10
'''
itens = m.le(MD)
assert [i['n'] for i in itens] == [1] and itens[0]['loja'] == 'ESCOVA' and itens[0]['citado'] == 'Quanto tá  um buquê'
spa = m.le(MD.split('STATUS:')[0])[1]
assert (spa['loja'], spa['rede'], spa['texto']) == ('SPA', 'Facebook', 'Oi, tudo bem?')
c = dict(id='2_99', rede='Facebook', texto='eu  QUERO', link='', respondido=False)
assert m.acha(spa, [c])[0] is c
assert m.acha(spa, [dict(c, respondido=True)])[0] is None
assert m.acha(spa, [dict(c, id='2_98')])[0] is None
assert m.acha(spa, [dict(c, texto='outro')])[0] is None
assert m.acha(dict(spa, texto=None), [c])[0] is None
ig = dict(id='7', rede='Instagram', texto='Quanto tá um buquê', link='https://www.instagram.com/reel/ABC/', respondido=False)
assert m.acha(itens[0], [ig])[0] is ig
assert m.acha(itens[0], [ig, dict(ig, id='8')])[0] is None
assert m.le(MD.replace('Aguardando postagem', 'Outra')) == []
assert m.le(MD.replace('## Aguardando postagem', '## Aguardando postagem\n\n## Rascunhos')) == []
assert m.le(MD.replace('TEXTO: Oi!', 'TEXTO: Oi!\nsegunda linha'))[0]['texto'] is None
v = m.le(MD.replace('TEXTO: Oi!', 'TEXTO: Oi!\nVALE ATÉ: 04/01/2027'))[0]
assert v['texto'] == 'Oi!' and v['ate'] == '2027-01-04'
print('ok')
