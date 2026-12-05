# Framework BDI: agentes em AgentSpeak, mundo em Python ou em C++

Duas bibliotecas pequenas de agentes **BDI** (crenças, desejos, intenções), no
estilo do Jason, com **a mesma lógica e a mesma API**:

- `python/`: o pacote `bdi` (Python 3.8+, sem dependências);
- `cpp/`: a biblioteca `bdi` (C++17, sem dependências; cabeçalhos em `include/bdi/`, código em `src/`).

A ideia é separar as quatro peças:

| Peça | Onde fica | O que é |
|---|---|---|
| **Agente** | um arquivo `.asl` (AgentSpeak, a sintaxe do Jason) | quem ele é: crenças iniciais, objetivos e planos |
| **Crenças** | dentro do agente | o que ele sabe agora; dá para ler e mudar do seu programa |
| **Planos** | no `.asl` | `+!limpar(C) : sujo(C) & tem_bateria <- aspirar(C).` |
| **Ambiente** | uma classe sua, em Python ou C++ | o mundo: o que o agente vê e o que cada **ação** faz |

As ações e condições do `.asl` são **métodos do ambiente com o mesmo nome**, como
o PLY liga as regras às funções `p_...` ou como a Unity liga um evento a um método,
só que sem prefixo: `aspirar(C)` no `.asl` chama `aspirar(agente, comodo)` na sua classe.

**O mesmo `.asl` roda nas duas linguagens.** A pasta `agentes/` tem os agentes de
todos os exemplos, e cada exemplo em Python e em C++ lê os mesmos arquivos:

| Exemplo | Agentes | Tipo de mundo |
|---|---|---|
| robô de limpeza (o dos tutoriais) | `robo.asl`, `dono.asl` | simulado por você: `ambiente.rodar()` |
| fábrica de sorvete | `sorveteiro.asl`, `estoquista.asl` | simulado por você: `ambiente.rodar()` |
| jogador do RoboCup Soccer Simulation 2D | `jogador.asl` | o servidor manda no tempo: `agente.ciclo()` a cada ciclo dele |

## Em 5 minutos

> **Começando do zero?** Há um tutorial em PDF para cada linguagem, com o robô de
> limpeza montado passo a passo: [python/Tutorial_BDI_Python.pdf](python/Tutorial_BDI_Python.pdf)
> e [cpp/Tutorial_BDI_Cpp.pdf](cpp/Tutorial_BDI_Cpp.pdf). Para gerar os PDFs de novo:
> `python ferramentas/gerar_tutoriais.py` (precisa do `pygments` e do Edge ou do Chrome).

### 1. Rode um exemplo

```bash
# Python
cd framework_bdi/python
python exemplos/robo_limpeza.py

# C++ com CMake
cd framework_bdi/cpp
cmake -B build && cmake --build build
./build/robo_limpeza          # no Visual Studio: build\Debug\robo_limpeza.exe
                              # (com --config Release: build\Release\robo_limpeza.exe)

# C++ sem CMake (g++ ou MinGW), rodando de dentro de cpp/ (é de lá que ele acha ../agentes)
cd framework_bdi/cpp
mkdir build
g++ -std=c++17 -Iinclude src/*.cpp exemplos/robo_limpeza.cpp -o build/robo_limpeza
g++ -std=c++17 -Iinclude src/*.cpp exemplos/robocup.cpp -o build/robocup -lws2_32   # no Linux, sem -lws2_32
```

No Windows com o Visual Studio, há também `cpp/compilar_msvc.bat`. As duas versões
imprimem **exatamente** a mesma saída; `python comparar_saidas.py` confere isso para
os três exemplos.

### 2. Escreva o agente (`agentes/robo.asl`)

```
!limpar_casa.                                           // objetivo inicial

+!limpar_casa
    <- !limpar(sala); !limpar(quarto); !limpar(cozinha);
       .send(dono, tell, casa_limpa).

+!limpar(C) : sujo(C) & tem_bateria <- aspirar(C).              // sujo e com bateria
+!limpar(C) : sujo(C)               <- recarregar; !limpar(C).  // sujo, sem bateria
+!limpar(C)                         <- +ja_estava_limpo(C).     // já estava limpo
```

`sujo(C)` vem da percepção; `tem_bateria` é uma **condição** (um método do ambiente);
`aspirar` e `recarregar` são **ações** (métodos do ambiente).

**Outra opção: montar o agente pelo código**, sem criar o `.asl` antes. O texto de cada
plano é o mesmo AgentSpeak; só muda onde ele fica. O arquivo `.asl` continua sendo o jeito
padrão (dá para editar sem recompilar e serve às duas linguagens), mas para testes, agentes
pequenos ou agentes gerados pelo programa, o código é mais prático:

```python
robo = bdi.Agente("robo", rastro=True)                 # em C++: Agente robo("robo", true);
robo.crer("bateria_minima(20)")                         # crença inicial
robo.adicionar_regra("tem_bateria :- bateria(B) & B >= 20.")
robo.adicionar_plano("+!limpar(C) : sujo(C) & tem_bateria <- aspirar(C).")
robo.adicionar_plano("+!limpar(C) <- +ja_estava_limpo(C).")
robo.dar_objetivo("limpar(sala)")                       # objetivo inicial
robo.adicionar_asl("""
    +!limpar_casa <- !limpar(sala); !limpar(quarto).
""")                                                    # vários de uma vez, como num .asl
robo.salvar_asl("agentes/robo_novo.asl")                # opcional: grava um .asl de verdade
```

Em C++ é igual, com `;` no fim e `R"( ... )"` para o texto de várias linhas. Os métodos
devolvem o próprio agente, então dá para encadear:
`robo.adicionar_plano("...").adicionar_plano("...")`. A conferência das ações no
`adicionar_agente` vale do mesmo jeito, e `salvar_asl` grava um arquivo que o `ler_asl` lê
de volta (útil para montar pelo código e depois usar o mesmo agente na outra linguagem).

### 3. Escreva o mundo

Python: o nome do método é o nome no `.asl`. O primeiro parâmetro é sempre o agente.

```python
import bdi
from bdi import Ambiente, Crenca

class Casa(Ambiente):
    def __init__(self):
        super().__init__()
        self.comodos = {"sala": "sujo", "quarto": "sujo", "cozinha": "limpo"}
        self.bateria = 30

    def perceber(self, agente):                   # o que o agente vê agora
        return [Crenca("sujo", [c]) for c, e in self.comodos.items() if e == "sujo"]

    def aspirar(self, agente, comodo):            # ação aspirar(C)
        if self.bateria < 20:
            return False                          # False = a ação falhou (dispara -!objetivo)
        self.comodos[comodo] = "limpo"
        self.bateria -= 20                        # sem return (None) = deu certo

    def recarregar(self, agente):                 # ação recarregar
        self.bateria = 100

    def agradecer(self, agente):                  # ação do dono.asl
        pass

    def tem_bateria(self, agente):                # condição tem_bateria
        return self.bateria >= 20

robo = bdi.ler_asl("agentes/robo.asl")            # como o pandas.read_csv; o nome vem do arquivo
dono = bdi.ler_asl("agentes/dono.asl")
casa = Casa()
casa.adicionar_agente(robo)                       # confere na hora se cada ação existe
casa.adicionar_agente(dono)
casa.rodar()
```

C++: o C++ não acha um método pelo nome sozinho, então o construtor **registra** cada um.
O tipo de cada parâmetro (`std::string`, `int`, `double` ou `Termo`) diz como converter o
argumento do `.asl`. Devolver `bool` diz se deu certo; `void` = sempre dá certo.

```cpp
#include "bdi/bdi.hpp"
using namespace bdi;

class Casa : public Ambiente {
public:
    std::map<std::string, std::string> comodos = {{"sala", "sujo"}, {"quarto", "sujo"}, {"cozinha", "limpo"}};
    int bateria = 30;

    Casa() {
        acao("aspirar", &Casa::aspirar);
        acao("recarregar", &Casa::recarregar);
        acao("agradecer", &Casa::agradecer);
        condicao("tem_bateria", &Casa::tem_bateria);
    }

    std::vector<Crenca> perceber(Agente&) override {
        std::vector<Crenca> vistas;
        for (const auto& [comodo, estado] : comodos)
            if (estado == "sujo") vistas.push_back(Crenca("sujo", {comodo}));
        return vistas;
    }

    bool aspirar(Agente&, std::string comodo) {
        if (bateria < 20) return false;
        comodos[comodo] = "limpo";
        bateria -= 20;
        return true;
    }
    void recarregar(Agente&) { bateria = 100; }
    void agradecer(Agente&) {}
    bool tem_bateria(Agente&) { return bateria >= 20; }
};

int main() {
    Agente robo = ler_asl("../agentes/robo.asl");
    Agente dono = ler_asl("../agentes/dono.asl");
    Casa casa;
    casa.adicionar_agente(robo);
    casa.adicionar_agente(dono);
    casa.rodar();
}
```

Erros comuns aparecem **antes** de rodar, com o arquivo e a linha do `.asl`:

```
robo.asl:16: a ação aspirr não existe no ambiente Casa (crie o método def aspirr(self, agente, ...))
robo.asl:16: a ação aspirar tem 1 argumento(s) no .asl, mas o método Casa.aspirar não aceita isso
robo.asl:9:10: esperava um valor (número, "texto", Variavel ou nome) (achei '.')
```

(Em C++ as mensagens são as mesmas, sem acentos, e sugerem o `acao("aspirr", &SuaClasse::aspirr)`.)

### 4. Olhe dentro do agente (do seu programa)

Os mesmos nomes nas duas linguagens. As perguntas e os fatos são texto em AgentSpeak.

| Método | Devolve |
|---|---|
| `bdi.ler_asl(caminho, nome=None, rastro=False)` / `ler_asl(caminho, nome = "", rastro = false)` | um `Agente` (nome padrão = nome do arquivo) |
| `ambiente.adicionar_agente(agente)` | põe no mundo e confere as ações |
| `ambiente.criar_agente("robo", "robo.asl")` | atalho: lê, guarda e adiciona |
| `ambiente.agente("robo")` | o agente com esse nome (ou `None` / `nullptr`) |
| `agente.listar_crencas()` | todas as crenças, em ordem (`crenca.fonte`: `eu`, `percepcao` ou quem mandou) |
| `agente.listar_objetivos()` | os objetivos que está perseguindo agora |
| `agente.listar_planos()` | os planos como texto |
| `agente.valor("carteira")` | `carteira(500)` → `500`; `valor("preco", 1)` pega o 2º argumento; `None` / vazio se não há |
| `agente.consultar("preco(X, V) & V > 5")` | todas as respostas: `[{"X": "pao", "V": 7}]` (em C++ `std::vector<Ligacoes>`) |
| `agente.acredita("sujo(_)")` | `True` / `False` (vale para crenças, regras e condições) |
| `agente.crer("carteira(600)")`, `agente.esquecer("carteira(_)")` | muda as crenças (gera `+b` / `-b`); `esquecer` tira a primeira que encaixa |
| `agente.esquecer_todas("sujo(_)")` | tira todas as que encaixam (o `.abolish` do Jason); devolve quantas |
| `agente.dar_objetivo("limpar(sala)")` | novo objetivo `+!limpar(sala)` |
| `agente.contar("dono", "casa_limpa")`, `agente.pedir("caixa", "registrar(pao)")` | `.send` tell / achieve, com a fonte certa |
| `agente.adicionar_plano("...")`, `adicionar_regra("...")`, `adicionar_asl("...")` | monta o agente pelo código (devolvem o agente) |
| `agente.remover_plano(2)`, `remover_plano("pegar_bola")`, `remover_plano("+!limpar(C)")` | tira planos pelo número, pelo `@rótulo`, pelo gatilho ou pelo texto inteiro; devolve quantos |
| `agente.remover_regra("rico")` | tira regras pelo nome da cabeça, pela cabeça ou pelo texto inteiro |
| `agente.para_asl()`, `agente.salvar_asl(caminho)` | o agente como texto `.asl` / grava o arquivo |

Em Python, `print(agente.crencas)` mostra a base inteira, e dá para fazer `for c in agente.crencas`.
Em C++, `std::cout << crenca` e `std::cout << termo` também funcionam.

## O que dá para escrever no `.asl`

A sintaxe é a do Jason (um subconjunto):

```
// comentário                /* comentário de bloco */
carteira(500).                                       // crença inicial
!comprar(pao).                                       // objetivo inicial
pode_pagar(P) :- preco(P, V) & carteira(D) & D >= V. // regra (crença deduzida)

@compra +!comprar(P) : pode_pagar(P) & preco(P, V)
    <- pagar(V);                                     // ação no ambiente
       -+carteira(500 - V);                          // troca carteira(_) pelo valor novo
       .print("comprei ", P);
       .send(caixa, achieve, registrar(P)).
-!comprar(P) <- +sem_dinheiro(P).                    // se comprar falhar
+aviso[source(gerente)] <- ...                       // só se a mensagem veio do gerente
```

| Parte | O que aceita |
|---|---|
| gatilhos | `+b`, `-b`, `+!g`, `-!g`, com `[source(F)]` opcional (`F` pode ser variável) |
| contexto | literais, `not`, `&`, `\|`, `( )`, `true`, `false`, `<`, `<=`, `>`, `>=`, `==`, `\==`, `X = conta` |
| contas | `+ - * /`, `div`, `mod`, `math.abs/min/max/sqrt/floor/ceil/round` |
| corpo | ação, `+b`, `-b`, `-+b`, `!g` (subobjetivo), `!!g` (objetivo em paralelo), `?b` (consulta), `X = conta`, `.print`, `.send(ag, tell\|untell\|achieve, lit)`, `.broadcast(tell, lit)`, `.drop_intention(g)`, `.abolish(b)`, `.my_name(N)`, `.fail`, `true` |
| termos | átomos (`sala`), números (`20`, `-1.5`), textos (`"oi"`), variáveis (`C`, `_`) |

Um literal do **contexto** vale se: (1) há uma crença que encaixa, (2) uma regra com
esse nome vale, ou (3) o ambiente tem uma condição (método) com esse nome que devolve verdadeiro.

## Como o agente pensa (o ciclo)

Cada chamada de `agente.ciclo()` faz, nesta ordem:

1. **Perceber.** Pergunta ao ambiente o que o agente vê. Crença percebida que
   sumiu sai da base (evento `-b`); crença percebida nova entra (evento `+b`).
   Só as crenças com fonte `percepcao` são trocadas: as que o agente criou ou
   recebeu ficam.
2. **Tratar os eventos.** Todos os que estão na fila, do mais antigo ao mais
   novo. Para cada um: os **planos aplicáveis** (mesmo tipo de evento, gatilho
   que encaixa e contexto que vale agora); escolhe **o primeiro**, na ordem do
   `.asl` (por isso o plano mais específico vem antes e o geral por último); e
   cria uma **intenção** com ele.
3. **Agir.** Avança as intenções até fazer UMA ação no ambiente. `+b`, `-b`,
   `!g`, `.send` e os outros rodam na hora e não gastam o ciclo. Um subobjetivo
   `!g` empilha o plano de `g` em cima da mesma intenção, já neste ciclo. A
   intenção que agiu vai para o fim da fila (round-robin): com duas tarefas `a`
   e `b`, as ações saem intercaladas (`a1 b1 a2 b2`).

Por que "uma ação por ciclo"? Porque é assim num simulador de verdade: no
RoboCup o servidor aceita um comando de corpo (`dash`, `turn`, `kick`) a cada
100 ms.

**Falhas.** Se uma ação devolve falso, ou um objetivo não tem plano aplicável,
o objetivo `g` falhou: o agente procura um plano `-!g`. Se não há, a falha
sobe para o objetivo que pediu `g`; se ninguém trata, a intenção é abandonada.
Depois que o plano `-!g` termina, a intenção continua (igual ao Jason).

**Repetir até conseguir.** `+!g <- ...; !g.` é o laço do Jason. Quando `!g`
é o último passo, o plano velho sai da pilha antes do novo entrar, então o laço
pode rodar a partida toda sem a pilha crescer. Um laço só de pensamento
(`+!g <- +b; !g.`) não trava: no máximo 100 passos por ciclo.

`ambiente.rodar()` chama `ciclo()` de cada agente, na ordem em que foram
adicionados, até nenhum ter eventos nem intenções. `ambiente.ciclo_atual` diz em
que ciclo estamos. Com `rastro=True` o agente imprime cada plano escolhido.

## Comunicação

`.send(dono, tell, casa_limpa)` no `.asl` (ou `agente.contar("dono", "casa_limpa")` no
programa) passa por `Ambiente.entregar`. O padrão entrega na memória; sobrescreva para
mandar pela rede. A crença chega com a fonte: `casa_limpa[source(robo)]`, e o plano
`+casa_limpa[source(robo)] <- ...` só aceita mensagens do robô. `achieve` vira um
objetivo novo no outro agente; `untell` tira a crença.

## Os exemplos

**Fábrica de sorvete** (`agentes/sorveteiro.asl`, `agentes/estoquista.asl`). O sorveteiro
percebe `estoque(leite, Q)` e `maquina_livre` / `maquina_ocupada` / `maquina_quebrada`,
e tem um plano para cada estado. A terceira produção quebra a máquina e no quinto
sorvete o leite acaba: o `-!produzir(S)` pede leite ao estoquista, que entrega e avisa.

```
=== Fabrica de sorvete ===
  [sorveteiro] +!fazer_lote -> plano 1
  [sorveteiro] +!produzir(chocolate) -> plano 2
ciclo 1: sorveteiro faz fazer_sorvete(chocolate) -> leite=15 maquina=ocupada
  ...
  [sorveteiro] -!produzir(creme) -> plano 5
  [estoquista] recebeu falta(leite) de sorveteiro
ciclo 9: estoquista faz entregar_leite -> leite=20 maquina=livre
  [sorveteiro] +leite_entregue -> plano 6
ciclo 11: sorveteiro faz fazer_sorvete(creme) -> leite=15 maquina=ocupada
=== Fim: 12 ciclos, 5 sorvetes ===
```

**Jogador do RoboCup Soccer Simulation 2D** (`agentes/jogador.asl`). A biblioteca não
sabe nada de futebol: tudo do RoboCup está na classe `CampoRoboCup` do exemplo.

| O que o RoboCup tem | Como vira BDI |
|---|---|
| `(see ...)` com a bola e o gol | `perceber` devolve `bola(Dist, Dir)`, `bola_no_pe`, `gol(Dist, Dir)` |
| um comando de corpo a cada 100 ms | os métodos `correr(P)` → `(dash P)`, `girar(A)` → `(turn A)`, `chutar(P, A)` → `(kick P A)` |
| `(sense_body ...)` no começo de cada ciclo | o programa chama `jogador.ciclo()` |
| `(say "...")` / `(hear ... our 7 "...")` | `entregar` sobrescrito manda `say`; o `hear` de um colega vira `agente.receber(crenca, "jogador7")` |

```
!jogar.
+!jogar : bola_no_pe & gol(_, A)        <- chutar(100, A); !jogar.
+!jogar : bola_no_pe                    <- girar(60); !jogar.      // procura o gol
+!jogar : bola(_, A) & math.abs(A) > 15 <- girar(A); !jogar.       // vira para a bola
+!jogar : bola(_, _)                    <- correr(80); !jogar.     // vai até a bola
+!jogar                                 <- girar(60); !jogar.      // procura a bola
+bola_no_pe <- .send(time, tell, tenho_bola).                      // avisa (vira "say")
```

**Para ver uma partida de verdade** (servidor oficial rcssserver + a janela
rcssmonitor, no Windows pelo WSL ou no Linux), siga [robocup/README.md](robocup/README.md).
Sem Linux, dá para testar com `ferramentas/servidor_robocup_falso.py` (o mesmo protocolo
UDP, sem relógio, partida sempre igual):

```bash
python ferramentas/servidor_robocup_falso.py --ciclos 400     # num terminal
python python/exemplos/robocup.py --rastro                    # em outro
```

Isto é um ponto de partida, não um time competitivo. Para um time de verdade, o
caminho comum é usar o modelo do mundo e as habilidades de uma base pronta (como a
helios-base, em C++) e deixar o BDI decidir *o quê* fazer, com crenças de alto nível
(`tenho_a_bola`, `companheiro_livre(N)`...) e ações que chamam essas habilidades.

## Por baixo: planos como objetos (sem AgentSpeak nenhum)

Além das duas opções acima (arquivo `.asl` ou texto AgentSpeak pelo código), dá para montar
os planos como objetos em Python ou C++, para quem precisar:
`Plano("+!", Crenca("sair"), contexto, [fazer("andar", ["rua"]), alcancar("sair")])`,
com o contexto sendo uma função `(crencas, ligacoes) -> ligacoes ou None`. Os passos
são `fazer`, `crer`, `esquecer`, `alcancar`, `desistir`, `contar_para` e `interno`. Os
testes em `python/tests/test_bdi.py` e `cpp/testes/testes.cpp` usam esse jeito.

## Testes

```bash
cd framework_bdi/python && python -m pytest            # o ciclo (test_bdi.py) e o .asl (test_asl.py)
cd framework_bdi/cpp && ./build/testes                  # os mesmos casos (ou: ctest --test-dir build)
python framework_bdi/comparar_saidas.py                 # os três exemplos, Python x C++
```

## Onde está cada coisa

| Arquivo (Python / C++) | Conteúdo |
|---|---|
| `agentes/*.asl` | os agentes dos exemplos (os mesmos nas duas linguagens) |
| `bdi/asl.py` / `include/bdi/asl.hpp` + `src/asl.cpp` | o leitor de `.asl`: `ler_asl`, `ler_texto`, `ler_literal`, `ErroASL` |
| `bdi/crencas.py` / `crencas.hpp` + `crencas.cpp` | `Crenca`, `unificar`, `BaseDeCrencas` (em C++ também `Termo` e `Ligacoes`) |
| `bdi/planos.py` / `planos.hpp` + `planos.cpp` | `Evento`, `Passo`, `Plano`, `sempre` |
| `bdi/agente.py` / `agente.hpp` + `agente.cpp` | `Agente`, o ciclo e os métodos de olhar/mudar o agente |
| `bdi/ambiente.py` / `ambiente.hpp` + `ambiente.cpp` | `Ambiente` (ações e condições por nome, `perceber`, `entregar`, `rodar`) |
| `exemplos/robo_limpeza`, `sorveteria`, `robocup` (`.py` / `.cpp`) | os três mundos |
| `Tutorial_BDI_Python.pdf` / `Tutorial_BDI_Cpp.pdf` | o passo a passo (gerado por `ferramentas/gerar_tutoriais.py`) |
| `ferramentas/servidor_robocup_falso.py` | servidor de teste com o protocolo do RoboCup |
| `robocup/` | guia e scripts para instalar e rodar o servidor oficial |
| `comparar_saidas.py` | roda os três exemplos nas duas linguagens e compara |

## Limites (de propósito, para o código continuar curto)

- Os argumentos são átomos, números, textos ou variáveis; não há termos compostos (`f(g(x))`) nem listas.
- Anotações só `[source(F)]`; sem `askOne`/`askAll`, sem `.wait`, sem planos com `<-` vazio de gatilho `^`.
- A crença percebida/recebida não tem variáveis; a unificação é de um lado só (padrão → fato).
- Em C++ o `Ambiente` guarda o endereço dos agentes: o agente precisa existir enquanto o ambiente roda
  (ou use `ambiente.criar_agente(...)`, que guarda o agente lá dentro).
- O exemplo do RoboCup foi testado no rcssserver 19 e no servidor falso; o `hear` de colegas ainda não.
