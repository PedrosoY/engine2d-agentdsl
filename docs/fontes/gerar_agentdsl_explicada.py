"""Gera docs/AgentDSL_explicada.pdf: a linguagem, o compilador, o interpretador, a ligação com a
engine, a comparação com o Jason original e a versão do front-end feita com PLY.

    python docs/fontes/gerar_agentdsl_explicada.py

Os exemplos de saída (tokens, AST, erros) são produzidos na hora pelo próprio compilador.
"""
from __future__ import annotations

import html
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402
import pymupdf  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from agentdsl import ast as A  # noqa: E402
from agentdsl.lexer import tokenizar  # noqa: E402
from agentdsl.parser import analisar  # noqa: E402
from agentdsl.semantica import ACOES_ENGINE, AnalisadorSemantico  # noqa: E402

SAIDA = RAIZ / "docs" / "AgentDSL_explicada.pdf"
IMG = Path(__file__).parent / "img_dsl"
IMG.mkdir(exist_ok=True)
TITULO = "AgentDSL explicada"

AZUL, AZUL2, VERDE, LARANJA, ROXO, CINZA = "#dbe7fb", "#2456a6", "#dff3e4", "#fdebd0", "#ece3f7", "#eef0f4"


# =============================================================================
# Diagramas
# =============================================================================
def _caixa(ax, x, y, w, h, texto, cor, tam=10, negrito=False):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=cor, ec="#5b6b88", lw=1.1))
    ax.text(x, y, texto, ha="center", va="center", fontsize=tam, color="#1d2230",
            fontweight="bold" if negrito else "normal", linespacing=1.25)


def _seta(ax, a, b, texto="", curva=0.0, cor="#5b6b88"):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=13, lw=1.2, color=cor,
                                 connectionstyle=f"arc3,rad={curva}"))
    if texto:
        ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.17, texto, ha="center", fontsize=8, color="#555c6b")


def _figura(w, h):
    fig, ax = plt.subplots(figsize=(w, h), dpi=170)
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return fig, ax


def _salvar(fig, nome):
    fig.savefig(IMG / nome, bbox_inches="tight", pad_inches=0.05, facecolor="white")
    plt.close(fig)


def diagrama_compilador():
    fig, ax = _figura(10, 2.6)
    passos = [("arquivo .agt\n(texto)", CINZA), ("Léxico\nlexer.py", AZUL), ("Sintático\nparser.py", AZUL),
              ("Semântico\nsemantica.py", AZUL), ("Interpretador\ninterpretador.py", VERDE)]
    xs = [1.0, 3.0, 5.0, 7.0, 9.0]
    for (t, c), x in zip(passos, xs):
        _caixa(ax, x, 1.6, 1.6, 0.9, t, c, 9.5)
    rot = ["caracteres", "tokens", "AST", "AST conferida"]
    for i in range(4):
        _seta(ax, (xs[i] + 0.8, 1.6), (xs[i + 1] - 0.8, 1.6), rot[i])
    for x, t in [(3.0, "erros léxicos"), (5.0, "erros sintáticos"), (7.0, "erros e avisos\nsemânticos")]:
        ax.text(x, 0.55, t, ha="center", fontsize=8, color="#a33")
        _seta(ax, (x, 1.13), (x, 0.82), cor="#c66")
    ax.text(5.0, 2.45, "compilação (antes do jogo rodar)", ha="center", fontsize=9, color=AZUL2)
    ax.text(9.0, 2.45, "execução (todo quadro)", ha="center", fontsize=9, color="#2c7a43")
    _salvar(fig, "compilador.png")


def diagrama_ciclo():
    fig, ax = _figura(9, 4.6)
    _caixa(ax, 1.5, 3.7, 2.4, 0.8, "Percepções do jogo\n(scripts / componentes)", LARANJA, 9)
    _caixa(ax, 4.5, 3.7, 2.2, 0.8, "Base de crenças\nvida(3), perto(jogador)", AZUL, 9)
    _caixa(ax, 7.5, 3.7, 2.2, 0.8, "Fila de eventos\n+perto(jogador)  -vivo", AZUL, 9)
    _caixa(ax, 7.5, 1.9, 2.4, 0.9, "Seleção do plano\n1º relevante cujo\ncontexto vale", ROXO, 9)
    _caixa(ax, 4.5, 1.9, 2.2, 0.9, "Execução do corpo\n(ou intenção)", VERDE, 9)
    _caixa(ax, 1.5, 1.9, 2.4, 0.9, "Ações na engine\nmover, atirar,\npegar_casquinha", LARANJA, 9)
    _seta(ax, (2.7, 3.7), (3.4, 3.7), "só mudanças")
    _seta(ax, (5.6, 3.7), (6.4, 3.7), "+b / -b")
    _seta(ax, (7.5, 3.3), (7.5, 2.35))
    _seta(ax, (6.3, 1.9), (5.6, 1.9), "unificação")
    _seta(ax, (3.4, 1.9), (2.7, 1.9))
    _seta(ax, (4.5, 2.35), (4.5, 3.3), "+b, -b, -+b, !g")
    _seta(ax, (1.5, 1.45), (1.5, 0.75))
    ax.text(1.5, 0.5, "o mundo muda e gera novas percepções", ha="center", fontsize=8.5, color="#555c6b")
    _seta(ax, (2.4, 0.55), (2.6, 3.3), curva=0.35, cor="#b9a26a")
    _salvar(fig, "ciclo.png")


def diagrama_quadro():
    fig, ax = _figura(10, 2.3)
    passos = [("1. Entrada\nteclado e mouse", CINZA), ("2. atualizar()\nscripts geram\npercepções", LARANJA),
              ("3. Física\nmovimento e\ncolisões", CINZA), ("4. atualizar_tardio()\nServicoAgentes:\nagentes pensam", VERDE),
              ("5. Desenhar\nOpenGL", CINZA)]
    xs = [1.0, 3.0, 5.0, 7.0, 9.0]
    for (t, c), x in zip(passos, xs):
        _caixa(ax, x, 1.2, 1.7, 1.15, t, c, 8.8)
    for i in range(4):
        _seta(ax, (xs[i] + 0.85, 1.2), (xs[i + 1] - 0.85, 1.2))
    ax.text(5, 2.1, "um quadro da engine (~60 por segundo)", ha="center", fontsize=9, color=AZUL2)
    _salvar(fig, "quadro.png")


def diagrama_intencao():
    fig, ax = _figura(10, 3.6)
    ax.text(2.0, 3.35, "pilha da intenção", ha="center", fontsize=9.5, color=AZUL2)
    _caixa(ax, 2.0, 0.8, 3.2, 0.8, "+!produzir <- perguntar_pedido;\n!montar ▸ entregar; !produzir.", AZUL, 8.6)
    _caixa(ax, 2.0, 1.75, 3.2, 0.8, "+!montar <- pegar_casquinha ▸\nadicionar_sorvete(S).", VERDE, 8.6)
    ax.text(2.0, 2.55, "▸ = onde a intenção parou", ha="center", fontsize=8, color="#555c6b")
    _caixa(ax, 6.0, 1.75, 2.6, 0.8, "pegar_casquinha devolve\nPENDENTE: a intenção pausa", LARANJA, 8.6)
    _caixa(ax, 8.8, 1.75, 2.0, 0.8, "robô anda e pega\n(vários quadros)", CINZA, 8.6)
    _seta(ax, (3.6, 1.75), (4.7, 1.75))
    _seta(ax, (7.3, 1.75), (7.8, 1.75))
    _caixa(ax, 6.0, 0.55, 2.6, 0.7, "concluir(True): continua\nconcluir(False): falha", ROXO, 8.6)
    _seta(ax, (8.8, 1.35), (7.3, 0.6), curva=-0.2)
    _caixa(ax, 6.0, 3.0, 4.6, 0.6, "falha → procura -!montar (depois -!produzir) na pilha", "#f9dede", 8.6)
    _seta(ax, (6.0, 0.9), (6.0, 1.35), cor="#c66")
    _salvar(fig, "intencao.png")


def diagrama_jason():
    fig, ax = _figura(10, 4.4)
    ax.text(2.5, 4.15, "Jason (original)", ha="center", fontsize=11, fontweight="bold", color="#7a3b00")
    ax.text(7.5, 4.15, "AgentDSL (este trabalho)", ha="center", fontsize=11, fontweight="bold", color=AZUL2)
    esq = [("projeto .mas2j + agentes .asl", CINZA), ("parser gerado (JavaCC)\n→ objetos Java", LARANJA),
           ("interpretador AgentSpeak em Java\n(ciclo de raciocínio por agente)", LARANJA),
           ("Máquina Virtual Java (JVM)\nthreads, uma por agente ou pool", "#f6d7b0"),
           ("ambiente: classe Java (Environment)\nexecuteAction / addPercept", CINZA)]
    dir_ = [("cena + modelos/agentes .agt", CINZA), ("lexer e parser à mão (Python)\n→ AST", AZUL),
            ("análise semântica + interpretador\n(ciclo de raciocínio por agente)", AZUL),
            ("CPython dentro do laço da engine\num ciclo por quadro, sem threads", "#c5d8f7"),
            ("ambiente = a cena da engine\n@acao_dsl / percepcao_dsl", CINZA)]
    ys = [3.55, 2.85, 2.15, 1.4, 0.6]
    for (t, c), y in zip(esq, ys):
        _caixa(ax, 2.5, y, 4.2, 0.6, t, c, 8.4)
    for (t, c), y in zip(dir_, ys):
        _caixa(ax, 7.5, y, 4.2, 0.6, t, c, 8.4)
    for i in range(3):
        _seta(ax, (2.5, ys[i] - 0.3), (2.5, ys[i + 1] + 0.3))
        _seta(ax, (7.5, ys[i] - 0.3), (7.5, ys[i + 1] + 0.3))
    _seta(ax, (2.5, 1.1), (2.5, 0.9))
    _seta(ax, (7.5, 1.1), (7.5, 0.9))
    _salvar(fig, "jason.png")


# =============================================================================
# Exemplos produzidos pelo compilador
# =============================================================================
EXEMPLO = """modelo guarda sprite "guarda.png" camada 2 {
    vida(3).
    +perto(jogador) : vida(V) & V > 1 <- perseguir(jogador, 120).
    +perto(jogador) : vida(1) <- fugir(jogador, 90).
    +atingido(D) : vida(V) <- -+vida(V - D).
    +vida(V) : V <= 0 <- morrer.
}"""


def saida_tokens(fonte, linha=3, maximo=16):
    toks, _ = tokenizar(fonte)
    sel = [t for t in toks if t.pos.linha == linha][:maximo]
    return "\n".join(f"{str(t.pos):>6}  {t.tipo:<13} {t.lexema}" for t in sel)


def saida_ast(fonte):
    prog, _ = analisar(fonte)
    return A.imprimir_arvore(prog)


def saida_erros():
    caminho = RAIZ / "exemplos" / "invalidos" / "erro_semantico.agt"
    fonte = caminho.read_text(encoding="utf-8")
    prog, _ = analisar(fonte)
    diags = AnalisadorSemantico(ACOES_ENGINE, {}, alvos=("jogador",)).analisar(prog)
    return fonte, "\n".join(d.formatar(fonte, "erro_semantico.agt") for d in diags[:5])


def saida_ply():
    from agentdsl import parser_ply as Q
    fonte = "agente a { +g : x(N) & N > 2 <- mover(N, 0). }"
    toks, _ = Q.tokenizar(fonte)
    p, _ = Q.criar_parser()
    return fonte, toks, len(p.action), len(p.productions)


# =============================================================================
# Texto
# =============================================================================
CSS = """
* { font-family: sans-serif; }
body { font-size: 10.4pt; line-height: 1.45; color: #1d2230; }
h1 { font-size: 18pt; color: #1b3a73; margin: 18pt 0 6pt 0; border-bottom: 1.5pt solid #1b3a73; }
h2 { font-size: 13pt; color: #24508f; margin: 12pt 0 4pt 0; }
h3 { font-size: 11pt; color: #2d3d5c; margin: 8pt 0 3pt 0; }
p { margin: 3pt 0 6pt 0; text-align: justify; }
li { margin: 2pt 0; }
code { font-family: monospace; font-size: 9pt; color: #7a1f5c; }
pre { font-family: monospace; font-size: 7.8pt; background-color: #f2f4f8; border: 0.6pt solid #c9d0de;
      padding: 6pt; margin: 4pt 0 8pt 0; line-height: 1.28; }
table { border-collapse: collapse; margin: 5pt 0 9pt 0; width: 100%; }
td, th { border: 0.6pt solid #b9c2d3; padding: 3pt 5pt; font-size: 9pt; vertical-align: top; }
th { color: #1b3a73; text-align: left; border-bottom: 1.2pt solid #1b3a73; }
.caixa { background-color: #eef4ff; border: 0.8pt solid #9db7e3; padding: 7pt 9pt; margin: 7pt 0 9pt 0; }
.ideia { background-color: #effaf2; border: 0.8pt solid #93cfa6; padding: 7pt 9pt; margin: 7pt 0 9pt 0; }
.atencao { background-color: #fff5e3; border: 0.8pt solid #e8c483; padding: 7pt 9pt; margin: 7pt 0 9pt 0; }
.leg { font-size: 8.6pt; color: #555c6b; text-align: center; margin: 1pt 0 9pt 0; }
"""


def pre(texto):
    return "<pre>" + html.escape(texto.strip("\n")) + "</pre>"


def fig(arq, largura, legenda=""):
    return (f'<p style="text-align:center"><img src="{arq}" width="{largura}"/></p>'
            + (f'<p class="leg">{legenda}</p>' if legenda else ""))


def tabela(cab, linhas):
    h = "<table><tr>" + "".join(f"<th>{c}</th>" for c in cab) + "</tr>"
    for ln in linhas:
        h += "<tr>" + "".join(f"<td>{c}</td>" for c in ln) + "</tr>"
    return h + "</table>"


def montar_html():
    fonte_erro, erros = saida_erros()
    fonte_ply, toks_ply, estados, regras = saida_ply()
    robo_py = """def _registrar(nome, *tipos, descricao=""):
    def acao(corpo, agente, *args):
        r = _robo(corpo)
        espera = agente.esperar_acao()      # a intenção vai esperar
        r.comecar(nome, list(args), espera) # o robô anda, trabalha... e chama espera.concluir(ok)
        return PENDENTE
    acao_dsl(nome, *tipos, descricao=descricao)(acao)

_registrar("pegar_casquinha", descricao="pega uma casquinha no armazém")
_registrar("adicionar_sorvete", "atomo", descricao="máquina: creme, chocolate ou misto")"""
    script_py = """from engine2d.projeto import acao_dsl, percepcao_dsl, alvo_dsl

percepcao_dsl("perto", "atomo")          # crença que o jogo põe e tira
alvo_dsl("jogador")                       # átomo que pode ser usado como alvo

@acao_dsl("atirar", "num", descricao="atira na direção (graus)")
def atirar(corpo, agente, angulo):        # corpo = ComportamentoAgente do objeto
    corpo.cena.instanciar("bala", corpo.transform.x, corpo.transform.y, angulo)

class Sensor(Script):                     # gera as percepções a cada quadro
    def atualizar(self, dt):
        perto = distancia(self.gameobject, jogador) < 200
        self.obter(ComportamentoAgente).perceber({("perto", (Simbolo("jogador"),))} if perto else set())"""

    H = []
    a = H.append
    a(f"""
<p style="text-align:center;font-size:9pt;color:#666">Trabalho de Computação Gráfica + Compiladores · Engenharia de Computação · FHO</p>
<p style="text-align:center;font-size:26pt;color:#1b3a73;font-weight:bold;margin-top:12pt">AgentDSL explicada</p>
<p style="text-align:center;font-size:13.5pt;color:#24508f">a linguagem de agentes da Engine2D: como ela é, como é compilada,
como roda dentro da engine e em que ela difere do Jason original</p>
{fig("sorveteria.png", 360, "Fábrica de Sorvete v2: o jogador programa os robôs em AgentDSL e eles executam na engine.")}
<div class="caixa"><b>Resumo em uma frase.</b> A AgentDSL é uma linguagem pequena, inspirada no AgentSpeak (a linguagem
do Jason), em que cada personagem do jogo é um <b>agente</b> com <b>crenças</b> (o que ele sabe), que reage a
<b>eventos</b> (mudanças nas crenças) escolhendo <b>planos</b> (o que fazer). Um compilador escrito à mão em Python
confere o programa e um interpretador o executa dentro do laço da engine, um ciclo por quadro.</div>
<h2>Sumário</h2>
<ol>
<li>Por que uma DSL de agentes</li><li>A linguagem, passo a passo</li><li>O compilador: léxico, sintático e semântico</li>
<li>O interpretador: o ciclo de raciocínio</li><li>Modo com intenções (ações que levam tempo)</li>
<li>Como a DSL funciona dentro da engine</li><li>Exemplo completo: a Fábrica de Sorvete (com comunicação e o painel Mentes)</li>
<li>Diferenças para o Jason original (Java, JVM)</li><li>Segunda versão do front-end com PLY</li>
<li>Testes e números</li><li>Mapa dos arquivos</li>
</ol>
""")

    # 1 ---------------------------------------------------------------------
    a("""<h1>1. Por que uma DSL de agentes</h1>
<p>Num jogo, o comportamento de inimigos e personagens costuma ser escrito em Python (ou C#, C++) com muitos
<code>if</code> espalhados pelo método que roda a cada quadro. Funciona, mas mistura três coisas: o que o personagem
<i>sabe</i>, o que ele <i>quer</i> e <i>como</i> ele age. A AgentDSL separa isso:</p>
<ul>
<li><b>crenças</b>: fatos que o agente acredita, como <code>vida(3)</code> ou <code>perto(jogador)</code>;</li>
<li><b>eventos</b>: quando uma crença entra (<code>+perto(jogador)</code>) ou sai (<code>-perto(jogador)</code>), ou quando surge um objetivo (<code>+!produzir</code>);</li>
<li><b>planos</b>: "quando acontecer o evento E, se o contexto C for verdade, faça as ações A".</li>
</ul>
<p>Esse modelo vem da arquitetura <b>BDI</b> (Belief-Desire-Intention: crença, desejo, intenção) e da linguagem
<b>AgentSpeak(L)</b>, de Anand Rao (1996), cuja implementação mais conhecida é o <b>Jason</b>, em Java. A AgentDSL
pega o núcleo dessa ideia, escreve com palavras em português e liga diretamente à engine de jogos.</p>
<p>Formalmente, um plano é uma tripla <b>P = (E, C, A)</b>: evento disparador, contexto (uma conjunção de condições) e
corpo (uma sequência de ações). Um agente é <b>(I, S, B)</b>: identificador, sprite e base de crenças, mais seus planos.</p>
""")
    a(fig("compilador.png", 470, "Do texto do arquivo .agt até a execução: três fases de análise e o interpretador."))

    # 2 ---------------------------------------------------------------------
    a(f"""<h1>2. A linguagem, passo a passo</h1>
<h2>2.1 Um programa pequeno</h2>
{pre(EXEMPLO)}
<p>Lendo linha a linha: <code>modelo guarda</code> declara um <b>tipo</b> de agente (cada guarda criado no jogo será
uma instância com crenças próprias). <code>vida(3).</code> é uma <b>crença inicial</b>. Os quatro planos dizem:</p>
<ul>
<li>quando o jogador chega perto e a vida é maior que 1, persiga-o;</li>
<li>quando o jogador chega perto e a vida é 1, fuja;</li>
<li>quando for atingido com dano D, troque a crença de vida por <code>V - D</code> (<code>-+</code> = substituir);</li>
<li>quando a vida mudar para um valor menor ou igual a zero, morra.</li>
</ul>
<h2>2.2 Elementos</h2>
{tabela(["Elemento", "Escrita", "Significado"], [
        ["Agente único", "<code>agente diretor { ... }</code>", "existe uma vez, criado quando o jogo começa"],
        ["Modelo", "<code>modelo zumbi { ... }</code>", "um tipo: o jogo cria quantas instâncias quiser (<code>invocar(zumbi, 3)</code>)"],
        ["Herança", "<code>modelo chefe : zumbi { ... }</code>", "o filho herda crenças e planos; os planos do filho são testados primeiro"],
        ["Sprite", "<code>sprite \"z.png\" em (10, 20) camada 2</code>", "imagem do agente na engine"],
        ["Crença", "<code>vida(3).</code>", "fato inicial (sem variáveis)"],
        ["Plano", "<code>+evento : contexto &lt;- acao1; acao2.</code>", "reação a um evento"],
        ["Evento", "<code>+b</code>, <code>-b</code>, <code>+!g</code>, <code>-!g</code>", "crença entrou / saiu; novo objetivo / objetivo falhou"],
        ["Contexto", "<code>vida(V) &amp; V &gt; 1 &amp; nao ferido</code>", "conjunção (<code>&amp;</code>); <code>nao</code> = negação por falha"],
        ["Ação de crença", "<code>+b</code>, <code>-b</code>, <code>-+b</code>", "adiciona, remove, substitui (gera novos eventos)"],
        ["Objetivo", "<code>!produzir</code>", "persegue um objetivo: dispara <code>+!produzir</code>"],
        ["Ação externa", "<code>mover(10, 0)</code>, <code>atirar(90)</code>", "executada pela engine ou pelo jogo"],
        ["Variável", "<code>V</code>, <code>X</code>, <code>_Ignorado</code>", "começa com maiúscula; ligada por unificação"],
        ["Expressão", "<code>(V - D) * 2 % 3</code>", "aritmética com precedência usual"],
        ["Comentário", "<code>// linha</code>  <code>/* bloco */</code>", ""],
    ])}
<h2>2.3 Unificação e variáveis</h2>
<p>Quando o evento <code>+atingido(2)</code> acontece, o plano <code>+atingido(D) : vida(V) &lt;- -+vida(V - D).</code> é
<b>relevante</b> (mesmo nome e aridade). A <b>unificação</b> liga <code>D = 2</code>. Depois o contexto
<code>vida(V)</code> é procurado na base de crenças: se existe <code>vida(3)</code>, liga <code>V = 3</code>.
O corpo então calcula <code>3 - 2</code> e substitui a crença: sai <code>vida(3)</code> (evento <code>-vida(3)</code>)
e entra <code>vida(1)</code> (evento <code>+vida(1)</code>).</p>
<h2>2.4 Objetivos</h2>
<p>Além de reagir, o agente pode <b>perseguir objetivos</b>. Este trecho, da Fábrica de Sorvete, repete para sempre e
trata a falha de uma etapa:</p>
{pre('''+!produzir <- perguntar_pedido; !montar; !cobrir; entregar; !produzir.
-!produzir <- jogar_fora; !produzir.
+!montar : pedido_sabor(S) <- pegar_casquinha; adicionar_sorvete(S).
-!montar <- jogar_fora; !montar.
+!cobrir : pedido_cobertura(C) <- adicionar_cobertura(C).
+!cobrir : nao pedido_cobertura(_) <- verdadeiro.''')}
<p>Se <code>pegar_casquinha</code> falha (a casquinha quebrou), o objetivo <code>montar</code> falha e o plano
<code>-!montar</code> roda no lugar dele; quando ele termina, o robô continua de onde estava (<code>!cobrir</code>,
depois <code>entregar</code>). <code>verdadeiro</code> como corpo é um plano que não faz nada.</p>
<h2>2.5 Comunicação entre agentes</h2>
<p>Um agente pode mexer direto na mente de outro, sem passar pelo mundo. São três ações da própria linguagem
(palavras reservadas), equivalentes aos atos de fala <i>tell</i>, <i>untell</i>, <i>achieve</i> e <i>askAll</i> do Jason:</p>
<table><tr><th>Ação</th><th>O que acontece no destino</th></tr>
<tr><td><code>contar(robo2, pronto)</code></td><td>passa a acreditar em <code>pronto</code>: evento <code>+pronto</code></td></tr>
<tr><td><code>desmentir(robo2, pronto)</code></td><td>deixa de acreditar: evento <code>-pronto</code></td></tr>
<tr><td><code>pedir(robo2, limpar_maquina)</code></td><td>ganha o objetivo: evento <code>+!limpar_maquina</code></td></tr>
<tr><td><code>consultar(robo2, anotado(_N))</code></td><td>responde: conta de volta cada <code>anotado(...)</code> em que acredita (fatos e regras)</td></tr></table>
<p>O destino é o nome de um agente (ou instância), uma variável ligada no contexto, ou <code>todos</code>. Cada crença
recebida guarda quem a contou, como a anotação <code>source</code> do Jason. Gramática:
<code>acao = ato "(" destino "," literal ")"</code>, com <code>ato = contar | desmentir | pedir | consultar</code> e
<code>destino = IDENT | VAR</code>; a decisão continua LL(1), porque cada ato começa com a sua palavra reservada.</p>
{pre('''// atendente: anota a comanda e passa o pedido para a mente do sorveteiro
+!atender <- perguntar_pedido; !passar; !atender.
+!passar : anotou(N, S, C) <- contar(robo2, pedido(N, S, C)).

// sorveteiro: o pedido aparece como crença dele, com origem robo1
+pedido(N, S, C) <- -pedido(N, S, C); !fazer(N, S, C).''')}
<p>A análise semântica confere a comunicação: o destino em variável precisa estar ligado; um destino que não é
agente gera aviso com sugestão de nome; <code>pedir</code> exige que algum agente tenha o plano <code>+!g</code>; e uma
crença enviada com <code>contar</code> conta como fonte de eventos <code>+b</code> em todos os agentes (assim
<code>+pedido(N, S, C)</code> no sorveteiro não gera o aviso "evento que nunca será gerado").</p>
<h2>2.6 Mais BDI: regras, fonte, manutenção e desistência</h2>
<p>Cinco construções aproximam a AgentDSL do modelo BDI do Jason. Todas aparecem nas últimas fases da Fábrica de
Sorvete:</p>
<table><tr><th>Construção</th><th>O que faz</th></tr>
<tr><td><code>disponivel(R) :- sorveteiro(R) &amp; nao ocupado(R).</code></td><td><b>regra</b>: a crença é deduzida
sempre que as condições valem (encadeamento para trás, como em Prolog); não gera eventos</td></tr>
<tr><td><code>pedido(N)[fonte(F)]</code></td><td><b>fonte</b> da crença: <code>percepcao</code>, <code>eu</code> ou o agente
que contou; vale no contexto e no gatilho (<code>-pedido(N)[fonte(robo1)]</code> só reage ao desmentido do robo1)</td></tr>
<tr><td><code>consultar(todos, anotado(_N))</code></td><td><b>pergunta</b>: as variáveis livres são o que se quer saber</td></tr>
<tr><td><code>+!fazer(N) enquanto esperando(N) &lt;- ...</code></td><td><b>condição de manutenção</b>: se deixa de valer
no meio do plano, a ação em andamento é cancelada e o objetivo falha (vale o <code>-!fazer</code>)</td></tr>
<tr><td><code>desistir(fazer(N))</code></td><td>larga, sem falha, as intenções que estão perseguindo
<code>fazer(N)</code> (como <code>.drop_intention</code> do Jason)</td></tr></table>
<p>Juntas elas fazem a <b>revisão de crenças</b> da fase 10: o cliente muda de ideia, o atendente
<code>desmentir</code> o pedido velho e <code>contar</code> o novo; o sorveteiro larga o sorvete velho e começa o novo:</p>
{pre('''// sorveteiro
+pedido(N, _S, _K, _T) <- !fazer(N).
-pedido(N, _S, _K, _T)[fonte(robo1)] <- desistir(fazer(N)).
+!fazer(N) enquanto esperando(N) <- jogar_fora; pegar_casquinha; !sorvete(N); !caldar(N);
    !cobrir(N); entregar_para(N).
-!fazer(N) : esperando(N) & pedido(N, _S, _K, _T) <- !fazer(N).
-!fazer(N) <- jogar_fora.''')}
<p>Na análise semântica: toda variável da cabeça de uma regra precisa aparecer nas condições; um plano
<code>+b</code> para uma crença só deduzida gera aviso (regras não geram eventos); a fonte precisa ser <code>eu</code>,
<code>percepcao</code>, um agente ou uma variável; <code>desistir(g)</code> exige um plano <code>+!g</code>.
A gramática continua LL(1): <code>:-</code> e <code>[</code> são tokens novos, e <code>enquanto</code>,
<code>desistir</code> e <code>consultar</code> são palavras reservadas.</p>
""")

    # 3 ---------------------------------------------------------------------
    a(f"""<h1>3. O compilador</h1>
<p>O compilador tem as três fases clássicas de análise. Ele não gera código de máquina: o produto final é uma
<b>árvore sintática abstrata (AST) conferida</b>, que o interpretador executa. Todas as fases guardam a
<b>posição linha:coluna</b> de cada coisa, para que o erro apareça no lugar certo no editor.</p>
<h2>3.1 Análise léxica (<code>agentdsl/lexer.py</code>)</h2>
<p>O lexer lê caractere por caractere e agrupa em <b>tokens</b>. É um autômato finito escrito à mão: o primeiro
caractere decide o estado (minúscula: identificador; maiúscula: variável; dígito: número; aspas: texto) e o lexema
cresce enquanto o próximo caractere for válido (<b>maior lexema</b>: <code>&lt;-</code> é um token só, não
<code>&lt;</code> seguido de <code>-</code>). Palavras reservadas: <code>agente modelo sprite em camada nao verdadeiro</code>.
Tokens da linha 3 do exemplo:</p>
{pre(saida_tokens(EXEMPLO))}
<p>Erros léxicos (caractere inválido, texto sem fechar, número malformado como <code>3abc</code>) são registrados e a
análise continua, para mostrar vários erros de uma vez.</p>
<h2>3.2 Análise sintática (<code>agentdsl/parser.py</code>)</h2>
<p>A gramática é <b>LL(1)</b>: o parser decide cada regra olhando só o próximo token. Ele é <b>descendente
recursivo</b>: cada não terminal da gramática virou um método Python. Gramática (EBNF, completa em GRAMATICA.md):</p>
{pre('''programa  = { agente } ;
agente    = ( "agente" | "modelo" ) IDENT [ ":" IDENT ] [ decl_sprite ] "{" { crenca | plano } "}" ;
crenca    = literal "." ;
plano     = ( "+" | "-" ) [ "!" ] literal [ ":" contexto ] "<-" corpo "." ;
contexto  = condicao { "&" condicao } ;
condicao  = "verdadeiro" | "nao" literal | literal | arg op_rel arg ;
corpo     = acao { ";" acao } ;
acao      = ( "+" | "-" | "-+" ) literal | "!" literal | IDENT [ "(" [ args ] ")" ] ;
literal   = IDENT [ "(" [ args ] ")" ] ;
arg       = TEXTO | expr ;
expr      = termo { ( "+" | "-" ) termo } ;
termo     = fator { ( "*" | "/" | "%" ) fator } ;
fator     = NUM | VAR | IDENT | "(" expr ")" | "-" fator ;''')}
<p>A precedência dos operadores sai da própria forma da gramática (<code>expr</code> → <code>termo</code> →
<code>fator</code>). Em caso de erro, o parser entra em <b>modo pânico</b>: descarta tokens até um ponto de
sincronização (<code>.</code>, <code>}}</code> ou <code>agente</code>) e continua. AST do exemplo:</p>
{pre(saida_ast(EXEMPLO))}
<h2>3.3 Análise semântica (<code>agentdsl/semantica.py</code>)</h2>
<p>Um programa pode estar com a sintaxe certa e mesmo assim não fazer sentido. A análise semântica percorre a AST com
uma <b>tabela de símbolos</b> (agentes, crenças com seus tipos, variáveis de cada plano) e confere:</p>
<ul>
<li>nomes de agentes únicos e herança de um pai que existe (o que impede herança cíclica);</li>
<li>crença inicial sem variáveis; variável usada só depois de ser <b>ligada</b> no evento ou num literal positivo do contexto;</li>
<li>ação externa que existe no catálogo da engine ou do jogo, com o número e os <b>tipos</b> certos de argumentos (<code>num</code>, <code>atomo</code>, <code>texto</code>, <code>modelo</code>, <code>crenca</code>);</li>
<li>tipos inferidos das crenças e das variáveis; aritmética e <code>&lt; &gt;</code> só com números; divisão por zero constante;</li>
<li>todo <code>!g</code> tem um plano <code>+!g</code>;</li>
<li>avisos: evento que nunca será gerado, alvo que não existe, variável usada uma vez só.</li>
</ul>
<p>Saída real para o arquivo <code>exemplos/invalidos/erro_semantico.agt</code> (as cinco primeiras mensagens):</p>
{pre(erros)}
<p>O catálogo de ações não é fixo: cada jogo registra as suas com a assinatura (seção 6), e a análise semântica
passa a conferir essas ações também. Assim o jogador da Fábrica de Sorvete recebe "ação desconhecida
'pegar_casquina' (quis dizer 'pegar_casquinha'?)" antes do robô se mexer.</p>
""")

    # 4 ---------------------------------------------------------------------
    a(f"""<h1>4. O interpretador: o ciclo de raciocínio</h1>
<p>O interpretador (<code>agentdsl/interpretador.py</code>) percorre a AST diretamente (é um interpretador de
árvore). Cada agente tem uma <b>base de crenças</b> (um conjunto de tuplas <code>(nome, argumentos)</code>), uma
<b>fila de eventos</b> e um índice dos seus planos por evento. A cada passo:</p>
<ol>
<li>uma alteração na base de crenças que realmente muda algo gera um evento (<code>+b</code> ou <code>-b</code>); adicionar uma crença que já existe não gera nada;</li>
<li>o evento entra na fila do agente (FIFO);</li>
<li>pega-se o evento da frente e os planos <b>relevantes</b>: mesmo tipo, nome e aridade, com gatilho que unifica;</li>
<li>o primeiro deles, na <b>ordem do código</b>, cujo contexto é satisfeito é o plano <b>aplicável</b>;</li>
<li>o corpo é executado: ações de crença geram novos eventos, <code>!g</code> gera <code>+!g</code>, ações externas vão para o ambiente (a engine).</li>
</ol>
{fig("ciclo.png", 400, "O ciclo: percepções viram crenças, mudanças viram eventos, eventos escolhem planos, planos agem no mundo.")}
<h3>Detalhes que importam</h3>
<ul>
<li><b>Contexto como busca</b>: o contexto é resolvido como em Prolog, com um gerador que tenta cada crença que unifica e volta atrás (<i>backtracking</i>) se uma condição seguinte falhar.</li>
<li><b>Negação por falha</b>: <code>nao perto(X)</code> é verdade se nenhuma crença unifica.</li>
<li><b>Limite por quadro</b>: cada agente processa no máximo 64 eventos por ciclo. Um laço infinito de eventos não trava o jogo, só se espalha por vários quadros.</li>
<li><b>Erro em tempo de execução</b> (por exemplo, divisão por zero com variáveis) vai para o log e interrompe só aquele plano.</li>
<li><b>Crenças iniciais</b> geram eventos <code>+b</code> ao iniciar, como no Jason.</li>
</ul>
""")

    # 5 ---------------------------------------------------------------------
    a(f"""<h1>5. Modo com intenções (ações que levam tempo)</h1>
<p>No modo simples, o corpo de um plano é executado inteiro no mesmo passo. Isso serve para inimigos que reagem
(mudam a velocidade, atiram). Mas um robô que precisa <b>andar até o armazém</b> antes de pegar a casquinha precisa
<b>esperar</b> a ação acabar para seguir para a próxima. Para isso existe o modo com intenções
(<code>ServicoAgentes.intencoes = True</code>), mais próximo do Jason:</p>
<ul>
<li>cada plano escolhido vira uma <b>intenção</b>: uma pilha de quadros, cada um com as ações do plano e quanto já foi feito;</li>
<li>uma ação externa pode devolver <code>PENDENTE</code>: a intenção pausa até o jogo chamar <code>espera.concluir(ok)</code>;</li>
<li><code>!g</code> no meio do plano <b>empilha</b> o plano de g; o que vem depois espera g terminar;</li>
<li><code>!g</code> no fim do plano é uma <b>chamada de cauda</b>: o quadro atual sai antes, então repetir para sempre não faz a pilha crescer;</li>
<li>se uma ação falha (<code>concluir(False)</code> ou a ação devolve <code>False</code>), a falha <b>sobe pela pilha</b> até achar um plano <code>-!g</code> aplicável; ele roda no lugar de g e depois a intenção continua após <code>!g</code>. Se nenhum trata, a intenção é descartada;</li>
<li><b>intercalação</b>: o agente tem várias intenções (no máximo 40). A intenção "da vez" executa normalmente; as
outras avançam só ações mentais (mudar crenças, comunicação, <code>desistir</code>, <code>imprimir</code>). Uma ação
externa ou um subobjetivo espera a vez. Assim um recado é tratado na hora, mesmo com o corpo ocupado;</li>
<li><b>manutenção</b>: no começo de cada ciclo, as condições <code>enquanto</code> dos planos em andamento são conferidas;
a que deixou de valer cancela a ação pendente e faz o objetivo falhar.</li>
</ul>
{fig("intencao.png", 470, "A intenção do robô: a pilha guarda onde cada plano parou; PENDENTE pausa; falha procura um -!g.")}
<p>Do lado do jogo, uma ação que demora fica assim (trecho de <code>ProjetoSorveteria/Assets/Scripts/Robo.py</code>):</p>
{pre(robo_py)}
""")

    # 6 ---------------------------------------------------------------------
    a(f"""<h1>6. Como a DSL funciona dentro da engine</h1>
<p>A engine não sabe o que é crença ou plano, e a DSL não sabe o que é OpenGL. A ponte entre as duas são dois
componentes (<code>agentdsl/componente.py</code>), colocados nos objetos da cena pelo editor visual:</p>
{tabela(["Componente", "Onde fica", "O que faz"], [
        ["<b>ServicoAgentes</b>", "um objeto por cena", "compila o .agt (campo <code>arquivo</code>), guarda o <code>SistemaAgentes</code>, roda o ciclo de todos os agentes em <code>atualizar_tardio</code>, cuida de temporizadores e de <code>invocar</code>; também recompila com o jogo rodando"],
        ["<b>ComportamentoAgente</b>", "cada objeto controlado", "liga o GameObject a um agente (campo <code>modelo</code> ou <code>agente</code>); executa as ações genéricas (<code>mover</code>, <code>perseguir</code>, <code>cor</code>, <code>morrer</code>...) e recebe as percepções"],
    ])}
<h2>6.1 Onde os agentes pensam dentro do quadro</h2>
{fig("quadro.png", 470, "Os scripts geram as percepções em atualizar(); os agentes reagem depois, em atualizar_tardio().")}
<p>A ordem importa: primeiro os scripts do jogo olham o mundo e atualizam as percepções; depois a física; só então o
<code>ServicoAgentes</code> roda <code>sis.passo()</code>. Assim, num mesmo quadro, o agente reage ao estado mais novo.</p>
<h2>6.2 Percepções: do jogo para as crenças</h2>
<ul>
<li><code>perceber(conjunto)</code>: o script informa as percepções atuais; o componente compara com as anteriores e <b>só as diferenças</b> viram eventos. Se o jogador continua perto, não há um novo <code>+perto</code> a cada quadro.</li>
<li><code>pulsar(nome, args)</code>: crença instantânea (como <code>atingido(2)</code>): entra neste quadro e sai no seguinte.</li>
<li><code>temporizador(1.5, pronta)</code>: depois de 1,5 s a crença <code>pronta</code> é adicionada.</li>
</ul>
<h2>6.3 Ações: das intenções para o jogo</h2>
<p>As ações genéricas (mover, girar, perseguir, fugir, trocar_imagem, invocar, morrer, imprimir...) já existem em
qualquer jogo. Cada jogo acrescenta as suas com decoradores, e a análise semântica passa a conhecê-las:</p>
{pre(script_py)}
<h2>6.4 No editor e na linha de comando</h2>
<ul>
<li>No editor visual, um .agt selecionado tem o botão <b>Verificar</b>, que roda as três fases e mostra os erros no Console.</li>
<li>Nos jogos com código (Fábrica de Sorvete), o erro aparece na janela e na linha certas, e há autocompletar com as ações e percepções do jogo.</li>
<li>Com o jogo rodando, <code>recompilar(fonte)</code> troca o programa de todos os agentes sem reiniciar a cena.</li>
<li>Linha de comando: <code>python -m agentdsl tokens | ast | simbolos | verificar | executar | jogo arquivo.agt</code>.</li>
</ul>
""")
    a(fig("verificar_agt.png", 430, "Verificar um .agt no editor: as três fases rodam e o resultado vai para o Console."))

    # 7 ---------------------------------------------------------------------
    a(f"""<h1>7. Exemplo completo: a Fábrica de Sorvete</h1>
<p>Na Fábrica de Sorvete v2 o jogador não controla os robôs pelo teclado: ele escreve o programa deles. São 13 fases
progressivas, cada uma acrescentando uma ideia; a última tem 4 robôs usando tudo ao mesmo tempo:</p>
<table><tr><th>Fase</th><th>O que ensina</th></tr>
<tr><td>1. O primeiro sorvete</td><td>objetivo e sequência de ações: <code>+!produzir &lt;- a; b; c.</code></td></tr>
<tr><td>2. Sem parar</td><td>um objetivo chamando a si mesmo (repetição por chamada de cauda)</td></tr>
<tr><td>3. Quando dá errado</td><td>falha e <code>-!objetivo</code>; o robô continua depois</td></tr>
<tr><td>4. Cada um pede um sabor</td><td>percepções, contexto e variáveis: <code>pedido_sabor(S)</code></td></tr>
<tr><td>5. Calda e cobertura</td><td>vários planos para o mesmo objetivo, <code>nao</code>, <code>verdadeiro</code></td></tr>
<tr><td>6. Memória</td><td>crenças próprias, <code>-+crença</code>, comparações</td></tr>
<tr><td>7. Dois robôs, uma fila</td><td>mentes separadas: <code>contar(todos, ...)</code> e <code>desmentir(todos, ...)</code> para não perguntar duas vezes ao mesmo cliente</td></tr>
<tr><td>8. Linha de produção</td><td>cargos; <code>contar(robo2, ...)</code> e o plano <code>+crença</code> que reage</td></tr>
<tr><td>9. O cliente foi embora</td><td><code>enquanto</code>: o robô larga o plano quando o mundo muda</td></tr>
<tr><td>10. O cliente mudou de ideia</td><td>revisão de crença: <code>desmentir</code> + <code>contar</code>, <code>[fonte(robo1)]</code> e <code>desistir</code></td></tr>
<tr><td>11. Quem está livre?</td><td>4 robôs; regras: <code>disponivel(R) :- sorveteiro(R) &amp; nao ocupado(R).</code></td></tr>
<tr><td>12. A franquia</td><td><code>consultar(todos, anotado(_N))</code> e o agente gerente que compra robôs</td></tr>
<tr><td>13. A sorveteria completa</td><td>2 atendentes e 2 sorveteiros com tudo: mudanças de ideia, pressa, falhas, regras, fontes</td></tr></table>
<p>O caminho de uma ação, do texto até a tela:</p>
<ol>
<li>o jogador escreve o código e aperta Executar; o jogo monta <code>modelo robo1 {{ ... }}</code> e chama <code>ServicoAgentes.recompilar</code>;</li>
<li>as três fases rodam; se houver erro, ele aparece na janela e na linha do jogador e nada é trocado;</li>
<li>o robô recebe o primeiro objetivo; o interpretador cria uma intenção e chega em <code>pegar_casquinha</code>;</li>
<li>a função Python registrada com <code>@acao_dsl</code> manda o robô andar até o armazém e devolve <code>PENDENTE</code>;</li>
<li>durante vários quadros o robô anda e a animação roda; a intenção fica parada;</li>
<li>ao chegar, o robô pega a casquinha (ou ela quebra) e chama <code>espera.concluir(True)</code> (ou <code>False</code>);</li>
<li>no próximo quadro, a intenção segue para <code>adicionar_sorvete(S)</code> (ou a falha procura <code>-!montar</code>).</li>
</ol>
<h2>7.1 Painel Mentes (F2)</h2>
<p>Em qualquer jogo com agentes, F2 (ou o botão "Mentes" da Fábrica) abre um painel com a mente do agente escolhido,
atualizada a cada quadro. É o equivalente ao <i>Mind Inspector</i> do Jason, só que dentro do jogo:</p>
<p>É uma janela que se arrasta pelo título, muda de tamanho pelo canto e rola com a roda do mouse. Para cada agente:</p>
<ul>
<li><b>CRENÇAS</b>: tudo o que ele acredita agora, separado pela origem: <i>vê</i> (as percepções que o jogo coloca, com uma frase explicando cada uma), <i>guardou</i> (o que o programa fez com +crença) e <i>contaram</i> (as crenças recebidas, agrupadas por quem contou: a fonte);</li>
<li><b>O QUE ELE DEDUZ</b>: as crenças que vêm das regras <code>:-</code>;</li>
<li><b>O QUE ESTÁ FAZENDO</b>: cada intenção, com o evento que a criou, a cadeia de objetivos, a ação de agora, as próximas e as variáveis;</li>
<li><b>ÚLTIMOS PENSAMENTOS</b>: planos escolhidos, falhas, mensagens, desistências e condições <code>enquanto</code> que caíram.</li>
</ul>
<p>Cada seção recolhe e abre com um clique no título (a setinha mostra se está aberta), para esconder o que não interessa naquela hora; a escolha vale para todos os agentes. A aba Todos resume cada agente numa linha.</p>
{fig("mentes.png", 470, "Fase 13: a mente do robo3. Ele sabe quem pediu cada sorvete, ouviu os dois atendentes e tem duas intenções: entregar o pedido 8 e, na vez dele, fazer o 11.")}
<p>O script <code>demo_sorveteria.py</code> joga as 13 fases sozinho (com o painel Mentes aberto nas fases em que os robôs conversam), digitando as soluções, com pausa (espaço) e
velocidade ajustável (+ e -).</p>
""")

    # 8 ---------------------------------------------------------------------
    a(f"""<h1>8. Diferenças para o Jason original</h1>
<h2>8.1 O que é o Jason</h2>
<p>O <b>Jason</b> é o interpretador mais usado da linguagem AgentSpeak, criado por Rafael H. Bordini e Jomi F. Hübner
e descrito no livro <i>Programming Multi-Agent Systems in AgentSpeak using Jason</i> (Bordini, Hübner e Wooldridge,
2007). Ele é escrito em <b>Java</b> e roda na <b>Máquina Virtual Java (JVM)</b>. Um sistema em Jason tem:</p>
<ul>
<li>um arquivo de projeto <code>.mas2j</code>, que lista os agentes, a classe do ambiente e a infraestrutura;</li>
<li>um arquivo <code>.asl</code> por tipo de agente, com crenças, regras e planos em AgentSpeak;</li>
<li>o <b>ambiente</b> escrito em Java: uma classe que estende <code>Environment</code>, recebe as ações em
<code>executeAction</code> e muda as percepções com <code>addPercept</code> e <code>removePercept</code>;</li>
<li>a <b>infraestrutura</b>: centralizada (todos os agentes na mesma JVM, cada um com seu ciclo rodando em threads) ou distribuída (por exemplo, sobre o JADE, com agentes em máquinas diferentes).</li>
</ul>
<div class="atencao"><b>Sobre a "máquina virtual".</b> A JVM não é parte da linguagem AgentSpeak: ela é onde o
<i>interpretador</i> Jason roda. O Jason não traduz os planos para bytecode Java; o parser dele (gerado com JavaCC)
transforma o .asl em objetos Java e o interpretador percorre esses objetos. Na AgentDSL a estrutura é a mesma ideia,
em outra plataforma: o CPython (que também é uma máquina virtual, de bytecode Python) roda o nosso interpretador, que
percorre a AST. A diferença real não é "ter ou não ter máquina virtual", e sim <b>onde o interpretador vive</b>:
no Jason ele é um sistema à parte, com threads e um ambiente separado; aqui ele vive dentro do laço da engine e roda
um ciclo por quadro.</div>
{fig("jason.png", 470, "Mesma ideia (texto → parser → interpretador → ambiente), plataformas e integração diferentes.")}
<h2>8.2 Comparação ponto a ponto</h2>
{tabela(["Aspecto", "Jason", "AgentDSL"], [
        ["Plataforma", "Java, roda na JVM", "Python 3, roda dentro do processo do jogo"],
        ["Parser", "gerado com JavaCC", "escrito à mão (descendente recursivo); há uma versão com PLY só para comparação"],
        ["Execução", "cada agente com seu ciclo, em threads; o ambiente responde de forma assíncrona", "síncrona: todos os agentes dão um passo por quadro, em <code>atualizar_tardio</code>, sem threads"],
        ["Ambiente", "classe Java separada, percepções por agente", "a própria cena da engine; percepções vêm dos componentes e só as mudanças viram eventos"],
        ["Ações do ambiente", "<code>executeAction</code> devolve sucesso ou falha", "funções Python com <code>@acao_dsl</code>; podem devolver <code>PENDENTE</code> e concluir depois"],
        ["Ações internas", "<code>.print</code>, <code>.send</code>, <code>.my_name</code>, <code>.drop_intention</code>..., biblioteca em Java", "<code>imprimir</code> e <code>desistir</code> (≈ <code>.drop_intention</code>); <code>meu_nome(Eu)</code> é uma crença colocada no início (≈ <code>.my_name</code>)"],
        ["Comunicação", "atos de fala: <code>.send(ag, tell | untell | achieve | askOne, ...)</code>, com <code>[source(ag)]</code>", "nativa, com sintaxe própria: <code>contar</code> (tell), <code>desmentir</code> (untell), <code>pedir</code> (achieve), <code>consultar</code> (askAll, as respostas chegam como crenças); destino por nome, variável ou <code>todos</code>"],
        ["Crenças", "anotações (<code>[source(percept)]</code>), negação forte <code>~</code>, regras <code>:-</code>", "fatos com fonte (<code>[fonte(F)]</code>: <code>percepcao</code>, <code>eu</code> ou o agente); regras <code>:-</code>; <code>nao</code> (negação por falha); sem negação forte nem outras anotações"],
        ["Objetivos", "<code>!g</code> (realizar), <code>?g</code> (teste), <code>!!g</code> (nova intenção)", "<code>!g</code> e <code>-!g</code>; condição de manutenção <code>enquanto</code> (no Jason se faz com planos de falha e <code>.drop_intention</code>); sem objetivos de teste"],
        ["Intenções", "várias ao mesmo tempo, revezando uma ação de cada (round-robin)", "modo simples (plano inteiro de uma vez) ou modo com intenções intercaladas: a da vez age no mundo, as outras avançam as ações mentais"],
        ["Seleção", "funções de seleção (evento, opção, intenção) trocáveis estendendo classes Java", "fixa: fila FIFO de eventos e primeiro plano aplicável na ordem do código"],
        ["Verificação", "a maior parte dos erros aparece ao executar", "análise semântica estática: ações, aridade, tipos, variáveis não ligadas, objetivos sem plano, avisos"],
        ["Tipos de agente", "um .asl por tipo; agentes criados no .mas2j ou com <code>.create_agent</code>", "<code>agente</code> (único) e <code>modelo</code> (tipo instanciado pelo jogo), com herança"],
        ["Ligação gráfica", "nenhuma (o ambiente pode ter interface própria)", "sprite, camada, movimento, colisão: o agente é um GameObject"],
        ["Depuração", "Mind Inspector (navegador)", "painel Mentes (F2) dentro do jogo, log, inspector do editor, erros na linha do código"],
        ["Programa ao vivo", "recarregar exige reiniciar o agente", "<code>recompilar</code> troca o programa sem reiniciar a cena"],
    ])}
<h2>8.3 Por que essas escolhas</h2>
<ul>
<li><b>Síncrono por quadro</b>: um jogo precisa que tudo aconteça num tempo previsível, a 60 quadros por segundo. Threads
dariam resultados diferentes a cada execução e exigiriam travas em cada acesso à cena. Rodando dentro do quadro, o
comportamento é reproduzível (os testes da Fábrica de Sorvete dependem disso).</li>
<li><b>Análise estática forte</b>: o usuário é um estudante ou alguém fazendo um jogo; achar <code>pegar_casquina</code>
antes de rodar é mais útil que descobrir no meio da partida.</li>
<li><b>Núcleo menor</b>: negação forte, anotações gerais, objetivos de teste e funções de seleção trocáveis ficaram de fora
para manter a gramática LL(1) e pequena. Regras, fonte, perguntas, manutenção e desistência entraram sem mudar a
arquitetura: são o mínimo para o agente revisar crenças e reconsiderar intenções.</li>
</ul>
""")

    # 9 ---------------------------------------------------------------------
    linhas_tok = "\n".join(f"{str(pos):>6}  {tipo:<13} {lex}" for tipo, lex, pos in toks_ply[:10])
    a(f"""<h1>9. Segunda versão do front-end com PLY</h1>
<p>O <b>PLY</b> (Python Lex-Yacc, de David Beazley) é a versão em Python das ferramentas clássicas lex e yacc. Para
comparar as duas abordagens, o arquivo <code>agentdsl/parser_ply.py</code> refaz o léxico e o sintático com ele. A
engine continua usando a versão à mão; a versão PLY existe para mostrar a diferença.</p>
<h2>9.1 Léxico com PLY</h2>
<p>Cada token é uma expressão regular. Tokens simples são strings; os que precisam de ação são funções, com a expressão
na docstring:</p>
{pre('''t_SETA   = r"<-"
t_MAIS   = r"\\+"
t_ignore = " \\t\\r"

def t_IDENT(t):
    r"[a-z][a-zA-Z0-9_]*"
    t.type = reservadas.get(t.value, "IDENT")   # palavras reservadas
    return t''')}
<p>Tokens de <code>{html.escape(fonte_ply)}</code> pela versão PLY (os mesmos da versão à mão):</p>
{pre(linhas_tok)}
<h2>9.2 Sintático com PLY (LALR(1))</h2>
<p>Cada regra da gramática é uma função <code>p_*</code> com a produção em BNF na docstring. <code>p[0]</code> é o lado
esquerdo; <code>p[1]</code>, <code>p[2]</code>... os símbolos do lado direito:</p>
{pre('''def p_plano(p):
    """plano : sinal objetivo_opc literal contexto_opc SETA corpo PONTO"""
    sinal, pos = p[1]
    p[0] = A.Plano(A.Evento(sinal, p[3], pos, objetivo=p[2]), p[4], p[6], pos=pos)

def p_expr(p):
    """expr : termo
            | expr MAIS termo
            | expr MENOS termo"""
    p[0] = p[1] if len(p) == 2 else A.BinOp(p[2], p[1], p[3], pt(p, 2))''')}
<p>O PLY lê essas regras e gera a tabela LALR(1): <b>{estados} estados</b> e <b>{regras} produções</b>, sem nenhum
conflito. A recursão à esquerda (<code>expr : expr MAIS termo</code>), que um parser descendente recursivo não aceita,
é natural num parser ascendente.</p>
<h2>9.3 Comparação</h2>
{tabela(["", "À mão (usado pela engine)", "PLY (comparação)"], [
        ["Léxico", "autômato escrito em código", "expressões regulares"],
        ["Sintático", "descendente recursivo, LL(1)", "ascendente LALR(1), tabela gerada"],
        ["Gramática no código", "um método por não terminal", "regra BNF na docstring de cada função"],
        ["Repetição", "laço <code>while</code> (EBNF <code>{ }</code>)", "recursão à esquerda"],
        ["Caso <code>condicao</code> com IDENT", "lê o literal e reinterpreta como átomo se vier um operador", "o LALR decide sozinho pelo lookahead"],
        ["Mensagens de erro", "específicas: \"esperava '&lt;-' entre o evento/contexto e as ações\"", "genéricas: \"token inesperado ')'\""],
        ["Recuperação de erro", "modo pânico até <code>.</code>, <code>}</code> ou <code>agente</code>", "token especial <code>error</code>: <code>item : error PONTO</code>"],
        ["Dependência", "nenhuma", "pacote <code>ply</code>"],
        ["Tempo em 148.941 tokens", "~1,9 s", "~2,4 s"],
    ])}
<div class="ideia"><b>Garantia de que as duas são equivalentes.</b> O teste <code>tests/test_parser_ply.py</code> roda
as duas versões em todos os 31 arquivos .agt do projeto e confere que os tokens e a AST são <b>idênticos, inclusive
nas posições linha:coluna</b>; também confere trechos com todas as construções e que as duas acusam os mesmos
programas errados. A versão à mão continua na engine por causa das mensagens de erro, que são o que o jogador vê.</div>
<p>Para ver os tokens e a árvore pela versão PLY: <code>python -m agentdsl.parser_ply arquivo.agt</code>.</p>
""")

    # 10 --------------------------------------------------------------------
    a(f"""<h1>10. Testes e números</h1>
<ul>
<li><code>tests/test_dsl.py</code>: léxico, sintático, semântico e execução, incluindo as soluções de todas as fases da Fábrica de Sorvete;</li>
<li><code>tests/test_intencoes.py</code>: pausa e subobjetivo, <code>-!</code> que continua depois, recursão de cauda que não cresce a pilha, falha não tratada, falha que sobe, corpo <code>verdadeiro</code>;</li>
<li><code>tests/test_bdi.py</code>: regras (inclusive na negação), fonte no contexto e no gatilho, <code>consultar</code>, <code>enquanto</code> que cancela a ação, <code>desistir</code> que não larga a intenção nova e a intercalação das intenções;</li>
<li><code>tests/test_engine.py</code>: a Fábrica de Sorvete vence as fases com as soluções e "entope" a máquina sem a memória;</li>
<li><code>tests/test_parser_ply.py</code>: equivalência das duas versões do front-end.</li>
</ul>
<p>O benchmark <code>benchmark_dsl.py</code> mede o tempo das três fases para programas de 10 a 2000 agentes, os
eventos por segundo do interpretador e a concisão (linhas da DSL contra o Python equivalente). Os resultados ficam em
<code>resultados/dsl_*.csv</code>.</p>
""")
    a(fig("dsl_frontend.png", 400, "Tempo do front-end (léxico, sintático, semântico) em função do tamanho do programa."))

    # 11 --------------------------------------------------------------------
    a(tabela(["Arquivo", "Papel"], [
        ["<code>agentdsl/lexer.py</code>", "análise léxica (à mão)"],
        ["<code>agentdsl/parser.py</code>", "análise sintática descendente recursiva"],
        ["<code>agentdsl/parser_ply.py</code>", "léxico e sintático com PLY (comparação)"],
        ["<code>agentdsl/ast.py</code>", "nós da árvore sintática"],
        ["<code>agentdsl/semantica.py</code>", "tabela de símbolos, tipos, regras semânticas, catálogo de ações da engine"],
        ["<code>agentdsl/interpretador.py</code>", "crenças, eventos, unificação, planos, intenções"],
        ["<code>agentdsl/componente.py</code>", "ServicoAgentes e ComportamentoAgente (ponte com a engine)"],
        ["<code>agentdsl/__main__.py</code>", "linha de comando (tokens, ast, simbolos, verificar, executar, jogo)"],
        ["<code>engine2d/projeto.py</code>", "<code>@acao_dsl</code>, <code>percepcao_dsl</code>, <code>alvo_dsl</code>"],
        ["<code>GRAMATICA.md</code>", "gramática, tokens, regras semânticas e de execução"],
    ]).replace("<table>", "<h1>11. Mapa dos arquivos</h1><table>", 1))
    a('<p style="font-size:9pt;color:#666;margin-top:12pt">Código: github.com/PedrosoY/engine2d-agentdsl · Arte: Kenney (kenney.nl), CC0.</p>')
    return "".join(H)


# =============================================================================
# PDF
# =============================================================================
def gerar_pdf(corpo_html: str) -> int:
    pagina = pymupdf.paper_rect("a4")
    area = pagina + (54, 58, -54, -58)
    story = pymupdf.Story(html=f"<body>{corpo_html}</body>", user_css=CSS, archive=pymupdf.Archive(str(IMG)))
    buf = io.BytesIO()
    escritor = pymupdf.DocumentWriter(buf)
    mais = True
    while mais:
        dev = escritor.begin_page(pagina)
        mais, _ = story.place(area)
        story.draw(dev)
        escritor.end_page()
    escritor.close()
    doc = pymupdf.open("pdf", buf.getvalue())
    total = doc.page_count
    for i, pg in enumerate(doc, 1):
        if i > 1:
            pg.insert_text((54, 36), TITULO, fontsize=8, color=(0.45, 0.45, 0.5))
            pg.draw_line((54, 41), (pagina.width - 54, 41), color=(0.8, 0.82, 0.86), width=0.5)
        rod = f"{TITULO} - página {i} de {total}"
        pg.insert_text((pagina.width - 54 - pymupdf.get_text_length(rod, fontsize=8), pagina.height - 30), rod,
                       fontsize=8, color=(0.45, 0.45, 0.5))
    doc.set_metadata({"title": TITULO, "subject": "AgentDSL: linguagem, compilador, interpretador e engine"})
    doc.save(SAIDA, garbage=3, deflate=True)
    return total


def copiar_imagens():
    import shutil
    for origem, nome in [("ProjetoSorveteria/miniatura.png", "sorveteria.png"),
                         ("docs/tutorial/08_verificar_agt.png", "verificar_agt.png"),
                         ("resultados/dsl_frontend.png", "dsl_frontend.png")]:
        shutil.copy(RAIZ / origem, IMG / nome)


if __name__ == "__main__":
    copiar_imagens()
    diagrama_compilador()
    diagrama_ciclo()
    diagrama_quadro()
    diagrama_intencao()
    diagrama_jason()
    with redirect_stdout(io.StringIO()):
        corpo = montar_html()
    n = gerar_pdf(corpo)
    print("páginas:", n, SAIDA)
