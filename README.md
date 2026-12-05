# Engine2D + AgentDSL

Uma engine de jogos 2D/3D em Python + OpenGL e uma linguagem de agentes BDI (inspirada em AgentSpeak/Jason)
com compilador próprio, juntas em jogos completos. Trabalho único de duas disciplinas de Engenharia de
Computação (FHO):

| Disciplina | Parte | Onde |
|---|---|---|
| **Computação Gráfica** | **Engine2D**: GameObjects e componentes, renderização em lote/atlas, view frustum culling, luz 2D com sombras, física com grade espacial, editor visual e modo 3D com sombras por stencil | `engine2d/`, `editor_visual/` |
| **Teoria da Computação e Compiladores** | **AgentDSL**: lexer, parser LL(1), análise semântica com tipos e interpretador BDI (crenças → eventos → planos → intenções) | `agentdsl/`, [GRAMATICA.md](GRAMATICA.md) |

![Fábrica de Sorvete, fase 13: quatro robôs trabalhando, com o painel Mentes aberto](docs/apresentacao/mentes_secoes.png)

> A engine não sabe o que é uma crença ou um plano, e a DSL não sabe o que é OpenGL. As duas se encontram
> num único arquivo: `agentdsl/componente.py` (`ServicoAgentes` e `ComportamentoAgente`).

## Sumário

- [Começando](#começando)
- [Os jogos](#os-jogos)
- [Fábrica de Sorvete: aprender BDI jogando](#fábrica-de-sorvete-aprender-bdi-jogando)
- [AgentDSL](#agentdsl)
- [Engine2D](#engine2d)
- [Editor e projetos](#editor-e-projetos)
- [Testes e medições](#testes-e-medições)
- [Documentação](#documentação)
- [Estrutura do repositório](#estrutura-do-repositório)
- [Créditos](#créditos)

## Começando

Precisa de Python 3.11+ e de uma placa de vídeo com OpenGL 3.3.

```powershell
pip install -r requirements.txt
```

| Para | Comando |
|---|---|
| jogar (menu com todos os jogos) | `python jogar.py` |
| rodar um jogo direto | `python rodar.py ProjetoSorveteria` |
| ver a Fábrica de Sorvete jogando sozinha, da fase 1 à 13 | `python demo_sorveteria.py` |
| abrir o editor | `python editor.py` |
| demo do modo 3D | `python demo_3d.py` |
| rodar os testes | `python -m pytest` |

Os jogos abrem em tela cheia (`--janela` abre numa janela). Novo na engine? O [TUTORIAL.md](TUTORIAL.md)
refaz do zero um jogo pequeno pelo editor, passo a passo.

## Os jogos

Todos são projetos do editor (abrem pela tela inicial ou com `python editor.py <pasta>`) e todos usam a AgentDSL.

| Jogo | Gênero | O que a AgentDSL controla |
|---|---|---|
| **Fábrica de Sorvete v2** (`ProjetoSorveteria/`) | jogo de programação em fases | **o jogador programa os robôs.** 13 fases que ensinam BDI uma ideia por vez (detalhes abaixo) |
| **Arena dos Sobreviventes** (`ProjetoArena/`) | sobrevivência contra hordas | 16 tipos de inimigo com herança (slime que se divide, aranha que dá bote, mímico que foge...), 2 chefes com 2 fases, 6 armas que sobem de nível e 3 diretores de ondas; até 700 inimigos vivos |
| **Defesa da Base** (`ProjetoTorres/`) | tower defense | 7 inimigos que se dividem ao morrer, 4 torres com 3 níveis, 15 ondas e modo infinito |
| **Navinha** (`ProjetoNavinha/`) | shoot 'em up | 3 setores com 18 ondas e 3 chefes, 14 tipos de inimigo, luzes e sombras 2D, partículas |
| **Pulo Verde** (`ProjetoPlataforma/`) | plataforma | inimigos (slime, caracol, abelha, sapo), blocos "?" e o agente da fase; física com gravidade e plataformas atravessáveis |
| **Cristais de Aurel** (`ProjetoRPG/`) | RPG de turnos no modo 3D | 8 monstros e um chefe com 2 fases: os planos escolhem a ação de cada turno (atacar o mais fraco, carregar um golpe, se curar, chamar reforços, fugir) |
| **Fábrica de Sorvete v1** (`ProjetoSorveteriaV1/`) | jogo de programação | a primeira versão: janelas de código flutuantes, etapas que podem falhar (`+!g`/`-!g`) e árvore de desbloqueios |
| **Coletor de Moedas** (`ProjetoExemplo/`) | exemplo do tutorial | zumbis e ondas; mostra como criar uma ação nova para a DSL em Python (`@acao_dsl`) |

## Fábrica de Sorvete: aprender BDI jogando

Cada fase tem uma lição, um objetivo (dinheiro no caixa, às vezes com tempo) e uma janela de código por robô.
O jogador escreve os planos na AgentDSL, aperta **Executar** (Ctrl+Enter) e os robôs passam a atender os
clientes sozinhos. Os comandos levam tempo e as intenções são intercaladas, como num agente BDI de verdade.

| Fases | Ideia nova |
|---|---|
| 1–3 | plano (`+!atender <- ...`), repetição pelo próprio objetivo, falha e recuperação (`-!g`) |
| 4–6 | percepções e variáveis, vários planos com contexto, crenças próprias (`+b`, `-b`) |
| 7–8 | dois robôs: `contar` e `desmentir`; linha de produção |
| 9–10 | `enquanto` (o cliente vai embora e o robô larga o plano), `[fonte(F)]` e `desistir` (o cliente muda de ideia) |
| 11–12 | regras `:-` (quem está livre?), `consultar` e um gerente |
| 13 | quatro robôs usando tudo ao mesmo tempo |

**Painel Mentes (F2)**: mostra, ao vivo, a cabeça de cada robô. Ali aparecem as **crenças** separadas pela
origem (o que ele *vê*, o que *guardou*, o que *contaram* e quem contou), o que ele *deduz* pelas regras, cada
intenção com a ação de agora e as próximas, e os últimos pensamentos. Cada seção recolhe com um clique no
título. A janela se arrasta e muda de tamanho, e clicar num robô no mundo abre a mente dele.

**Para apresentar**:
- **Solução** escreve e roda a solução da fase, e já libera a próxima.
- `<` `>` no topo (ou PageUp/PageDown) passam de fase.
- `||` pausa a fábrica e os robôs.
- x1/x2/x4 mudam a velocidade.
- As soluções também estão em `ProjetoSorveteria/Solucoes/`.

## AgentDSL

Uma linguagem orientada a eventos no espírito do AgentSpeak(L)/Jason. Um agente tem **crenças** (fatos),
reage a **eventos** (`+b`/`-b` quando uma crença muda, `+!g` quando adota um objetivo, `-!g` quando o objetivo
falha) com **planos** `evento : contexto <- corpo.` e executa as **intenções** intercaladas.

```
// Fábrica de Sorvete, fase 11 (janela do robo4, o confeiteiro).
+base_pronta(N, T) <- -base_pronta(N, T); !confeitar(N, T).        // reage a uma crença nova
+!confeitar(N, T) <- pegar(bancada2); !cobrir(T); deixar(bancada3); contar(robo1, pronto(N)).
-!confeitar(N, _T) : esperando(N) <- jogar_fora; contar(robo1, refazer(N)).   // falhou: avisa
-!confeitar(_N, _T) <- jogar_fora.
+!cobrir(nada) <- verdadeiro.                                       // vários planos: o contexto escolhe
+!cobrir(T) <- adicionar_cobertura(T).
```

```
// Arena dos Sobreviventes: cada zumbi que nasce é uma instância com suas próprias crenças.
modelo zumbi {
    nasceu.  vida(10).  dano(8).  xp(1).
    +nasceu <- perseguir(jogador, 75).
    +atingido(D) : vida(V) & V > D  <- -+vida(V - D); piscar.
    +atingido(_D) : xp(X)           <- soltar_xp(X); morrer.
}
modelo corredor : zumbi {            // herança: muda só os números
    vida(7).
    +nasceu <- perseguir(jogador, 140).
}
```

| Recurso | Na linguagem |
|---|---|
| crenças, regras e negação por falha | `estoque(leite, 20).`, `livre(R) :- robo(R) & nao ocupado(R).` |
| eventos e planos com contexto | `+maquina_quebrada <- chamar_manutencao.` · `+!produzir : maquina_livre <- ...` |
| objetivos e recuperação | `!g` (realizar), `-!g` (plano de falha), subobjetivos no corpo |
| comunicação | `contar`, `desmentir`, `consultar`, com a fonte guardada em `[fonte(F)]` |
| intenções | condições de manutenção `enquanto`, `desistir`, várias intenções intercaladas |
| reuso | `modelo` (tipo com instâncias) × `agente` (único), herança entre modelos |

**O compilador**:

| Fase | Arquivo | Destaques |
|---|---|---|
| Léxico | `lexer.py` | escrito à mão (AFD, maior lexema), linha:coluna, recuperação de erro |
| Sintático | `parser.py` | descendente recursivo LL(1), uma função por não terminal, modo pânico (vários erros por execução); `parser_ply.py` é a mesma gramática em PLY, para comparar |
| AST | `ast.py` | `python -m agentdsl ast arquivo.agt` imprime a árvore |
| Semântico | `semantica.py` | tabela de símbolos com escopos, herança, ligação de variáveis, inferência e checagem de tipos, sugestões "quis dizer...?" |
| Execução | `interpretador.py` | fila de eventos, unificação, contexto com backtracking, seleção de planos, intenções com pilha de quadros, erros isolados por agente |
| Integração | `componente.py` | ações viram métodos do GameObject; o jogo vira percepções (crenças que entram e saem) |

Gramática em EBNF, tokens, regras semânticas e semântica de execução: **[GRAMATICA.md](GRAMATICA.md)**.
Para checar um arquivo: `python -m agentdsl verificar arquivo.agt`.

## Engine2D

```python
from engine2d import Motor, Cena, Componente, SpriteRenderer, CorpoRigido, Colisor

class Jogador(Componente):
    CAMPOS = {"velocidade": "float"}        # aparece e é editável no Inspector
    velocidade = 200.0

    def iniciar(self):                      # antes do primeiro quadro
        self.rb = self.obter(CorpoRigido)

    def atualizar(self, dt):                # todo quadro
        dx, dy = self.motor.entrada.direcao_wasd()
        self.rb.vx, self.rb.vy = dx * self.velocidade, dy * self.velocidade

    def ao_entrar_colisao(self, outro):
        print("encostou em", outro.gameobject.nome)

cena = Cena()
cena.criar("jogador", 640, 360, componentes=[
    SpriteRenderer(imagem="kenney_shooter/PNG/Survivor 1/survivor1_gun.png"),
    CorpoRigido(), Colisor(raio=18), Jogador()])
Motor(pasta_assets="assets").executar(cena)
```

| Peça | O que faz | Arquivo |
|---|---|---|
| `GameObject`, `Transform` | objeto da cena e pose local; mundo = pai ∘ local | `objeto.py` |
| `Componente` | `iniciar`, `atualizar`, `atualizar_tardio`, `ao_entrar_colisao`, `desenhar_ui`, `ao_destruir` | `objeto.py` |
| `Cena` | `encontrar`, `instanciar`, prefabs, cena salva em JSON | `cena.py` |
| `SpriteRenderer`, `CorpoRigido`, `Colisor`, `Animador`, `Luz2D`, `EmissorParticulas`, `MapaTiles` | desenho, física, animação, luz, partículas, mapas | `componentes.py` |
| `Fisica` | gravidade, grade espacial, MTV, gatilhos, camadas, raios | `fisica.py` |
| `CamadaUI` | interface em modo imediato: texto, barras, botões, janelas | `ui.py` |

**Renderização**:
- **Modos de desenho**: `individual` (1 draw call por sprite), `lote` (instancing), `lote_agrupado` (por textura) e `lote_atlas` (a cena inteira em 1 draw call). Até 8 texturas ligadas ao mesmo tempo num lote.
- **View frustum culling**: cada sprite vira um círculo envolvente testado contra o retângulo da câmera, vetorizado no NumPy. Uma passada por quadro monta pose, cor, região e textura de todos os sprites.
- **Iluminação 2D**: mapa de luz num FBO RGBA16F; luzes de ponto e cone por mistura aditiva; **volumes de sombra 2D** no stencil; o fragment shader multiplica cada pixel pela luz.
- **Tela cheia**: o jogo é desenhado num FBO na resolução dele e ampliado para o monitor mantendo a proporção.

**Modo 3D** (`engine2d/tres_d/`, `python demo_3d.py`):
- Mundo de blocos em pedaços com uma malha cada, e personagens em **billboards** cilíndricos.
- **Frustum culling por AABB**: os planos saem da matriz viewproj (Gribb e Hartmann) e o teste usa o vértice positivo (Assarsson e Möller).
- **Stenciled shadow volumes** com z-pass ou z-fail (Heidmann, Carmack, Everitt e Kilgard). O modo automático escolhe o mais barato que dá certo.

## Editor e projetos

`python editor.py` abre o editor visual. Na tela inicial dá para abrir um projeto ou criar um novo.

| Painel | Como usar |
|---|---|
| Hierarchy | clique seleciona · arraste um objeto sobre outro e ele vira filho · botão direito cria, renomeia ou exclui |
| Scene | W/E/R movem, giram e escalam · botão do meio arrasta · roda dá zoom · F foca |
| Inspector | edite os campos (clique e digite, ou arraste sobre o nome) · **Adicionar Componente** |
| Project | botão direito → **Criar → Script** · clique duplo abre no VS Code; o editor recarrega ao salvar |
| Console | erros dos scripts e os `print()` do jogo |
| **► Play** (Ctrl+P) | roda a cena atual · Ctrl+S salva · Ctrl+Z/Ctrl+Y desfaz e refaz · Ctrl+D duplica |

```
MeuJogo/
  projeto.json          nome, cena inicial, tamanho da janela
  Assets/
    Cenas/*.cena        cenas (JSON)
    Scripts/*.py        componentes do jogo (um script pode importar outro do mesmo projeto)
    Sprites/*.png       imagens (arraste do Windows para dentro do editor)
    Prefabs/*.prefab    objetos prontos
    Agentes/*.agt       comportamentos na AgentDSL
```

Dentro dos jogos, **F1** abre um inspetor de depuração (Hierarquia, Inspector com as crenças dos agentes,
Play/Pause/Passo) e **F2** abre o painel Mentes.

## Testes e medições

```powershell
python -m pytest
```

São 232 testes: léxico, parser, semântica e erros de compilação, BDI e intenções, comunicação, física,
editor, modo 3D e as 13 fases da Fábrica jogadas com as soluções. Os benchmarks gravam CSVs e gráficos em `resultados/`:

| Script | Mede |
|---|---|
| `benchmark_engine.py` | modos de desenho, culling e física |
| `benchmark_capacidade.py` | quantos sprites e partículas cabem a 60 FPS |
| `benchmark_arena.py` | inimigos com agente da DSL + física |
| `benchmark_3d.py` | culling por AABB, volumes de sombra, lâmpadas, billboards |
| `benchmark_dsl.py` | velocidade do front-end e do interpretador, concisão contra Python |

<details>
<summary><b>Resultados</b> (AMD Radeon Vega 8 integrada, Python 3.13)</summary>

**Modos de desenho**: ms por quadro, 1280×720, sprites animados, sem vsync, com `glFinish`.

| sprites | individual | lote | lote_agrupado | lote_atlas |
|---:|---:|---:|---:|---:|
| 1 000 | 33,3 | 41,2 | 8,1 | 8,2 |
| 5 000 | 153 | 187 | 27,8 | 25,3 |
| 20 000 | 596 | 746 | 116 | 118 |

O custo é dominado pelas chamadas OpenGL feitas do Python (~30 µs por draw call). Agrupar por textura ou
usar atlas é ~5× mais rápido; a resolução quase não muda o tempo (o gargalo é a CPU).

**View frustum culling**: 20 000 sprites num mundo de N×N telas.

| mundo | sem culling | com culling | descartados |
|---|---:|---:|---:|
| 1×1 | 108,8 ms | 142,2 ms | 0 % |
| 2×2 | 98,7 ms | 81,4 ms | 73 % |
| 4×4 | 101,0 ms | 69,1 ms | 93 % |
| 8×8 | 100,6 ms | 66,8 ms | 98 % |

**Física** (grade espacial):

| objetos | pares testados | força bruta | redução | ms física |
|---:|---:|---:|---:|---:|
| 100 | 87 | 4 950 | 57× | 2,1 |
| 500 | 453 | 124 750 | 275× | 9,6 |
| 2 000 | 1 976 | 1 999 000 | 1 012× | 43,8 |

**Capacidade**: com o lote corrigido, 1 000 sprites passaram de 11 para 69 FPS (1 001 → 2 draw calls).
São ~10 mil partículas a 70 FPS. Na Arena, 500 inimigos com agente rodam a ~33 FPS.

**Modo 3D**, frustum culling por AABB:

| pedaços | triângulos | sem culling | com culling | descartados |
|---:|---:|---:|---:|---:|
| 4 | 8 mil | 5,2 ms | 5,9 ms | 0 % |
| 64 | 96 mil | 10,4 ms | 8,6 ms | 43 % |
| 250 | 409 mil | 27,5 ms | 11,9 ms | 79 % |
| 982 | 1 445 mil | 82,7 ms | 15,3 ms | 93 % |

Volumes de sombra com 1 000 caixas: z-pass 11,8 ms e z-fail 15,2 ms; com 8 000 caixas, 37,1 e 56,5 ms.

**AgentDSL**:

| medida | valor |
|---|---|
| front-end, 1 000 agentes (116 mil tokens) | léxico 707 ms · sintático 175 ms · semântico 81 ms |
| interpretador | 178–217 mil eventos/s |
| concisão (`zumbi` + `atirador`) | DSL 23 linhas / 217 tokens · Python 61 linhas / 382 tokens (`comparacao/`) |

</details>

## Documentação

| Documento | Conteúdo |
|---|---|
| [GRAMATICA.md](GRAMATICA.md) | a AgentDSL completa: EBNF, tokens, semântica, ciclo de raciocínio |
| [TUTORIAL.md](TUTORIAL.md) | o editor passo a passo, refazendo um jogo do zero |
| [docs/AgentDSL_explicada.pdf](docs/AgentDSL_explicada.pdf) | a linguagem e o BDI explicados com a Fábrica de Sorvete |
| [docs/Engine2D_explicada_do_zero.pdf](docs/Engine2D_explicada_do_zero.pdf) | a engine explicada desde o começo |
| [docs/Guia_Engine2D_AgentDSL.pdf](docs/Guia_Engine2D_AgentDSL.pdf) | guia geral do projeto |
| [artigos/](artigos/) | os artigos de Compiladores e de Computação Gráfica (PDF e fontes LaTeX) |

## Estrutura do repositório

```
engine2d/            engine: objetos, cena, render, física, UI, editor de depuração, tres_d/ (modo 3D)
editor_visual/       o editor (Hierarchy, Scene, Inspector, Project, Console)
agentdsl/            linguagem: lexer, parser, semântica, interpretador, ponte com a engine, painel Mentes
Projeto*/            os jogos (projetos do editor)
tests/               testes (pytest)
benchmark_*.py       medições → resultados/
docs/, artigos/      documentação e artigos
gerar_*.py, montar_*.py   scripts que geram assets e montam projetos pelo editor
```

## Créditos

Arte: [Kenney](https://kenney.nl) (*Top-down Shooter*, *Tower Defense*, *Tiny Dungeon*, *Particle Pack*,
*New Platformer Pack*, *Space Shooter Redux* e outros), licença CC0. Alguns efeitos (`anel.png`, `brilho.png`,
`sombra.png`) são gerados por código.
