"""Gera os dois tutoriais em PDF (python/Tutorial_BDI_Python.pdf e cpp/Tutorial_BDI_Cpp.pdf).

O código que aparece nos PDFs é lido dos arquivos de verdade (agentes/robo.asl,
agentes/dono.asl, exemplos/robo_limpeza.py e exemplos/robo_limpeza.cpp), e a saída
é a do exemplo rodando. Então, se mudar o exemplo, é só rodar este script de novo.

Precisa de: pygments (pip install pygments) e do Microsoft Edge ou do Google Chrome,
que transformam o HTML em PDF.

Rodar (de dentro de framework_bdi):   python ferramentas/gerar_tutoriais.py
"""

import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from string import Template

from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import CppLexer, PythonLexer, TextLexer

RAIZ = Path(__file__).resolve().parent.parent          # framework_bdi/
AGENTES = RAIZ / "agentes"

NAVEGADORES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "microsoft-edge", "google-chrome", "chromium", "chromium-browser",
]


# ----- pedaços do código dos exemplos ------------------------------------------------------
def linhas_de(arquivo):
    return arquivo.read_text(encoding="utf-8").splitlines()


def eh_fim_de_bloco(linha, comentario):
    """Onde um pedaço termina: o próximo '-----', o fim da classe ou o main."""
    limpa = linha.strip()
    return (limpa.startswith(comentario + " -----") or linha.startswith("};")
            or linha.startswith("def main") or linha.startswith("int main"))


def trecho(arquivo, marcador, comentario):
    """O código a partir da linha '<comentario> ----- <marcador>' até o próximo pedaço."""
    linhas = linhas_de(arquivo)
    inicio = next(i for i, linha in enumerate(linhas)
                  if linha.strip().startswith(comentario + " ----- " + marcador))
    fim = next((i for i in range(inicio + 1, len(linhas)) if eh_fim_de_bloco(linhas[i], comentario)),
               len(linhas))
    return "\n".join(linhas[inicio:fim]).strip("\n")


def classe(arquivo, comentario):
    """De 'class Casa' até o primeiro pedaço (os atributos e o construtor)."""
    linhas = linhas_de(arquivo)
    inicio = next(i for i, linha in enumerate(linhas) if linha.startswith("class Casa"))
    fim = next(i for i in range(inicio + 1, len(linhas)) if eh_fim_de_bloco(linhas[i], comentario))
    return "\n".join(linhas[inicio:fim]).strip("\n")


def principal(arquivo):
    """O main inteiro."""
    linhas = linhas_de(arquivo)
    inicio = next(i for i, linha in enumerate(linhas) if linha.startswith(("def main", "int main")))
    fim = next((i for i in range(inicio + 1, len(linhas)) if linhas[i].startswith("if __name__")),
               len(linhas))
    return "\n".join(linhas[inicio:fim]).strip("\n")


def cabecalho(arquivo):
    """O começo do arquivo até a classe (imports e a pasta dos agentes)."""
    linhas = linhas_de(arquivo)
    fim = next(i for i, linha in enumerate(linhas) if linha.startswith("class Casa"))
    texto = "\n".join(linhas[:fim]).strip("\n")
    if texto.startswith('"""'):                         # tira a docstring do módulo Python
        texto = texto[texto.index('"""', 3) + 3:].strip("\n")
    linhas = texto.splitlines()
    while linhas and (linhas[0].startswith("//") or not linhas[0].strip()):   # comentário do topo (C++)
        linhas.pop(0)
    return "\n".join(linhas).replace("  # noqa: E402", "").strip("\n")


# ----- cores ----------------------------------------------------------------------------------
def colorir_asl(codigo):
    """Pinta um .asl: comentários, gatilhos e operadores, variáveis, textos e ações internas."""
    padrao = re.compile(r'(?P<comentario>//[^\n]*)|(?P<texto>"[^"\n]*")'
                        r'|(?P<operador><-|:-|\+!|-!|!!|-\+|[+\-!?](?=[a-z])|&|\bnot\b)'
                        r'|(?P<interna>\.[a-z_]+)|(?P<variavel>\b[A-Z_][A-Za-z0-9_]*)')
    cores = {"comentario": "color:#6b7b83;font-style:italic", "texto": "color:#9a4a00",
             "operador": "color:#0b5d3b;font-weight:700", "interna": "color:#7a3fa0",
             "variavel": "color:#1d5fa8;font-weight:600"}
    saida, posicao = [], 0
    for achado in padrao.finditer(codigo):
        saida.append(html.escape(codigo[posicao:achado.start()]))
        saida.append('<span style="' + cores[achado.lastgroup] + '">' + html.escape(achado.group()) + "</span>")
        posicao = achado.end()
    saida.append(html.escape(codigo[posicao:]))
    return "".join(saida)


def colorir(codigo, linguagem):
    if linguagem == "asl":
        return colorir_asl(codigo)
    lexer = {"python": PythonLexer(), "cpp": CppLexer(), "texto": TextLexer()}[linguagem]
    return highlight(codigo, lexer, HtmlFormatter(nowrap=True, style="friendly", noclasses=True))


def bloco(codigo, linguagem, titulo=""):
    legenda = '<div class="legenda">' + html.escape(titulo) + "</div>" if titulo else ""
    classe_css = {"texto": "saida", "asl": "asl"}.get(linguagem, "codigo")
    return ('<div class="bloco">' + legenda + '<pre class="' + classe_css + '">' + colorir(codigo, linguagem)
            + "</pre></div>")


# ----- rodar o exemplo de verdade ---------------------------------------------------------------
def saida_do_exemplo():
    resultado = subprocess.run([sys.executable, str(RAIZ / "python" / "exemplos" / "robo_limpeza.py")],
                               capture_output=True, text=True, encoding="utf-8", check=True)
    return resultado.stdout.rstrip("\n")


PLANO_DE_FALHA = "-!limpar(C) <- +nao_consegui(C).          // se limpar(C) falhar"


def saida_com_porta_trancada():
    """Roda o exemplo com a porta do quarto trancada e o plano de falha (seção 9)."""
    codigo = """
import sys
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[2])
import robo_limpeza as exemplo
import bdi

class CasaComPortaTrancada(exemplo.Casa):
    def aspirar(self, agente, comodo):
        if comodo == "quarto":
            return False                    # a porta está trancada
        return super().aspirar(agente, comodo)

texto = open(sys.argv[3], encoding="utf-8").read() + "\\n" + sys.argv[4] + "\\n"
robo = bdi.Agente("robo", )
robo.mostrar_rastro = True
bdi.ler_texto(texto, "robo.asl").instalar(robo)
dono = bdi.ler_asl(sys.argv[5], rastro=True)
casa = CasaComPortaTrancada()
casa.adicionar_agente(robo)
casa.adicionar_agente(dono)
ciclos = casa.rodar(50)
print("Fim em " + str(ciclos) + " ciclos. Crencas do robo:")
for crenca in robo.listar_crencas():
    print("  " + crenca.texto() + "  (fonte: " + crenca.fonte + ")")
"""
    resultado = subprocess.run(
        [sys.executable, "-c", codigo, str(RAIZ / "python"), str(RAIZ / "python" / "exemplos"),
         str(AGENTES / "robo.asl"), PLANO_DE_FALHA, str(AGENTES / "dono.asl")],
        capture_output=True, text=True, encoding="utf-8", check=True)
    return resultado.stdout.rstrip("\n")


# ----- o que muda de uma linguagem para a outra ---------------------------------------------
PYTHON = {
    "linguagem": "python",
    "nome": "Python",
    "arquivo": RAIZ / "python" / "exemplos" / "robo_limpeza.py",
    "comentario": "#",
    "saida_pdf": RAIZ / "python" / "Tutorial_BDI_Python.pdf",
    "caminho_exemplo": "framework_bdi/python/exemplos/robo_limpeza.py",
    "preparar": """
<p>Você precisa só do <b>Python 3.8 ou mais novo</b>. A biblioteca não usa nada de fora:
não tem <code>pip install</code>.</p>
<p>São dois arquivos por projeto: os <b>agentes</b>, em <code>.asl</code> (um por agente, na pasta
<code>framework_bdi/agentes/</code>), e o <b>programa</b> em Python, que tem o mundo e liga tudo.
O jeito mais simples é criar o programa em <code>framework_bdi/python/exemplos/</code>, ao lado dos
exemplos, e começar com as linhas abaixo. A linha do <code>sys.path</code> diz ao Python onde está a
pasta <code>bdi</code>; <code>PASTA_AGENTES</code> é onde ficam os <code>.asl</code>. Se o seu
arquivo estiver em outro lugar, ajuste os dois caminhos.</p>
$cabecalho
""",
    "passo_a_passo": """
<ol class="passo-a-passo">
<li><b>Escreva o agente num arquivo <code>.asl</code></b> (seção 4). Ex.: <code>agentes/robo.asl</code>,
com o objetivo inicial <code>!limpar_casa.</code> e um plano por situação. Não tem Python aqui. (Se preferir não criar o arquivo, monte o agente pelo código: fim da seção 4.)</li>
<li><b>Crie o programa Python e importe a biblioteca</b> (seção 3): <code>import bdi</code> e
<code>from bdi import Ambiente, Crenca</code>.</li>
<li><b>Crie a classe do mundo</b>, filha de <code>Ambiente</code>, com o estado nos atributos
(seção 5): <code>class Casa(Ambiente)</code>.</li>
<li><b>Escreva <code>perceber(self, agente)</code></b>, que devolve a lista de crenças que o agente vê
agora (seção 5).</li>
<li><b>Escreva um método para cada ação e cada condição do <code>.asl</code></b>, com o mesmo nome
(seção 6): <code>aspirar(C)</code> no <code>.asl</code> → <code>def aspirar(self, agente, comodo)</code>.</li>
<li><b>Leia os agentes</b> com <code>bdi.ler_asl("agentes/robo.asl")</code> (seção 7).</li>
<li><b>Ponha os agentes no mundo</b> com <code>casa.adicionar_agente(robo)</code>: aqui a biblioteca
confere se cada ação tem o seu método (seção 7).</li>
<li><b>Rode</b> com <code>casa.rodar()</code> e leia a saída (seção 7).</li>
<li><b>Olhe dentro do agente</b> com <code>listar_crencas()</code>, <code>valor(...)</code> e
<code>consultar(...)</code> (seção 8).</li>
</ol>
""",
    "pelo_codigo": """robo = bdi.Agente("robo", rastro=True)
robo.adicionar_plano("+!limpar_casa <- !limpar(sala); !limpar(quarto); !limpar(cozinha); "
                     ".send(dono, tell, casa_limpa).")
robo.adicionar_plano("+!limpar(C) : sujo(C) & tem_bateria <- aspirar(C).")
robo.adicionar_plano("+!limpar(C) : sujo(C) <- recarregar; !limpar(C).")
robo.adicionar_plano("+!limpar(C) <- +ja_estava_limpo(C).")
robo.dar_objetivo("limpar_casa")                 # o !limpar_casa. do arquivo

dono = bdi.Agente("dono", rastro=True).adicionar_asl('''
    +casa_limpa[source(robo)] <- agradecer.
''')                                           # vários de uma vez, como num .asl

robo.salvar_asl(os.path.join(PASTA_AGENTES, "robo_novo.asl"))   # opcional: grava o .asl""",
    "pelo_codigo_extra": """<p style="text-align:left">Crenças iniciais entram com <code>robo.crer("bateria_minima(20)")</code> e regras com
<code>robo.adicionar_regra("tem_bateria :- bateria(B) &amp; B &gt;= 20.")</code>. Os métodos
<code>adicionar_*</code> devolvem o próprio agente, então dá para encadear.</p>""",
    "classe_explica": """
<p>Crie uma classe filha de <code>Ambiente</code> e chame <code>super().__init__()</code> no
construtor. Os atributos (<code>comodos</code>, <code>bateria</code>) são o estado do mundo: o que é
verdade, saiba o agente ou não. <code>self.ciclo_atual</code> é preenchido pela biblioteca.</p>
""",
    "percepcao_explica": """
<p><b><code>perceber(agente)</code></b> devolve uma <b>lista de <code>Crenca</code></b>: o que aquele
agente vê agora. <code>Crenca("sujo", ["sala"])</code> é o fato <code>sujo(sala)</code>;
<code>Crenca("bateria", [30])</code> é <code>bateria(30)</code>. A biblioteca chama
<code>perceber</code> no começo de cada ciclo e cuida do resto: o que apareceu vira crença nova
(evento <code>+sujo(sala)</code>), o que sumiu sai da cabeça do agente. Cada agente pode ver uma
coisa diferente: aqui o dono não vê nada.</p>
""",
    "acoes_explica": """
<p><b>A ligação é pelo nome.</b> Quando o <code>robo.asl</code> diz <code>aspirar(C)</code> com
<code>C = sala</code>, a biblioteca chama <code>self.aspirar(agente, "sala")</code>. Não tem registro,
prefixo nem decorador: basta o método existir na sua classe.</p>
<ul>
<li>O primeiro parâmetro é sempre <b>o agente</b> que está agindo; depois vêm os argumentos do
<code>.asl</code>, na mesma ordem (números chegam como <code>int</code>/<code>float</code>, nomes
como <code>str</code>).</li>
<li><b>Ação:</b> devolver <code>False</code> = a ação falhou (veja a seção 9). Sem
<code>return</code> (<code>None</code>) ou <code>True</code> = deu certo.</li>
<li><b>Condição:</b> um método usado no <b>contexto</b> de um plano (<code>tem_bateria</code>).
Devolve <code>True</code> ou <code>False</code>. Serve para perguntas que o mundo responde melhor
que as crenças.</li>
<li>Métodos que começam com <code>_</code> não são vistos pelo <code>.asl</code>: use para as suas
funções auxiliares.</li>
</ul>
""",
    "executar_explica": """
<p>Opcional: toda ação passa por <code>executar(agente, acao)</code>. O exemplo o sobrescreve só para
imprimir o que aconteceu, e chama <code>super().executar(...)</code>, que é quem chama o método da
ação. Útil para log, para contar ações ou para um mundo que prefere decidir tudo num lugar só.</p>
""",
    "ligar_explica": """
<ul>
<li><code>bdi.ler_asl(caminho)</code> lê o arquivo e devolve um <code>Agente</code>, como o
<code>pandas.read_csv</code> devolve uma tabela. O nome do agente é o nome do arquivo
(<code>robo</code>); para outro nome, <code>bdi.ler_asl(caminho, nome="robo2")</code>. Com
<code>rastro=True</code> ele imprime cada plano escolhido (as linhas com <code>[robo]</code>).</li>
<li><code>casa.adicionar_agente(robo)</code> põe o agente no mundo e <b>confere na hora</b> se cada
ação do <code>.asl</code> tem um método com o mesmo nome e o mesmo número de argumentos. Um erro de
digitação aparece aqui, com o arquivo e a linha, e não no meio da execução.</li>
<li><code>casa.rodar(50)</code> roda um ciclo de cada agente por vez, até ninguém ter mais nada a
fazer (ou até 50 ciclos), e devolve quantos ciclos rodaram.</li>
<li>Atalho: <code>casa.criar_agente("robo", caminho)</code> lê e adiciona numa linha só.</li>
</ul>
""",
    "rodar": """
<p>Num terminal, de dentro da pasta <code>framework_bdi/python</code>:</p>
<pre class="comando">python exemplos/robo_limpeza.py</pre>
<p>(No Linux ou no Mac, pode ser <code>python3</code>.)</p>
""",
    "olhar_codigo": """robo.listar_crencas()          # [bateria(80)[source(percepcao)], ja_estava_limpo(cozinha)]
robo.valor("bateria")          # 80        (o 1º argumento; valor("preco", 1) pega o 2º)
robo.valor("carteira")         # None      (não tem a crença)
robo.consultar("ja_estava_limpo(C)")    # [{'C': 'cozinha'}]   (todas as respostas)
robo.acredita("sujo(_)")       # False     (vale para crenças, regras e condições)
robo.listar_objetivos()        # []        (antes de rodar: [limpar_casa])
robo.listar_planos()[1]        # '+!limpar(C) : sujo(C) & tem_bateria <- aspirar(C).'
dono.listar_crencas()          # [casa_limpa[source(robo)]]

robo.crer("carteira(500)")     # muda o agente pelo programa: gera +carteira(500)
robo.esquecer("carteira(_)")   #                              gera -carteira(500)
robo.esquecer_todas("sujo(_)")  # tira todas as que encaixam (o .abolish do Jason)
robo.remover_plano(4)          # tira o 4º plano (ou pelo @rotulo, pelo gatilho "+!limpar(C)"...)
robo.remover_regra("tem_bateria")       # tira uma regra pelo nome
robo.dar_objetivo("limpar(sala)")       # gera +!limpar(sala)
robo.contar("dono", "casa_limpa")       # .send(dono, tell, casa_limpa)
robo.pedir("dono", "agradecer_de_novo")  # .send(dono, achieve, agradecer_de_novo)

for crenca in robo.listar_crencas():     # cada crença: predicado, argumentos e fonte
    print(crenca.predicado, crenca.argumentos, crenca.fonte)""",
    "olhar_extra": """<p>Também dá para <code>print(robo)</code>, <code>print(robo.crencas)</code> e
<code>for crenca in robo.crencas</code>. As respostas do <code>consultar</code> são <code>dict</code>
comuns: <code>[r["C"] for r in robo.consultar("sujo(C)")]</code> dá a lista dos cômodos sujos.</p>""",
    "tempo_real": """# Esboço: o simulador manda no relógio; a cada mensagem dele, um ciclo do agente.
while simulador_aberto:
    mensagem = conexao.receber()        # ex.: o que o jogador vê
    mundo.ultima_mensagem = mensagem    # o seu perceber() lê daqui
    jogador.ciclo()                     # percebe, pensa e faz no máximo 1 ação""",
    "exemplo_real": "python/exemplos/robocup.py",
    "entregar_assinatura": "entregar(self, remetente, destino, crenca)",
    "erros": [
        ("<code>ErroASL: robo.asl:16: a ação aspirr não existe no ambiente Casa</code>",
         "O nome no <code>.asl</code> e o do método estão diferentes. A mensagem já diz o método que "
         "falta: <code>def aspirr(self, agente, ...)</code>."),
        ("<code>ErroASL: ... tem 1 argumento(s) no .asl, mas o método Casa.aspirar não aceita isso</code>",
         "O método tem parâmetros de mais ou de menos. Lembre do <code>agente</code> antes dos "
         "argumentos: <code>aspirar(C)</code> vira <code>def aspirar(self, agente, comodo)</code>."),
        ("<code>ErroASL: robo.asl:9:10: esperava ...</code>", "Erro de digitação no <code>.asl</code>, na "
         "linha 9, coluna 10. O mais comum: faltou o <code>.</code> no fim do plano, ou um "
         "<code>;</code> entre os passos."),
        ("O plano nunca é escolhido", "Ligue o <code>rastro=True</code>. Se o evento aparece mas o "
         "plano não, o contexto não vale (confira a crença com <code>robo.acredita(...)</code>) ou o "
         "gatilho tem outro número de argumentos."),
        ("Uma variável não liga", "Variável começa com letra <b>maiúscula</b> ou <code>_</code>. "
         "<code>c</code> é o nome c; <code>C</code> é a variável."),
        ("Ação sempre FALHOU", "O método devolve <code>False</code> no caminho errado."),
        ("<code>.send</code> não chega", "O destino não existe no ambiente: confira o nome (o nome do "
         "arquivo <code>.asl</code>) e se chamou <code>adicionar_agente</code> para ele."),
        ("<code>ModuleNotFoundError: No module named 'bdi'</code>", "A linha do "
         "<code>sys.path</code> não aponta para a pasta <code>framework_bdi/python</code>."),
        ("<code>FileNotFoundError</code> no <code>ler_asl</code>", "O caminho do <code>.asl</code> está "
         "errado: confira o <code>PASTA_AGENTES</code>."),
    ],
}

CPP = {
    "linguagem": "cpp",
    "nome": "C++",
    "arquivo": RAIZ / "cpp" / "exemplos" / "robo_limpeza.cpp",
    "comentario": "//",
    "saida_pdf": RAIZ / "cpp" / "Tutorial_BDI_Cpp.pdf",
    "caminho_exemplo": "framework_bdi/cpp/exemplos/robo_limpeza.cpp",
    "preparar": """
<p>Você precisa de um compilador de <b>C++17</b> (Visual Studio 2019 ou mais novo, g++ 7+
ou clang 5+). A biblioteca não usa nada de fora, nem Boost.</p>
<p>São dois tipos de arquivo por projeto: os <b>agentes</b>, em <code>.asl</code> (um por agente, na
pasta <code>framework_bdi/agentes/</code>), e o <b>programa</b> em C++, que tem o mundo e liga tudo.
A biblioteca é <code>framework_bdi/cpp/include/bdi/*.hpp</code> (as declarações) e
<code>framework_bdi/cpp/src/*.cpp</code> (o código). O seu programa inclui um cabeçalho só,
<code>bdi/bdi.hpp</code>, e é compilado junto com os <code>src/*.cpp</code>. Crie o seu arquivo em
<code>framework_bdi/cpp/exemplos/</code> e comece assim:</p>
$cabecalho
<p>O <code>pasta_agentes.hpp</code> é só dos exemplos: a função <code>arquivo_de_agente("robo.asl")</code>
acha o arquivo na pasta <code>agentes</code> (o CMake grava o caminho dela; sem CMake, ela procura em
<code>../agentes/</code>). No seu programa você pode passar o caminho direto para o
<code>ler_asl</code>.</p>
<p><b>Três jeitos de compilar</b> (escolha um; todos de dentro de
<code>framework_bdi/cpp</code>):</p>
<p>1. <b>CMake</b> (Visual Studio, CLion, VS Code ou terminal). Acrescente ao
<code>CMakeLists.txt</code> (este exemplo já está lá):</p>
<pre class="comando">add_executable(robo_limpeza exemplos/robo_limpeza.cpp)
target_link_libraries(robo_limpeza bdi)
target_compile_definitions(robo_limpeza PRIVATE PASTA_AGENTES="$${PASTA_AGENTES}")</pre>
<pre class="comando">cmake -S . -B build
cmake --build build --config Release</pre>
<p>2. <b>Visual Studio sem CMake</b>: no <i>Developer Command Prompt for VS</i>
(ou rode <code>compilar_msvc.bat</code>, que já compila os exemplos):</p>
<pre class="comando">cl /std:c++17 /EHsc /utf-8 /Iinclude src\\*.cpp exemplos\\robo_limpeza.cpp /Fobuild\\ /Febuild\\robo_limpeza.exe</pre>
<p>3. <b>g++</b> (Linux, WSL ou MinGW no Windows):</p>
<pre class="comando">g++ -std=c++17 -Iinclude src/*.cpp exemplos/robo_limpeza.cpp -o build/robo_limpeza</pre>
""",
    "passo_a_passo": """
<ol class="passo-a-passo">
<li><b>Escreva o agente num arquivo <code>.asl</code></b> (seção 4). Ex.: <code>agentes/robo.asl</code>,
com o objetivo inicial <code>!limpar_casa.</code> e um plano por situação. Não tem C++ aqui. (Se preferir não criar o arquivo, monte o agente pelo código: fim da seção 4.)</li>
<li><b>Crie o arquivo <code>.cpp</code> e inclua a biblioteca</b> (seção 3):
<code>#include "bdi/bdi.hpp"</code> e <code>using namespace bdi;</code>. Configure a compilação (CMake,
<code>cl</code> ou <code>g++</code>).</li>
<li><b>Crie a classe do mundo</b>, filha de <code>Ambiente</code>, com o estado nos atributos
(seção 5): <code>class Casa : public Ambiente</code>.</li>
<li><b>Escreva <code>perceber(Agente&amp; agente)</code></b> com <code>override</code>, que devolve o
<code>std::vector&lt;Crenca&gt;</code> que o agente vê agora (seção 5).</li>
<li><b>Escreva um método para cada ação e cada condição do <code>.asl</code></b> (seção 6):
<code>bool aspirar(Agente&amp;, std::string comodo)</code>.</li>
<li><b>Registre cada método no construtor</b> com o nome do <code>.asl</code> (seção 5):
<code>acao("aspirar", &amp;Casa::aspirar);</code> e <code>condicao("tem_bateria", &amp;Casa::tem_bateria);</code>.</li>
<li><b>Leia os agentes</b> com <code>Agente robo = ler_asl("../agentes/robo.asl");</code> (seção 7).</li>
<li><b>Ponha os agentes no mundo</b> com <code>casa.adicionar_agente(robo);</code>: aqui a biblioteca
confere se cada ação foi registrada (seção 7).</li>
<li><b>Compile e rode</b>: <code>casa.rodar();</code> e leia a saída (seção 7).</li>
<li><b>Olhe dentro do agente</b> com <code>listar_crencas()</code>, <code>valor(...)</code> e
<code>consultar(...)</code> (seção 8).</li>
</ol>
""",
    "pelo_codigo": """Agente robo("robo", true);                       // true = rastro ligado
robo.adicionar_plano("+!limpar_casa <- !limpar(sala); !limpar(quarto); !limpar(cozinha); "
                     ".send(dono, tell, casa_limpa).");
robo.adicionar_plano("+!limpar(C) : sujo(C) & tem_bateria <- aspirar(C).");
robo.adicionar_plano("+!limpar(C) : sujo(C) <- recarregar; !limpar(C).");
robo.adicionar_plano("+!limpar(C) <- +ja_estava_limpo(C).");
robo.dar_objetivo("limpar_casa");                 // o !limpar_casa. do arquivo

Agente dono("dono", true);
dono.adicionar_asl(R"(
    +casa_limpa[source(robo)] <- agradecer.
)");                                               // vários de uma vez, como num .asl

robo.salvar_asl("../agentes/robo_novo.asl");      // opcional: grava o .asl""",
    "pelo_codigo_extra": """<p style="text-align:left">Crenças iniciais entram com <code>robo.crer("bateria_minima(20)");</code> e regras com
<code>robo.adicionar_regra("tem_bateria :- bateria(B) &amp; B &gt;= 20.");</code>. O
<code>R"( ... )"</code> é o texto cru do C++: aceita várias linhas e aspas sem escapar. Os métodos
<code>adicionar_*</code> devolvem <code>Agente&amp;</code>, então dá para encadear.</p>""",
    "classe_explica": """
<p>Crie uma classe filha de <code>Ambiente</code> (<code>class Casa : public Ambiente</code>). Os
atributos (<code>comodos</code>, <code>bateria</code>) são o estado do mundo: o que é verdade, saiba
o agente ou não. <code>ciclo_atual</code> é preenchido pela biblioteca.</p>
<p><b>O construtor liga os nomes do <code>.asl</code> aos métodos.</b> O C++ não consegue achar um
método pelo nome sozinho (o Python consegue), então cada ação e cada condição é registrada uma vez:
<code>acao("aspirar", &amp;Casa::aspirar)</code> quer dizer "quando o <code>.asl</code> disser
<code>aspirar(...)</code>, chame este método". É parecido com ligar um botão a uma função na Unity.</p>
""",
    "percepcao_explica": """
<p><b><code>perceber(Agente&amp; agente)</code></b> devolve um <b><code>std::vector&lt;Crenca&gt;</code></b>:
o que aquele agente vê agora. <code>Crenca("sujo", {"sala"})</code> é o fato <code>sujo(sala)</code>;
<code>Crenca("bateria", {30})</code> é <code>bateria(30)</code>. A biblioteca chama
<code>perceber</code> no começo de cada ciclo e cuida do resto: o que apareceu vira crença nova
(evento <code>+sujo(sala)</code>), o que sumiu sai da cabeça do agente. Cada agente pode ver uma
coisa diferente: aqui o dono não vê nada. Use <code>override</code>: se a assinatura estiver errada,
o compilador avisa.</p>
""",
    "acoes_explica": """
<p>Quando o <code>robo.asl</code> diz <code>aspirar(C)</code> com <code>C = sala</code>, a biblioteca
chama <code>aspirar(agente, "sala")</code>, o método registrado no construtor com esse nome.</p>
<ul>
<li>O primeiro parâmetro é sempre <b><code>Agente&amp;</code></b>, o agente que está agindo; depois
vêm os argumentos do <code>.asl</code>, na mesma ordem. <b>O tipo do parâmetro diz a conversão:</b>
<code>std::string</code> para nomes (<code>sala</code>), <code>int</code> ou <code>double</code> para
números, ou <code>Termo</code> para receber o valor cru (<code>.texto</code>, <code>.numero</code>,
<code>.eh_numero</code>).</li>
<li><b>Ação:</b> devolva <code>bool</code> (<code>false</code> = a ação falhou, veja a seção 9) ou
<code>void</code>, que conta como "sempre dá certo".</li>
<li><b>Condição:</b> um método <code>bool</code> usado no <b>contexto</b> de um plano
(<code>tem_bateria</code>), registrado com <code>condicao(...)</code>. Serve para perguntas que o
mundo responde melhor que as crenças.</li>
</ul>
""",
    "executar_explica": """
<p>Opcional: toda ação passa por <code>executar(agente, acao)</code>, que é <code>virtual</code>. O
exemplo o sobrescreve só para imprimir o que aconteceu, e chama <code>Ambiente::executar(...)</code>,
que é quem chama o método registrado. Útil para log, para contar ações ou para um mundo que prefere
decidir tudo num lugar só.</p>
""",
    "ligar_explica": """
<ul>
<li><code>ler_asl(caminho)</code> lê o arquivo e devolve um <code>Agente</code>, como o
<code>pandas.read_csv</code> devolve uma tabela. O nome do agente é o nome do arquivo
(<code>robo</code>); os outros parâmetros são o nome (<code>""</code> = o do arquivo) e o
<b>rastro</b>: <code>true</code> imprime cada plano escolhido (as linhas com <code>[robo]</code>).</li>
<li><code>casa.adicionar_agente(robo)</code> põe o agente no mundo e <b>confere na hora</b> se cada
ação do <code>.asl</code> foi registrada, com o mesmo número de argumentos. Um erro de digitação
aparece aqui (uma exceção <code>bdi::ErroASL</code> com o arquivo e a linha), e não no meio da
execução.</li>
<li><b>Cuidado:</b> o ambiente guarda o endereço do agente, então o <code>Agente</code> tem que
continuar existindo enquanto o ambiente roda (aqui os dois vivem até o fim do <code>main</code>).
Se preferir que o ambiente cuide disso, use <code>Agente&amp; robo = casa.criar_agente("robo",
caminho);</code>.</li>
<li><code>casa.rodar(50)</code> roda um ciclo de cada agente por vez, até ninguém ter mais nada a
fazer (ou até 50 ciclos), e devolve quantos ciclos rodaram.</li>
</ul>
""",
    "rodar": """
<p>Depois de compilar (seção 3), de dentro de <code>framework_bdi/cpp</code>:</p>
<pre class="comando">build\\robo_limpeza.exe             (Windows, cl ou g++)
build\\Release\\robo_limpeza.exe     (Windows, CMake com Visual Studio)
./build/robo_limpeza               (Linux, Mac, WSL)</pre>
""",
    "olhar_codigo": """robo.listar_crencas();         // {bateria(80), ja_estava_limpo(cozinha)}  (std::vector<Crenca>)
*robo.valor("bateria");        // 80   (std::optional<Termo>; valor("preco", 1) pega o 2º argumento)
robo.valor("carteira");        // vazio: não tem a crença  (teste com if (auto v = robo.valor(...)))
robo.consultar("ja_estava_limpo(C)");    // {{C: cozinha}}  (std::vector<Ligacoes>, todas as respostas)
robo.acredita("sujo(_)");      // false  (vale para crenças, regras e condições)
robo.listar_objetivos();       // {}     (antes de rodar: {limpar_casa})
robo.listar_planos()[1];       // "+!limpar(C) : sujo(C) & tem_bateria <- aspirar(C)."
dono.listar_crencas();         // {casa_limpa}, com fonte "robo"

robo.crer("carteira(500)");    // muda o agente pelo programa: gera +carteira(500)
robo.esquecer("carteira(_)");  //                              gera -carteira(500)
robo.esquecer_todas("sujo(_)"); // tira todas as que encaixam (o .abolish do Jason)
robo.remover_plano(4);         // tira o 4º plano (ou pelo @rotulo, pelo gatilho "+!limpar(C)"...)
robo.remover_regra("tem_bateria");      // tira uma regra pelo nome
robo.dar_objetivo("limpar(sala)");       // gera +!limpar(sala)
robo.contar("dono", "casa_limpa");       // .send(dono, tell, casa_limpa)
robo.pedir("dono", "agradecer_de_novo");  // .send(dono, achieve, agradecer_de_novo)

for (const Crenca& crenca : robo.listar_crencas()) {   // predicado, argumentos e fonte
    std::cout << crenca << " fonte=" << crenca.fonte << "\\n";
}
for (const Ligacoes& resposta : robo.consultar("ja_estava_limpo(C)")) {
    std::cout << resposta.at("C").texto << "\\n";       // cozinha
}""",
    "olhar_extra": """<p><code>std::cout &lt;&lt; crenca</code> e <code>std::cout &lt;&lt; termo</code> funcionam.
Um <code>Termo</code> tem <code>.texto</code> (para nomes), <code>.numero</code> (um
<code>double</code>) e <code>.eh_numero</code>.</p>""",
    "tempo_real": """// Esboço: o simulador manda no relógio; a cada mensagem dele, um ciclo do agente.
while (simulador_aberto) {
    std::string mensagem = conexao.receber();   // ex.: o que o jogador vê
    mundo.ultima_mensagem = mensagem;           // o seu perceber() lê daqui
    jogador.ciclo();                            // percebe, pensa e faz no máximo 1 ação
}""",
    "exemplo_real": "cpp/exemplos/robocup.cpp",
    "entregar_assinatura": "bool entregar(Agente&amp; remetente, const std::string&amp; destino, const Crenca&amp; crenca) override",
    "erros": [
        ("<code>ErroASL: robo.asl:16: a acao aspirr nao existe no ambiente</code>",
         "Faltou registrar a ação no construtor, ou o nome está diferente. A mensagem já diz a linha "
         "que falta: <code>acao(\"aspirr\", &amp;SuaClasse::aspirr)</code>."),
        ("<code>ErroASL: ... tem 1 argumento(s) no .asl, mas o metodo registrado recebe 2</code>",
         "O método tem parâmetros de mais ou de menos (fora o <code>Agente&amp;</code>, que vem sempre "
         "primeiro)."),
        ("<code>ErroASL: robo.asl:9:10: esperava ...</code>", "Erro de digitação no <code>.asl</code>, na "
         "linha 9, coluna 10. O mais comum: faltou o <code>.</code> no fim do plano, ou um "
         "<code>;</code> entre os passos."),
        ("<code>ErroASL: nao consegui abrir ...robo.asl</code>", "O caminho do <code>.asl</code> está "
         "errado. Rode de dentro de <code>framework_bdi/cpp</code> ou passe o caminho completo."),
        ("Erro de compilação em <code>acao(...)</code> ou <code>converter_termo</code>", "Um parâmetro "
         "de ação com tipo que não dá para converter. Use <code>int</code>, <code>double</code>, "
         "<code>std::string</code> ou <code>Termo</code>; o primeiro tem que ser <code>Agente&amp;</code>."),
        ("O plano nunca é escolhido", "Ligue o rastro (<code>ler_asl(caminho, \"\", true)</code>). Se o "
         "evento aparece mas o plano não, o contexto não vale (confira com "
         "<code>robo.acredita(...)</code>) ou o gatilho tem outro número de argumentos."),
        ("<code>unresolved external</code> / <code>undefined reference</code>", "Faltou compilar "
         "os <code>src/*.cpp</code> junto (ou o <code>target_link_libraries(... bdi)</code> no CMake)."),
        ("Erro estranho ou travamento ao rodar", "Um <code>Agente</code> foi destruído (ou movido "
         "dentro de um <code>std::vector</code>) depois do <code>adicionar_agente</code>."),
        ("Acentos estranhos (MSVC)", "Compile com <code>/utf-8</code>."),
    ],
}


# ----- o texto (igual para as duas linguagens) --------------------------------------------
PAGINA = Template("""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>Tutorial BDI em $nome</title>
<style>
@page { size: A4; margin: 18mm 17mm 18mm 17mm; }
* { box-sizing: border-box; }
body { font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif; font-size: 10.3pt;
       line-height: 1.45; color: #1f2933; margin: 0; }
h1 { font-size: 15pt; color: #0b5d3b; border-bottom: 2px solid #0b5d3b; padding-bottom: 3px;
     margin: 22px 0 8px 0; page-break-after: avoid; }
h2 { font-size: 11.5pt; color: #0b5d3b; margin: 14px 0 4px 0; page-break-after: avoid; }
p { margin: 5px 0; text-align: justify; hyphens: auto; }
ul, ol { margin: 4px 0 6px 0; padding-left: 20px; }
li { margin: 2px 0; text-align: justify; hyphens: auto; }
td { text-align: justify; hyphens: auto; }
.passo-a-passo { counter-reset: passo; list-style: none; padding-left: 0; }
.passo-a-passo li { counter-increment: passo; position: relative; padding: 6px 10px 6px 42px; margin: 5px 0;
                    background: #f6f8f7; border: 1px solid #d5ddd9; border-radius: 5px; page-break-inside: avoid; }
.passo-a-passo li::before { content: counter(passo); position: absolute; left: 10px; top: 6px; width: 22px; height: 22px;
                            border-radius: 50%; background: #0b5d3b; color: white; font-weight: 700; text-align: center;
                            line-height: 22px; font-size: 10pt; }
code { font-family: Consolas, "DejaVu Sans Mono", monospace; font-size: 9.2pt;
       background: #eef2f0; padding: 0 3px; border-radius: 3px; }
pre { font-family: Consolas, "DejaVu Sans Mono", monospace; font-size: 8.6pt; line-height: 1.35;
      padding: 8px 10px; border-radius: 5px; margin: 4px 0 8px 0; white-space: pre-wrap;
      page-break-inside: avoid; }
pre code { background: none; padding: 0; }
pre.codigo { background: #f6f8f7; border: 1px solid #d5ddd9; border-left: 4px solid #0b5d3b; }
pre.asl { background: #f7f4fb; border: 1px solid #ddd3ea; border-left: 4px solid #7a3fa0; }
pre.saida { background: #1f2933; color: #e6edf0; border: none; }
pre.saida span { color: #e6edf0 !important; }
pre.comando { background: #fff8e6; border: 1px solid #ecd9a6; font-size: 8.8pt; }
.bloco { page-break-inside: avoid; }
.legenda { font-size: 8.5pt; color: #5b6b73; margin-top: 8px; font-style: italic; }
table { border-collapse: collapse; width: 100%; margin: 6px 0 10px 0; font-size: 9.4pt;
        page-break-inside: avoid; }
th { background: #0b5d3b; color: white; text-align: left; padding: 4px 7px; font-weight: 600; }
td { border-bottom: 1px solid #d5ddd9; padding: 4px 7px; vertical-align: top; }
tr:nth-child(even) td { background: #f6f8f7; }
.dica { background: #e8f4ee; border-left: 4px solid #2f9e6b; padding: 6px 10px; border-radius: 4px; }
.cuidado { background: #fdf0e6; border-left: 4px solid #d9822b; padding: 6px 10px; border-radius: 4px; }
.quebra { page-break-before: always; margin-top: 0; }
.junto { page-break-after: avoid; }
.capa { height: 255mm; display: flex; flex-direction: column; justify-content: center; }
.capa .faixa { background: #0b5d3b; color: white; padding: 26px 28px; border-radius: 6px; }
.capa h1 { color: white; border: none; font-size: 26pt; margin: 0 0 6px 0; }
.capa .sub { font-size: 13pt; opacity: .92; text-align: left; }
.capa .indice { margin-top: 26px; font-size: 10.5pt; columns: 2; column-gap: 30px; }
.capa .indice li { margin: 3px 0; }
.passos { display: flex; gap: 8px; margin: 8px 0; }
.passos div { flex: 1; background: #f6f8f7; border: 1px solid #d5ddd9; border-top: 4px solid #0b5d3b;
              border-radius: 5px; padding: 7px 8px; font-size: 9pt; }
.passos .t { display: block; font-weight: 700; color: #0b5d3b; font-size: 10pt; margin-bottom: 2px; }
svg text { font-family: "Segoe UI", Arial, sans-serif; }
</style></head><body>

<div class="capa">
  <div class="faixa">
    <h1>Seu primeiro agente BDI em $nome</h1>
    <div class="sub">Passo a passo com o framework_bdi: escrever os agentes em AgentSpeak (.asl),
    criar o mundo e as ações em $nome, ligar tudo e olhar dentro dos agentes, num exemplo
    simples: o robô de limpeza.</div>
  </div>
  <ol class="indice">
    <li>O que você vai construir</li>
    <li>As ideias em dois minutos</li>
    <li>Preparando os arquivos</li>
    <li>Passo 1: os agentes (.asl)</li>
    <li>Passo 2: o mundo e o que o agente vê</li>
    <li>Passo 3: as ações e as condições</li>
    <li>Passo 4: ler os agentes, ligar e rodar</li>
    <li>Olhar dentro do agente</li>
    <li>Quando uma ação falha</li>
    <li>Mensagens e mundos em tempo real</li>
    <li>Receita para o seu próprio agente</li>
    <li>Erros comuns</li>
    <li>O que dá para escrever no .asl</li>
  </ol>
  <p style="margin-top:22px;color:#5b6b73;font-size:9.5pt">O exemplo completo está em
  <code>framework_bdi/agentes/robo.asl</code>, <code>framework_bdi/agentes/dono.asl</code> e
  <code>$caminho_exemplo</code>. Todo o código deste PDF foi tirado deles, e a saída mostrada é a
  do exemplo rodando. Existe um tutorial igual para $outra_linguagem: <b>os mesmos arquivos
  .asl</b> rodam nas duas linguagens, e os dois programas imprimem exatamente a mesma coisa.</p>
</div>

<h1 class="quebra">1. O que você vai construir</h1>
<p>Uma casa com três cômodos: a <b>sala</b> e o <b>quarto</b> estão sujos, a <b>cozinha</b>
está limpa. Um <b>robô</b> tem o objetivo de deixar a casa limpa. Aspirar gasta 20 de
bateria, e ele começa com 30. Quando acaba, ele avisa o <b>dono</b>, que agradece.</p>
<p>O robô não segue um roteiro fixo: para cada cômodo ele <b>olha a situação</b> e escolhe
o plano que serve. Se o cômodo está sujo e tem bateria, aspira. Se está sujo e falta
bateria, recarrega e tenta de novo. Se já está limpo, só anota. É isso que o modelo BDI
dá: você escreve <i>receitas para cada situação</i>, e o agente escolhe na hora.</p>
<p>O trabalho fica dividido em duas partes, cada uma no seu arquivo:</p>
<ul>
<li><b>Os agentes</b>, em <b>AgentSpeak</b> (a linguagem do Jason), num arquivo <code>.asl</code>
por agente: o que cada um sabe, quer e como decide. Não tem nada de $nome ali.</li>
<li><b>O mundo</b>, em <b>$nome</b>: o que cada agente vê, e um método para cada ação. O
<code>.asl</code> chama o método <b>pelo nome</b>: <code>aspirar(sala)</code> no <code>.asl</code>
chama o método <code>aspirar</code> da sua classe.</li>
</ul>

<svg width="100%" viewBox="0 0 700 215" xmlns="http://www.w3.org/2000/svg">
  <defs><marker id="seta" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
    <path d="M0,0 L10,5 L0,10 z" fill="#0b5d3b"/></marker></defs>
  <rect x="8" y="20" width="210" height="180" rx="8" fill="#fff8e6" stroke="#ecd9a6"/>
  <text x="113" y="42" text-anchor="middle" font-size="15" font-weight="700" fill="#7a5a00">Ambiente: Casa</text>
  <text x="113" y="58" text-anchor="middle" font-size="10.5" fill="#7a5a00">(em $nome)</text>
  <text x="24" y="80" font-size="12" fill="#1f2933">sala: sujo, quarto: sujo</text>
  <text x="24" y="98" font-size="12" fill="#1f2933">cozinha: limpo, bateria: 30</text>
  <text x="24" y="126" font-size="11" fill="#5b6b73">perceber(agente)</text>
  <text x="24" y="144" font-size="11" fill="#5b6b73">aspirar(agente, comodo)</text>
  <text x="24" y="162" font-size="11" fill="#5b6b73">recarregar(agente)</text>
  <text x="24" y="180" font-size="11" fill="#5b6b73">tem_bateria(agente)</text>
  <rect x="330" y="8" width="362" height="125" rx="8" fill="#f7f4fb" stroke="#7a3fa0"/>
  <text x="511" y="30" text-anchor="middle" font-size="15" font-weight="700" fill="#7a3fa0">Agente: robo (robo.asl)</text>
  <rect x="344" y="42" width="104" height="80" rx="5" fill="#ede6f5"/>
  <text x="396" y="60" text-anchor="middle" font-size="12" font-weight="700" fill="#7a3fa0">Crenças</text>
  <text x="396" y="78" text-anchor="middle" font-size="10.5">sujo(sala)</text>
  <text x="396" y="93" text-anchor="middle" font-size="10.5">bateria(30)</text>
  <text x="396" y="108" text-anchor="middle" font-size="10.5">...</text>
  <rect x="460" y="42" width="104" height="80" rx="5" fill="#ede6f5"/>
  <text x="512" y="60" text-anchor="middle" font-size="12" font-weight="700" fill="#7a3fa0">Planos</text>
  <text x="512" y="78" text-anchor="middle" font-size="10.5">+!limpar(C) :</text>
  <text x="512" y="93" text-anchor="middle" font-size="10.5">contexto &lt;-</text>
  <text x="512" y="108" text-anchor="middle" font-size="10.5">corpo</text>
  <rect x="576" y="42" width="104" height="80" rx="5" fill="#ede6f5"/>
  <text x="628" y="60" text-anchor="middle" font-size="12" font-weight="700" fill="#7a3fa0">Intenções</text>
  <text x="628" y="78" text-anchor="middle" font-size="10.5">o que está</text>
  <text x="628" y="93" text-anchor="middle" font-size="10.5">fazendo agora</text>
  <rect x="330" y="150" width="362" height="55" rx="8" fill="#f7f4fb" stroke="#7a3fa0"/>
  <text x="511" y="174" text-anchor="middle" font-size="15" font-weight="700" fill="#7a3fa0">Agente: dono (dono.asl)</text>
  <text x="511" y="194" text-anchor="middle" font-size="11">+casa_limpa[source(robo)] &lt;- agradecer.</text>
  <line x1="218" y1="62" x2="340" y2="62" stroke="#0b5d3b" stroke-width="2" marker-end="url(#seta)"/>
  <text x="279" y="55" text-anchor="middle" font-size="10.5" fill="#0b5d3b">percepções</text>
  <line x1="340" y1="112" x2="220" y2="112" stroke="#0b5d3b" stroke-width="2" marker-end="url(#seta)"/>
  <text x="279" y="105" text-anchor="middle" font-size="10.5" fill="#0b5d3b">ações</text>
  <text x="279" y="128" text-anchor="middle" font-size="10.5" fill="#0b5d3b">(pelo nome)</text>
  <line x1="628" y1="133" x2="628" y2="148" stroke="#0b5d3b" stroke-width="2" marker-end="url(#seta)"/>
  <text x="618" y="145" text-anchor="end" font-size="10.5" fill="#0b5d3b">mensagem: casa_limpa</text>
</svg>

<p>No fim, rodando o programa, você verá isto (as linhas com <code>[robo]</code> são o
"pensamento" do agente; as linhas <code>ciclo N</code> são as ações no mundo):</p>
$saida

<h1>2. As ideias em dois minutos</h1>
<table>
<tr><th style="width:22%">Peça</th><th>O que é</th><th style="width:30%">No exemplo</th></tr>
<tr><td><b>Crença</b></td><td>Um fato que o agente acha verdadeiro: um nome com argumentos.</td>
<td><code>sujo(sala)</code>, <code>bateria(30)</code></td></tr>
<tr><td><b>Objetivo</b></td><td>Algo que o agente quer alcançar. Escrito com <code>!</code>.</td>
<td><code>!limpar_casa</code>, <code>!limpar(sala)</code></td></tr>
<tr><td><b>Evento</b></td><td>Uma mudança: crença nova (<code>+</code>), crença que sumiu (<code>-</code>),
objetivo pedido (<code>+!</code>) ou que falhou (<code>-!</code>).</td>
<td><code>+!limpar(sala)</code>, <code>+casa_limpa</code></td></tr>
<tr><td><b>Plano</b></td><td>Uma receita: <b>gatilho</b> (que evento trata) <b>:</b>
<b>contexto</b> (quando serve) <b>&lt;-</b> <b>corpo</b> (o que fazer).</td>
<td><code>+!limpar(C) : sujo(C) &lt;- recarregar; !limpar(C).</code></td></tr>
<tr><td><b>Intenção</b></td><td>Um plano escolhido e em andamento (com os subobjetivos dele).</td>
<td>"estou limpando a casa, agora o quarto"</td></tr>
<tr><td><b>Ambiente</b></td><td>O mundo: diz o que cada agente percebe e faz as ações acontecerem.</td>
<td>a classe <code>Casa</code></td></tr>
<tr><td><b>Ação</b></td><td>Algo que o agente faz no mundo. No <code>.asl</code> é um nome; no
$nome, o método do ambiente com esse nome.</td><td><code>aspirar(C)</code>, <code>recarregar</code></td></tr>
</table>
<p><b>O ciclo do agente</b> (a biblioteca faz isso sozinha, você não precisa programar):</p>
<div class="passos">
<div><span class="t">1. Perceber</span>pergunta ao ambiente o que vê; o que mudou vira evento
(<code>+sujo(sala)</code>).</div>
<div><span class="t">2. Escolher</span>para cada evento, o primeiro plano cujo gatilho encaixa e cujo
contexto vale (na ordem em que estão no <code>.asl</code>).</div>
<div><span class="t">3. Agir</span>anda nas intenções até fazer <b>uma</b> ação no mundo. Crer, esquecer,
pedir subobjetivo e mandar mensagem não gastam o ciclo.</div>
</div>
<p><b>Variáveis</b> são nomes que começam com <b>letra maiúscula</b> ou <code>_</code>
(<code>C</code>, <code>B</code>, <code>Comodo</code>). Elas "encaixam" em qualquer valor e
lembram dele: o gatilho <code>+!limpar(C)</code> serve para <code>+!limpar(sala)</code>, e
dali em diante <code>C</code> vale <code>sala</code> no contexto e no corpo daquele plano.</p>

<h2>O caminho completo, passo a passo</h2>
<p>Este é o roteiro do tutorial inteiro. Cada passo aponta a seção que o explica em detalhe, com o
código do exemplo e o porquê de cada linha. Siga na ordem: cada passo usa o que o anterior criou.</p>
$passo_a_passo

<h1>3. Preparando os arquivos</h1>
$preparar

<h1>4. Passo 1: os agentes (.asl)</h1>
<p>Comece pelos agentes: é o jeito mais rápido de pensar no problema. Cada agente é um arquivo de
texto com crenças iniciais, objetivos iniciais e planos. Este é o robô:</p>
$codigo_robo
<ul>
<li><code>!limpar_casa.</code> é o <b>objetivo inicial</b>: o robô já nasce querendo isso. Uma
<b>crença inicial</b> seria só o fato com ponto: <code>bateria_minima(20).</code></li>
<li>Cada plano é <code>gatilho : contexto &lt;- corpo.</code>, com os passos do corpo separados por
<code>;</code> e um <b>ponto</b> no fim. Sem contexto, o plano serve sempre.</li>
<li>No contexto, <code>sujo(C)</code> é uma <b>crença</b> (vem do que o robô percebe) e
<code>tem_bateria</code> é uma <b>condição</b>: como não há crença com esse nome, a biblioteca
pergunta ao ambiente, chamando o método <code>tem_bateria</code>.</li>
<li>No corpo: <code>aspirar(C)</code> e <code>recarregar</code> são <b>ações</b> (métodos do
ambiente); <code>!limpar(C)</code> é um <b>subobjetivo</b> (espera o plano dele terminar);
<code>+ja_estava_limpo(C)</code> é uma crença nova; <code>.send(dono, tell, casa_limpa)</code> manda
uma mensagem.</li>
</ul>
<p class="cuidado"><b>A ordem dos planos importa.</b> Para o mesmo evento, o agente pega o
<b>primeiro</b> plano (na ordem do arquivo) cujo contexto vale. Por isso o plano sem contexto vem
por último: ele é o "senão". Se ele viesse primeiro, o robô nunca aspiraria nada.</p>
<p>E o dono, que só reage à mensagem do robô. O <code>[source(robo)]</code> diz que o plano só serve
se a mensagem veio do robô:</p>
$codigo_dono

<h2>Outra opção: montar o agente pelo código</h2>
<p>O arquivo <code>.asl</code> é o jeito <b>padrão</b>: dá para mudar o agente sem recompilar, e o
mesmo arquivo serve ao Python e ao C++. Mas, se preferir não criar o arquivo antes (num teste, num
agente pequeno ou num agente que o seu programa monta sozinho), dá para escrever o <b>mesmo
AgentSpeak</b> direto no código. Este trecho monta os mesmos dois agentes de cima, sem arquivo:</p>
$codigo_pelo_codigo
$pelo_codigo_extra
<ul>
<li><code>adicionar_plano(...)</code> recebe <b>um</b> plano, escrito exatamente como no
<code>.asl</code> (com o ponto no fim). <code>adicionar_asl(...)</code> recebe um pedaço de
<code>.asl</code> com quantas crenças, objetivos, regras e planos quiser.</li>
<li>A ordem continua importando: os planos são testados na ordem em que foram adicionados.</li>
<li>Tudo o que vale para o arquivo vale aqui: a conferência das ações no
<code>adicionar_agente</code>, o rastro e os métodos de olhar dentro do agente (seção 8).</li>
<li><code>salvar_asl(caminho)</code> grava o agente montado num arquivo <code>.asl</code> de verdade,
que o <code>ler_asl</code> lê de volta. Assim dá para começar pelo código e depois passar para o
arquivo, ou usar o mesmo agente na outra linguagem. <code>para_asl()</code> devolve o mesmo texto
sem gravar.</li>
</ul>
<p>O resto do tutorial usa os arquivos, mas tudo funciona igual com o agente montado pelo código.</p>

<h1>5. Passo 2: o mundo e o que o agente vê</h1>
<p>O ambiente é a <b>única parte que conhece o mundo de verdade</b>. O agente só sabe o que o
ambiente diz em <code>perceber</code>, e só mexe no mundo pelas ações.</p>
$codigo_classe
$classe_explica
$codigo_percepcao
$percepcao_explica

<h1>6. Passo 3: as ações e as condições</h1>
<p>Cada ação e cada condição que o <code>.asl</code> usa é um <b>método</b> do ambiente, com o
<b>mesmo nome</b>:</p>
$codigo_acoes
$acoes_explica
<table>
<tr><th style="width:36%">No .asl</th><th>Chama</th></tr>
<tr><td><code>aspirar(C)</code> com <code>C = sala</code></td><td><code>aspirar(agente, "sala")</code>: ação</td></tr>
<tr><td><code>recarregar</code></td><td><code>recarregar(agente)</code>: ação</td></tr>
<tr><td><code>agradecer</code> (no <code>dono.asl</code>)</td><td><code>agradecer(agente)</code>: ação</td></tr>
<tr><td><code>... : sujo(C) &amp; tem_bateria &lt;- ...</code></td><td><code>tem_bateria(agente)</code>: condição</td></tr>
</table>
$codigo_executar
$executar_explica

<h1>7. Passo 4: ler os agentes, ligar e rodar</h1>
$codigo_main
$ligar_explica
$rodar
$saida
<p class="junto"><b>Lendo a saída, linha a linha:</b></p>
<table>
<tr><th style="width:9%">Ciclo</th><th>O que aconteceu e por quê</th></tr>
<tr><td>1</td><td>O objetivo inicial <code>+!limpar_casa</code> escolhe o plano 1, que pede
<code>!limpar(sala)</code>. A sala está suja e <code>tem_bateria</code> devolve verdadeiro (30 &gt;=
20): o plano 2 serve e o robô aspira. A bateria cai para 10. Tudo isso no mesmo ciclo, porque só a
ação gasta ciclo.</td></tr>
<tr><td>2</td><td>Agora <code>!limpar(quarto)</code>. O quarto está sujo, mas a bateria é 10: o
plano 2 não serve, o plano 3 serve. O robô recarrega.</td></tr>
<tr><td>3</td><td>O plano 3 pede <code>!limpar(quarto)</code> de novo. Agora a bateria é 100 e o
plano 2 serve: aspira.</td></tr>
<tr><td>4</td><td><code>!limpar(cozinha)</code>: não está suja, então só o plano 4 serve (anota
<code>ja_estava_limpo(cozinha)</code>, sem gastar ciclo). O plano 1 termina mandando
<code>casa_limpa</code> ao dono, que recebe, escolhe o plano dele e agradece.</td></tr>
<tr><td>5</td><td>Ninguém tem mais nada a fazer: <code>rodar</code> para.</td></tr>
</table>
<p>Repare nas crenças do fim: <code>sujo(...)</code> sumiu sozinho (o ambiente parou de
mandar), <code>bateria(80)</code> tem fonte <code>percepcao</code>, e
<code>ja_estava_limpo(cozinha)</code> tem fonte <code>eu</code>.</p>

<h1>8. Olhar dentro do agente</h1>
<p class="junto">Do seu programa dá para ler e mudar o agente a qualquer momento, antes, durante ou depois de
rodar. As perguntas e os fatos são escritos em AgentSpeak, como no <code>.asl</code>. Os valores
nos comentários são os do robô no fim do exemplo:</p>
$codigo_olhar
$olhar_extra
<table>
<tr><th style="width:36%">Método</th><th>Para quê</th></tr>
<tr><td><code>listar_crencas()</code></td><td>todas as crenças, na ordem em que entraram</td></tr>
<tr><td><code>valor("bateria")</code></td><td>o valor de uma crença simples, como <code>carteira(500)</code> → 500</td></tr>
<tr><td><code>consultar("...")</code></td><td>uma pergunta com variáveis; devolve todas as respostas</td></tr>
<tr><td><code>acredita("...")</code></td><td>sim ou não</td></tr>
<tr><td><code>listar_objetivos()</code>, <code>listar_planos()</code></td><td>o que está perseguindo e os planos como texto</td></tr>
<tr><td><code>crer</code>, <code>esquecer</code>, <code>esquecer_todas</code>, <code>dar_objetivo</code></td><td>muda o agente (gera os eventos, como se viesse do <code>.asl</code>); <code>esquecer</code> tira a primeira crença que encaixa, <code>esquecer_todas</code> tira todas</td></tr>
<tr><td><code>adicionar_plano</code>, <code>remover_plano</code>, <code>adicionar_regra</code>, <code>remover_regra</code></td><td>muda os planos e as regras com o agente já rodando; <code>remover_plano</code> aceita o número, o <code>@rótulo</code>, o gatilho ou o plano inteiro</td></tr>
<tr><td><code>contar</code>, <code>pedir</code></td><td>manda mensagem a outro agente (<code>tell</code> e <code>achieve</code>)</td></tr>
</table>

<h1>9. Quando uma ação falha</h1>
<p>Se o método da ação devolve falso, o plano que pediu a ação <b>falha</b>. O agente então procura
um plano para o evento <code>-!objetivo</code> (o "plano de falha"). Para testar, imagine que a porta
do quarto está trancada (<code>aspirar</code> devolve falso para o quarto) e acrescente esta linha
no fim do <code>robo.asl</code>:</p>
$codigo_falha
$saida_falha
<ul>
<li>A ação falha, o agente procura um plano para <code>-!limpar(quarto)</code> e acha o 5.</li>
<li>Depois que o plano de falha termina, <b>quem pediu continua</b>: o plano 1 segue para a
cozinha e ainda avisa o dono.</li>
<li><b>Sem</b> o plano 5, a falha sobe para quem pediu (<code>-!limpar_casa</code>); como
também não há plano para isso, a intenção inteira é abandonada e o dono nunca é avisado.
Com o rastro ligado, aparece <code>ninguem trata -!limpar(quarto)</code> e
<code>intencao abandonada</code>.</li>
</ul>

<h1>10. Mensagens e mundos em tempo real</h1>
<h2>Mandar e receber mensagens</h2>
<p>No <code>.asl</code>: <code>.send(dono, tell, casa_limpa)</code> faz o dono acreditar em
<code>casa_limpa</code>; <code>.send(dono, achieve, g)</code> dá ao dono o objetivo <code>!g</code>;
<code>.send(dono, untell, b)</code> tira a crença; <code>.broadcast(tell, b)</code> manda a todos. Do
programa, use <code>contar</code> e <code>pedir</code> (seção 8).</p>
<p>Toda crença guarda de onde veio: <code>eu</code> (o próprio agente), <code>percepcao</code> (veio do
<code>perceber</code>) ou o nome de quem mandou (<code>robo</code>). No <code>.asl</code>, exija a fonte
com <code>[source(robo)]</code> no gatilho, ou pegue-a numa variável: <code>+pedido(X)[source(A)] &lt;-
.send(A, tell, recebido(X)).</code></p>
<p>A entrega padrão é na memória (os agentes estão no mesmo programa). Se as mensagens têm que ir
pela rede, sobrescreva <code>$entregar_assinatura</code> no seu ambiente; quando a mensagem chegar
do outro lado, chame <code>agente.receber(crenca, remetente)</code>.</p>
<h2>Mundo por turnos x mundo em tempo real</h2>
<p><code>rodar</code> serve quando <b>você</b> simula o mundo (como a casa): um ciclo de cada
agente por vez. Quando o mundo tem o próprio relógio (um jogo, um simulador como o RoboCup),
não use <code>rodar</code>: a cada passo do simulador, guarde o que ele mandou e chame
<code>agente.ciclo()</code>. O agente percebe, pensa e faz no máximo uma ação.</p>
$codigo_tempo_real
<p>O exemplo completo disso é o jogador de futebol (<code>agentes/jogador.asl</code> e
<code>$exemplo_real</code>), que joga no servidor oficial do RoboCup Soccer Simulation 2D (veja
<code>framework_bdi/robocup/README.md</code>). O <code>jogador.asl</code> é o mesmo nas duas
linguagens.</p>

<h1>11. Receita para o seu próprio agente</h1>
<ol>
<li><b>Escreva em português o que o agente faz</b>, como situações: "se X e Y, faço Z".
Cada situação vira um plano.</li>
<li><b>Liste as crenças</b> que o agente precisa para decidir (o que ele percebe e o que ele
anota) e <b>as ações</b> que ele pode fazer no mundo.</li>
<li><b>Escreva o <code>.asl</code></b>: objetivo inicial, um plano por situação, do mais específico
para o mais geral.</li>
<li><b>Crie o ambiente</b>: o estado do mundo nos atributos, <code>perceber</code> devolvendo as
crenças, e <b>um método por ação</b> (e por condição), com o nome que o <code>.asl</code> usa.</li>
<li><b>Ligue e rode</b>: <code>ler_asl</code>, <code>adicionar_agente</code>, <code>rodar</code>, com
o rastro ligado. Erros de nome aparecem já no <code>adicionar_agente</code>.</li>
<li><b>Leia o rastro</b> e olhe dentro do agente (<code>listar_crencas</code>,
<code>consultar</code>). Se um plano não foi escolhido, o problema está no gatilho (nome ou número
de argumentos diferente) ou no contexto.</li>
</ol>
<p class="dica"><b>Para treinar:</b> (a) ponha um quarto cômodo, a <code>varanda</code>, suja (só no
mundo e no plano 1); (b) faça o dono responder com <code>.send(robo, tell, obrigado)</code> e o robô
ir descansar quando receber; (c) faça aspirar gastar mais bateria em cômodos grandes; (d) acrescente
o plano de falha da seção 9 e uma porta trancada. Repare que (a) e (b) mudam só os <code>.asl</code>
e não precisam ser feitos de novo na outra linguagem.</p>

<h1>12. Erros comuns</h1>
<table>
<tr><th style="width:38%">Sintoma</th><th>Causa e solução</th></tr>
$erros
</table>

<h1>13. O que dá para escrever no .asl</h1>
<p>A sintaxe é a do Jason. Um resumo do que o framework entende:</p>
<table>
<tr><th style="width:30%">Onde</th><th>O que aceita</th></tr>
<tr><td>fora dos planos</td><td>crença inicial <code>b(1).</code>; objetivo inicial <code>!g.</code>;
regra <code>pode_pagar(P) :- preco(P, V) &amp; carteira(D) &amp; D &gt;= V.</code>; comentários
<code>// ...</code> e <code>/* ... */</code></td></tr>
<tr><td>gatilho</td><td><code>+b</code>, <code>-b</code>, <code>+!g</code>, <code>-!g</code>, com
<code>[source(F)]</code> opcional; um <code>@rotulo</code> antes, se quiser</td></tr>
<tr><td>contexto</td><td>crenças, regras e condições do ambiente; <code>not</code>, <code>&amp;</code>,
<code>|</code>, parênteses, <code>true</code>; comparações <code>&lt; &lt;= &gt; &gt;= == \\==</code>;
<code>X = conta</code></td></tr>
<tr><td>contas</td><td><code>+ - * /</code>, <code>div</code>, <code>mod</code>,
<code>math.abs</code>, <code>math.min</code>, <code>math.max</code>, <code>math.sqrt</code>,
<code>math.floor</code>, <code>math.ceil</code>, <code>math.round</code></td></tr>
<tr><td>corpo</td><td>ação <code>aspirar(C)</code>; <code>+b</code>, <code>-b</code>,
<code>-+b</code> (troca o valor); <code>!g</code> (subobjetivo), <code>!!g</code> (objetivo novo, em
paralelo); <code>?b(X)</code> (consulta); <code>X = conta</code>; <code>.print(...)</code>,
<code>.send(...)</code>, <code>.broadcast(...)</code>, <code>.drop_intention(g)</code>, <code>.abolish(b)</code>,
<code>.my_name(N)</code>, <code>.fail</code></td></tr>
<tr><td>valores</td><td>nomes (<code>sala</code>), números (<code>20</code>, <code>-1.5</code>), textos
(<code>"oi"</code>), variáveis (<code>C</code>, <code>_</code>)</td></tr>
</table>
<p>Ficam de fora (para o código continuar curto): termos compostos como <code>f(g(x))</code>, listas,
<code>askOne</code>/<code>askAll</code>, <code>.wait</code> e anotações além de <code>source</code>.
Mais detalhes (o ciclo por dentro, os testes, o RoboCup) em <code>framework_bdi/README.md</code>.</p>
</body></html>
""")


def montar(dados, saida, saida_falha, outra):
    arquivo, comentario, linguagem = dados["arquivo"], dados["comentario"], dados["linguagem"]
    preparar = Template(dados["preparar"]).safe_substitute(
        cabecalho=bloco(cabecalho(arquivo), linguagem, "o começo do arquivo"))
    acoes = trecho(arquivo, "ações", comentario) + "\n\n" + trecho(arquivo, "condições", comentario)
    return PAGINA.safe_substitute(
        nome=dados["nome"],
        outra_linguagem=outra,
        caminho_exemplo=dados["caminho_exemplo"],
        saida=bloco(saida, "texto"),
        preparar=preparar,
        passo_a_passo=dados["passo_a_passo"],
        codigo_pelo_codigo=bloco(dados["pelo_codigo"], dados["linguagem"],
                                 "a outra opção: os mesmos agentes montados pelo código"),
        pelo_codigo_extra=dados["pelo_codigo_extra"],
        codigo_robo=bloco((AGENTES / "robo.asl").read_text(encoding="utf-8").strip("\n"), "asl",
                          "agentes/robo.asl"),
        codigo_dono=bloco((AGENTES / "dono.asl").read_text(encoding="utf-8").strip("\n"), "asl",
                          "agentes/dono.asl"),
        codigo_classe=bloco(classe(arquivo, comentario), linguagem, "a classe do mundo"),
        classe_explica=dados["classe_explica"],
        codigo_percepcao=bloco(trecho(arquivo, "percepções", comentario), linguagem,
                               "dentro da classe: o que o agente vê"),
        percepcao_explica=dados["percepcao_explica"],
        codigo_acoes=bloco(acoes, linguagem, "dentro da classe: as ações e a condição"),
        acoes_explica=dados["acoes_explica"],
        codigo_executar=bloco(trecho(arquivo, "só para ver", comentario), linguagem,
                              "dentro da classe (opcional): ver cada ação"),
        executar_explica=dados["executar_explica"],
        codigo_main=bloco(principal(arquivo), linguagem, "ler os agentes, ligar e rodar"),
        ligar_explica=dados["ligar_explica"],
        rodar=dados["rodar"],
        codigo_olhar=bloco(dados["olhar_codigo"], linguagem),
        olhar_extra=dados["olhar_extra"],
        codigo_falha=bloco(PLANO_DE_FALHA, "asl", "plano 5, no fim de robo.asl"),
        saida_falha=bloco(saida_falha, "texto", "a saída com a porta do quarto trancada"),
        entregar_assinatura=dados["entregar_assinatura"],
        codigo_tempo_real=bloco(dados["tempo_real"], linguagem),
        exemplo_real=dados["exemplo_real"],
        erros="\n".join("<tr><td>" + a + "</td><td>" + b + "</td></tr>" for a, b in dados["erros"]),
    )


def achar_navegador():
    for caminho in NAVEGADORES:
        if os.path.exists(caminho) or shutil.which(caminho):
            return caminho
    sys.exit("Não achei o Microsoft Edge nem o Google Chrome para gerar o PDF.")


def html_para_pdf(navegador, texto_html, destino):
    with tempfile.TemporaryDirectory() as pasta:
        pagina = Path(pasta) / "tutorial.html"
        pagina.write_text(texto_html, encoding="utf-8")
        subprocess.run([navegador, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        "--user-data-dir=" + str(Path(pasta) / "perfil"),
                        "--print-to-pdf=" + str(destino), pagina.as_uri()],
                       check=True, capture_output=True)
        # guarda o HTML ao lado, útil para conferir no navegador
        if os.environ.get("GUARDAR_HTML"):
            shutil.copy(pagina, destino.with_suffix(".html"))


def main():
    saida = saida_do_exemplo()
    saida_falha = saida_com_porta_trancada()
    navegador = achar_navegador()
    for dados, outra in ((PYTHON, "C++"), (CPP, "Python")):
        html_para_pdf(navegador, montar(dados, saida, saida_falha, outra), dados["saida_pdf"])
        print("gerado:", dados["saida_pdf"].relative_to(RAIZ))


if __name__ == "__main__":
    main()
