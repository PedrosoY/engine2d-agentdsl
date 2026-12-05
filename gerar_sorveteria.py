"""Gera as partes "de dados" do ProjetoSorveteria: chão e decoração (Kenney Tiny Factory, CC0), prefabs,
cena, projeto.json, programa inicial, LEIA-ME e as soluções de cada fase (Solucoes/).

Os scripts (Assets/Scripts) e os sprites dos itens já ficam na pasta do projeto.
    python gerar_sorveteria.py
"""
import json
import random
import sys
from pathlib import Path

from PIL import Image

RAIZ = Path(__file__).parent
PROJ = RAIZ / "ProjetoSorveteria"
FAB = RAIZ / "assets/kenney_tiny_factory/Tiles"
SPR = PROJ / "Assets/Sprites"
T = 48                                     # ladrilho de 16 px ampliado 3x


def tile(n):
    return Image.open(FAB / f"tile_{n:04d}.png").convert("RGBA")


def gerar_chao():
    """A fábrica ocupa 770 x 720 px: fila dos clientes no alto, balcão (esteira), cozinha embaixo."""
    rnd = random.Random(3)
    img = Image.new("RGBA", (16 * 16, 15 * 16))
    pisos = [tile(n) for n in (0, 0, 0, 0, 1, 2)]
    fila = [tile(3)]
    for ty in range(15):
        for tx in range(16):
            if ty <= 3:
                t = rnd.choice(fila)
            elif ty == 4:
                t = tile(49 if tx == 0 else (51 if tx == 15 else 50))
            else:
                t = rnd.choice(pisos)
            img.paste(t, (tx * 16, ty * 16), t)
    faixa = [tile(n) for n in (117, 118, 119)]
    for tx in range(1, 11):                                   # faixa amarela atrás das estações
        t = faixa[0 if tx == 1 else (2 if tx == 10 else 1)]
        img.paste(t, (tx * 16, 14 * 16 + 4), t)
    grande = img.resize((16 * T, 15 * T), Image.NEAREST).crop((0, 0, 770, 720))
    (SPR / "Mapa").mkdir(parents=True, exist_ok=True)
    grande.save(SPR / "Mapa/fabrica.png")
    for nome, n in (("caixa", 73), ("caixa2", 85), ("barril", 126), ("engrenagem", 114), ("placa", 125),
                    ("ferramentas", 110)):
        (SPR / "Decoracao").mkdir(exist_ok=True)
        tile(n).save(SPR / f"Decoracao/{nome}.png")


def objeto(nome, x=0.0, y=0.0, componentes=(), escala=1.0, tag="", ativo=True, filhos=()):
    return {"nome": nome, "tag": tag, "ativo": ativo,
            "transform": {"x": float(x), "y": float(y), "rotacao": 0.0, "escala_x": escala, "escala_y": escala},
            "componentes": list(componentes), "filhos": list(filhos)}


def comp(tipo, **campos):
    return {"tipo": tipo, "campos": campos}


def sprite(img, ordem=2, **kw):
    return comp("SpriteRenderer", imagem=img, ordem=ordem, **kw)


def estacao(nome, x, y, lado=1.0, ativo=True, img=None):
    return objeto(nome, x, y, [sprite(f"Assets/Sprites/Estacoes/{img or nome}.png", 2),
                               comp("Estacao", nome_dsl=nome, lado=lado)], escala=5.0, ativo=ativo)


def gerar_cena():
    deco = [objeto(n, x, y, [sprite(f"Assets/Sprites/Decoracao/{img}.png", 1, estatico=True)], escala=e)
            for n, img, x, y, e in (("caixa A", "caixa", 705, 92, 4.0), ("caixa B", "caixa2", 705, 150, 4.0),
                                    ("caixa C", "caixa", 748, 120, 3.0), ("barril", "barril", 745, 185, 3.5),
                                    ("engrenagem", "engrenagem", 735, 420, 3.0),
                                    ("ferramentas", "ferramentas", 30, 420, 3.0),
                                    ("placa da porta", "placa", 22, 650, 3.0))]
    objetos = [
        objeto("Câmera", 640, 360, [comp("CameraPrincipal", zoom=1.0, cor_fundo=[0.09, 0.1, 0.13, 1.0])]),
        objeto("Chão", 385, 360, [sprite("Assets/Sprites/Mapa/fabrica.png", 0, estatico=True)]),
        objeto("Decoração", 0, 0, filhos=deco),
        objeto("Estações", 0, 0, filhos=[
            estacao("balcao", 385, 505, lado=-1.0), estacao("bancada3", 540, 505, lado=-1.0, img="bancada"),
            estacao("armazem", 70, 110), estacao("maquina", 175, 110), estacao("bancada1", 280, 110, img="bancada"),
            estacao("caldas", 385, 110), estacao("bancada2", 490, 110, img="bancada"),
            estacao("coberturas", 595, 110)]),
        objeto("Agentes", 0, 0, [comp("ServicoAgentes", arquivo="Assets/Agentes/fabrica.agt", intencoes=True)]),
        objeto("Loja", 0, 0, [comp("Loja")]),
        objeto("Interface", 0, 0, [comp("Interface")]),
    ]
    (PROJ / "Assets/Cenas").mkdir(parents=True, exist_ok=True)
    (PROJ / "Assets/Cenas/Loja.cena").write_text(
        json.dumps({"nome": "Loja", "objetos": objetos}, indent=2, ensure_ascii=False), encoding="utf-8")


def gerar_prefabs():
    pasta = PROJ / "Assets/Prefabs"
    pasta.mkdir(parents=True, exist_ok=True)
    robo = objeto("robo", 0, 0, [sprite("Assets/Sprites/Personagens/robo.png", 5),
                                 comp("ComportamentoAgente", modelo="todos", olhar_movimento=False),
                                 comp("Robo")], escala=4.0, tag="robo")
    cliente = objeto("cliente", 0, 0, [sprite("Assets/Sprites/Personagens/cliente.png", 4), comp("Cliente")],
                     escala=4.0, tag="cliente")
    for nome, d in (("robo", robo), ("cliente", cliente)):
        (pasta / f"{nome}.prefab").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")


LEIA_ME = """FÁBRICA DE SORVETE: um jogo de programação com a AgentDSL

Você não controla os robôs pelo teclado: escreve o PROGRAMA deles (AgentDSL) no painel da direita e
aperta Executar. Cada robô é um agente BDI: tem CRENÇAS (o que percebe, o que guardou, o que contaram),
OBJETIVOS (+!g) e INTENÇÕES (os planos em andamento). São 13 fases; cada uma acrescenta UMA ideia:

  1 O primeiro sorvete          plano: +!objetivo <- a; b; c.
  2 Sem parar                   um objetivo que chama a si mesmo (repetir)
  3 Quando dá errado            falhas e planos -!objetivo
  4 Cada um pede um sabor       percepções, condições e variáveis (pedido_sabor(S))
  5 Calda e cobertura           vários planos para o mesmo objetivo; nada; verdadeiro
  6 Memória                     crenças próprias, -+crença, comparações
  7 Dois robôs, uma fila        mentes separadas: contar(todos, ...) e desmentir(todos, ...)
  8 Linha de produção           cargos; contar(robo2, ...) e o plano +crença que reage
  9 O cliente foi embora        enquanto: o robô reconsidera e larga o plano quando o mundo muda
 10 O cliente mudou de ideia    revisão de crença: desmentir + contar, -crença[fonte(robo1)], desistir
 11 Quem está livre?            regras: disponivel(R) :- sorveteiro(R) & nao ocupado(R).
 12 A franquia                  consultar(todos, anotado(_N)) e o agente gerente que compra robôs
 13 A sorveteria completa       4 robôs (2 atendentes, 2 sorveteiros) usando tudo ao mesmo tempo

O SORVETE tem quatro etapas, nesta ordem: casquinha (pode quebrar), sorvete (a máquina entope),
calda (acaba e precisa repor) e cobertura (pode escorregar). Cada cliente pega um número (#3) e o
robô percebe esperando(3). Se dois robôs perguntam o pedido ao MESMO cliente, ele diz "já falei!",
fica menos paciente e paga a metade. Às vezes o cliente muda o sabor; clientes com pressa vão embora.

Os comandos levam tempo: o robô anda até a estação, espera a vez e trabalha. Enquanto isso a intenção
fica parada; as outras intenções continuam PENSANDO (mudar crenças, mandar recados), como as intenções
intercaladas do Jason. Se um comando falha, o objetivo falha e o robô procura um plano -!objetivo.

Construções de BDI da AgentDSL:
  contar(robo2, b)            robo2 passa a acreditar em b (evento +b nele, com fonte robo1)
  desmentir(robo2, b)         robo2 deixa de acreditar (evento -b, com fonte robo1)
  pedir(robo2, g)             robo2 ganha o objetivo g (evento +!g)
  consultar(robo2, b(X))      pergunta: robo2 responde cada b(...) em que acredita
  b(R) :- c(R) & nao d(R).    regra: b vale sempre que as condições valem (deduzida, sem evento)
  b[fonte(F)]                 de onde veio a crença: eu, percepcao ou o agente que contou
  +!g enquanto c <- ...       condição de manutenção: se c deixa de valer, o plano é largado
  desistir(g)                 larga as intenções que estão tentando alcançar g

MENTES (F2 ou o botão "Mentes F2"): uma janela que se arrasta pelo título, muda de tamanho pelo canto
e rola com a roda do mouse. Para cada robô mostra as CRENÇAS (o que ele vê, o que guardou e o que
contaram, e quem), o que DEDUZ (regras), o que está FAZENDO (cada intenção, a ação de agora e as
próximas) e os últimos pensamentos. Clique no título de uma seção (a setinha) para recolher ou abrir.
A aba Todos resume os robôs. Clique num robô no mundo para escolher qual ver.

TELA: o jogo usa o tamanho da sua tela e se ajusta (janela maximizada no demo, tela cheia pelo menu). O
botão > na borda do painel de código recolhe o painel e a fábrica ocupa o espaço; < abre de novo. A lição
rola com a roda do mouse e mostra O QUE FAZER, COMO e uma DICA.

SOLUÇÃO: o botão Solução escreve a solução da fase, já executa e libera a próxima. As setas < > ao lado
de FASE, no topo (ou PageUp/PageDown), voltam e avançam entre as fases liberadas: bom para apresentar.

Teclas: Ctrl+Enter executa · Esc abre o mapa de fases · PageUp/PageDown trocam de fase · || pausa e x1/x2/x4 mudam a velocidade · F2 mentes
Editor: autocompletar (Tab/Enter), Ctrl+Z/Y, Ctrl+C/X/V, Ctrl+/ comenta, Alt+setas movem a linha.
Progresso em Saves/progresso.json (apague para recomeçar).

Modo demonstração (o jogo se joga sozinho, da fase 1 à última):
    python demo_sorveteria.py            (Espaço pausa, + e - mudam a velocidade)

Onde está cada coisa:
- Assets/Scripts/Fases.py      -> as 13 fases: lição, cardápio, cargos, objetivo e solução
- Assets/Scripts/Cardapio.py   -> sabores, caldas, coberturas, preços e percepções
- Assets/Scripts/Robo.py       -> comandos dos robôs (andar, esperar a vez, falhar, desistir)
- Assets/Scripts/Loja.py       -> clientes, caixa, objetivo, janelas -> programa da DSL, gerente
- Assets/Scripts/Interface.py  -> painel de código, lição, mapa de fases, vitória
- Assets/Scripts/EditorCodigo.py -> editor de texto com os atalhos do VS Code
- Solucoes/                    -> a solução de cada fase (spoiler!)

Sprites: Kenney (Tiny Factory e Pixel Platformer Food Expansion), licença CC0.
"""


def gerar_textos():
    (PROJ / "projeto.json").write_text(json.dumps({"nome": "Fábrica de Sorvete v2", "cena_inicial": "Assets/Cenas/Loja.cena",
                                                   "largura": 1280, "altura": 720, "tela_nativa": True}, indent=2,
                                                  ensure_ascii=False),
                                       encoding="utf-8")
    (PROJ / "Assets/Agentes").mkdir(parents=True, exist_ok=True)
    (PROJ / "Assets/Agentes/fabrica.agt").write_text(
        "// Programa inicial. As janelas de código do jogo substituem este programa ao apertar Executar.\n"
        "modelo todos {\n    +!comecar <- dancar.\n}\n", encoding="utf-8")
    (PROJ / "LEIA-ME.txt").write_text(LEIA_ME, encoding="utf-8")
    sys.path.insert(0, str(PROJ / "Assets/Scripts"))
    from Fases import FASES, nome_janela
    pasta = PROJ / "Solucoes"
    pasta.mkdir(exist_ok=True)
    for f in pasta.glob("*.agt"):
        f.unlink()
    for i, f in enumerate(FASES):
        for alvo, txt in f["solucao"].items():
            (pasta / f"fase{i + 1}_{alvo}.agt").write_text(
                f"// Fase {i + 1}: {f['titulo']} (janela {nome_janela(alvo)})\n{txt}\n", encoding="utf-8")


def main():
    gerar_chao()
    gerar_prefabs()
    gerar_cena()
    gerar_textos()
    (PROJ / "Saves").mkdir(exist_ok=True)
    print("ProjetoSorveteria gerado.")


if __name__ == "__main__":
    main()
