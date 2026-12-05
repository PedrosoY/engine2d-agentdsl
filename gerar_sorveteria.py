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


def estacao(nome, x, y, lado=1.0, ativo=True):
    return objeto(nome, x, y, [sprite(f"Assets/Sprites/Estacoes/{nome}.png", 2),
                               comp("Estacao", nome_dsl=nome, lado=lado)], escala=5.0, ativo=ativo)


def gerar_cena():
    deco = [objeto(n, x, y, [sprite(f"Assets/Sprites/Decoracao/{img}.png", 1, estatico=True)], escala=e)
            for n, img, x, y, e in (("caixa A", "caixa", 640, 100, 4.0), ("caixa B", "caixa2", 700, 100, 4.0),
                                    ("caixa C", "caixa", 670, 160, 4.0), ("barril", "barril", 735, 165, 4.0),
                                    ("engrenagem", "engrenagem", 735, 420, 3.0),
                                    ("ferramentas", "ferramentas", 30, 420, 3.0),
                                    ("placa da porta", "placa", 22, 650, 3.0))]
    objetos = [
        objeto("Câmera", 640, 360, [comp("CameraPrincipal", zoom=1.0, cor_fundo=[0.09, 0.1, 0.13, 1.0])]),
        objeto("Chão", 385, 360, [sprite("Assets/Sprites/Mapa/fabrica.png", 0, estatico=True)]),
        objeto("Decoração", 0, 0, filhos=deco),
        objeto("Estações", 0, 0, filhos=[
            estacao("balcao", 385, 505, lado=-1.0),
            estacao("armazem", 90, 110), estacao("maquina", 215, 110),
            estacao("bancada", 345, 110, ativo=False), estacao("coberturas", 480, 110, ativo=False)]),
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
aperta Executar. São 12 fases, cada uma com uma lição e uma parte nova da linguagem:

  1 O primeiro sorvete      sequência de comandos (+!objetivo <- a; b; c.)
  2 Sem parar               um objetivo que chama a si mesmo (repetir)
  3 Quando dá errado        falhas e planos -!objetivo
  4 Cada um pede um sabor   condições e variáveis (pedido_sabor(S))
  5 Com ou sem cobertura    vários planos, nao, verdadeiro
  6 Dois robôs              vários agentes com o mesmo programa
  7 Memória                 crenças próprias, -+crença, comparações
  8 Linha de produção       contar(robo2, pronto): pôr uma crença na cabeça de outro robô
  9 Atendente e sorveteiro  comanda com senha: contar(robo2, pedido(N, S, C)), entregar_para(N)
 10 O zelador               pedir(robo2, limpar_maquina): dar um objetivo a outro robô
 11 A equipe                destino em variável: o atendente reveza entre dois sorveteiros
 12 A franquia              o agente gerente compra robôs sozinho

Os comandos levam tempo: o robô anda até a estação, espera a vez e trabalha. Enquanto isso o plano
fica parado (modo com intenções da AgentDSL, como no Jason). Se um comando falha, o objetivo falha e o
robô procura um plano -!objetivo; depois dele, continua de onde estava.

Os robôs conversam mexendo na mente uns dos outros (como os atos de fala do Jason):
  contar(robo2, pronto)      robo2 passa a acreditar em pronto (evento +pronto nele)
  desmentir(robo2, pronto)   robo2 deixa de acreditar (evento -pronto)
  pedir(robo2, limpar)       robo2 ganha o objetivo limpar (evento +!limpar)

MENTES (F2 ou o botão "Mentes F2"): mostra o que cada robô percebe, no que acredita (e quem contou),
os eventos na fila e a intenção em andamento, com a ação atual e as variáveis. Clique num robô para
escolher qual ver.

Teclas: Ctrl+Enter executa · Esc abre o mapa de fases · x1/x2/x4 mudam a velocidade · F2 mentes
Editor: autocompletar (Tab/Enter), Ctrl+Z/Y, Ctrl+C/X/V, Ctrl+/ comenta, Alt+setas movem a linha.
Progresso em Saves/progresso.json (apague para recomeçar).

Modo demonstração (o jogo se joga sozinho, da fase 1 à franquia):
    python demo_sorveteria.py            (Espaço pausa, + e - mudam a velocidade)

Onde está cada coisa:
- Assets/Scripts/Fases.py      -> as 12 fases: lição, cardápio, objetivo e solução
- Assets/Scripts/Robo.py       -> comandos dos robôs (andar, esperar a vez, falhar)
- Assets/Scripts/Loja.py       -> clientes, caixa, objetivo, janelas -> programa da DSL, gerente
- Assets/Scripts/Interface.py  -> painel de código, lição, mapa de fases, vitória
- Assets/Scripts/EditorCodigo.py -> editor de texto com os atalhos do VS Code
- Solucoes/                    -> a solução de cada fase (spoiler!)

Sprites: Kenney (Tiny Factory e Pixel Platformer Food Expansion), licença CC0.
"""


def gerar_textos():
    (PROJ / "projeto.json").write_text(json.dumps({"nome": "Fábrica de Sorvete v2", "cena_inicial": "Assets/Cenas/Loja.cena",
                                                   "largura": 1280, "altura": 720}, indent=2, ensure_ascii=False),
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
