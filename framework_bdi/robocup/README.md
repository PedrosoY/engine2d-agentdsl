# RoboCup 2D com o framework BDI: passo a passo

Este guia leva do zero até ver uma partida do **RoboCup Soccer Simulation 2D**
na tela, com jogadores feitos com o framework BDI (`framework_bdi/`), em
Python ou em C++. Leva uns 20 minutos, a maior parte esperando downloads.

- **Windows:** passos 1 a 5 (usa o WSL, o Linux que roda dentro do Windows).
- **Linux (Ubuntu):** pule para o passo 3.

## O que vai ser instalado

| Peça | O que é | Onde fica |
|---|---|---|
| WSL + Ubuntu | um Linux rodando dentro do Windows, como um programa | Windows |
| rcssserver | o servidor oficial do RoboCup 2D: a física e o juiz | `C:\robocup\rcssserver` |
| rcssmonitor | a janela que desenha o campo | `C:\robocup\rcssmonitor` |
| jogador em C++ | `framework_bdi/cpp/exemplos/robocup.cpp` compilado para Linux | `C:\robocup\jogador_cpp` |
| jogador em Python | `framework_bdi/python/exemplos/robocup.py` (não precisa compilar) | no repositório |

O Windows não é alterado: o Ubuntu é um programa que abre numa janela, e tudo o
que é compilado fica em `C:\robocup`. Para desfazer: `wsl --unregister Ubuntu`
e apagar a pasta `C:\robocup`.

## Passo 1 (Windows): instalar o WSL e o Ubuntu

No **cmd** ou no **PowerShell como administrador**:

```
wsl --install -d Ubuntu
```

Se ele disser que as alterações só terão efeito depois de reiniciar,
**reinicie o computador** e rode o mesmo comando de novo (sem administrador).

No fim, o Ubuntu pede um **nome de usuário** (minúsculas, sem espaço) e uma
**senha** (nada aparece enquanto você digita; é normal). Essa senha é sua: não
mande para ninguém. Quando aparecer algo como `pedro@PC:~$`, pode fechar.

Se aparecer *"a virtualização não está habilitada"*: ligue a virtualização
(AMD-V/SVM ou Intel VT-x) na BIOS/UEFI do computador e tente de novo.

## Passo 2 (Windows): onde está o repositório

Os comandos abaixo usam o caminho do repositório **visto pelo Linux**: o
`C:\` do Windows é `/mnt/c/` no Ubuntu. Exemplo: se o repositório está em
`C:\Users\ana\engine2d-agentdsl`, no Linux ele é
`/mnt/c/Users/ana/engine2d-agentdsl`. Nos exemplos abaixo, troque
`REPO` por esse caminho.

## Passo 3: instalar o servidor e o monitor (uma vez só)

**Windows** (cmd ou PowerShell, não precisa de administrador nem da senha do Linux):

```
wsl -d Ubuntu -u root bash REPO/framework_bdi/robocup/instalar.sh
```

**Linux:**

```
sudo bash REPO/framework_bdi/robocup/instalar.sh ~/robocup
```

O script ([instalar.sh](instalar.sh)) faz tudo:

1. instala os pacotes (compilador, CMake, flex, bison, Boost, Qt5, git);
2. baixa o rcssserver e o rcssmonitor oficiais (github.com/rcsoccersim);
3. aplica dois ajustes para compilar em sistemas novos (veja "Problemas comuns");
4. compila o servidor, o monitor e o jogador em C++.

Demora alguns minutos. Termina com `Pronto.`. Pode rodar de novo sem medo:
o que já foi baixado ou compilado é aproveitado.

## Passo 4: ver uma partida

**Windows:** dois cliques em `framework_bdi\robocup\RoboCup.bat`, ou no cmd:

```
REPO\framework_bdi\robocup\RoboCup.bat
```

**Linux:**

```
PASTA=~/robocup bash REPO/framework_bdi/robocup/partida.sh
```

Abre a janela do campo com **Capivaras x Rivais**, um jogador de cada lado,
os dois com o mesmo agente BDI. O juiz dá o pontapé inicial sozinho alguns
segundos depois de os times entrarem. Para encerrar, feche a janela do campo
(o servidor e os jogadores param junto).

| Comando | O que faz |
|---|---|
| `RoboCup.bat` | 1 jogador por time, em Python |
| `RoboCup.bat 3` | 3 jogadores por time |
| `RoboCup.bat 1 c++` | as Capivaras usam o jogador em C++ |

No Linux, o mesmo com `bash partida.sh 3` ou `bash partida.sh 1 c++`.

## Passo 5: ver o que o jogador está pensando

Sem janela, mostrando cada comando e cada fala do juiz:

```
wsl -d Ubuntu -u root bash REPO/framework_bdi/robocup/teste_sem_janela.sh 30
wsl -d Ubuntu -u root bash REPO/framework_bdi/robocup/teste_sem_janela.sh 30 c++
```

Sai algo assim:

```
entrou no time Capivaras, lado l, camisa 1
juiz: play_on
ciclo 52: (turn 31)
ciclo 53: (dash 80)
...
ciclo 75: (kick 100 -24)
juiz: kick_in_r
```

Para ver também os planos escolhidos, rode o jogador com `--rastro`
(`[jogador] +!jogar -> plano 3`).

## Como o jogador funciona

A biblioteca BDI não sabe nada de futebol. Tudo do RoboCup está na classe
`CampoRoboCup` do exemplo, que é um `Ambiente` como o da sorveteria:

| O que o RoboCup tem | Como vira BDI |
|---|---|
| a cada ciclo (100 ms) o servidor manda `(sense_body ...)` | o programa chama `jogador.ciclo()`; o agente faz no máximo **uma** ação |
| `(see ...)` com a bola e o gol | `perceber` devolve as crenças `bola(Dist, Dir)`, `bola_no_pe`, `gol(Dist, Dir)` |
| comandos `dash`, `turn`, `kick` | as ações do `.asl` são métodos do ambiente: `correr(P)`, `girar(A)`, `chutar(P, A)` |
| `(say "...")` e `(hear ... our 7 "...")` | `entregar` (sobrescrito) manda `say`; o `hear` de um colega vira `agente.receber(crenca, "jogador7")` |
| `(hear ... referee play_on)` | o jogador imprime `juiz: play_on` |

O jogador está em AgentSpeak, em [agentes/jogador.asl](../agentes/jogador.asl): o
mesmo arquivo é lido pela versão em Python e pela em C++.

```
!jogar.
+!jogar : bola_no_pe & gol(_, A)        <- chutar(100, A); !jogar.
+!jogar : bola_no_pe                    <- girar(60); !jogar.      // procura o gol
+!jogar : bola(_, A) & math.abs(A) > 15 <- girar(A); !jogar.       // vira para a bola
+!jogar : bola(_, _)                    <- correr(80); !jogar.     // vai até a bola
+!jogar                                 <- girar(60); !jogar.      // procura a bola
+bola_no_pe <- .send(time, tell, tenho_bola).                      // avisa (vira "say")
```

Um cuidado que só aparece no servidor real: a visão (`see`) chega a cada
150 ms, mas o corpo age a cada 100 ms. Por isso o ambiente corrige de cabeça a
direção da bola e do gol depois de `girar`, e esquece a bola depois de
`chutar`. Sem isso, o jogador age com informação velha: gira duas vezes e
passa do ponto, ou chuta duas vezes.

## Mudando o jogador

Os planos ficam em [agentes/jogador.asl](../agentes/jogador.asl); o mundo (o que o
jogador vê e o que cada ação manda ao servidor) fica em
[robocup.py](../python/exemplos/robocup.py) e [robocup.cpp](../cpp/exemplos/robocup.cpp).
Ideias para começar:

- **Correr mais devagar perto da bola:** antes do plano do `correr(80)`, escreva
  `+!jogar : bola(D, _) & D < 5 <- correr(40); !jogar.` (só no `.asl`, sem recompilar).
- **Goleiro e atacante:** um `goleiro.asl` e um `atacante.asl`, e um argumento
  `--papel` no `main` que escolhe qual arquivo o `ler_asl` lê.
- **Usar o recado do colega:** um plano `+tenho_bola[source(A)] <- .drop_intention(jogar); !apoiar.`
- **Ação nova:** um método novo no `CampoRoboCup` (em C++, registre no construtor com
  `acao("nome", &CampoRoboCup::nome)`) e já dá para usar no `.asl`.
- **Posição inicial por camisa:** hoje todos fazem `(move -10 0)` em
  `entrar_em_campo`. A camisa vem na resposta do `init`.

Mudar só o `.asl` não precisa compilar nada. Depois de mudar o C++, rode o
`instalar.sh` de novo para recompilar o jogador (ele só recompila o que mudou).

Para testar sem o servidor oficial (até no Windows puro), há o
[servidor falso](../ferramentas/servidor_robocup_falso.py): mesmo protocolo,
física simples, sem relógio. Com ele a partida sai sempre igual, e o
`comparar_saidas.py` confere que Python e C++ jogam exatamente igual.

## Problemas comuns

| Sintoma | Causa e solução |
|---|---|
| `wsl` diz que precisa reiniciar | reinicie o Windows e rode `wsl --install -d Ubuntu` de novo |
| "a virtualização não está habilitada" | ligar AMD-V/SVM ou Intel VT-x na BIOS/UEFI |
| `Could not find ... boost_systemConfig.cmake` | Boost 1.89+ não tem mais `boost_system`; o `instalar.sh` já troca o pedido no `CMakeLists.txt` do rcssserver |
| `has no member named 'print_newline'` (simdjson) | GCC 14+; o `instalar.sh` já compila o monitor com `-Wno-template-body` |
| `$'\r': command not found` ao rodar um `.sh` | o script ficou com quebra de linha do Windows (CRLF). O `.gitattributes` evita isso; se acontecer: `sed -i 's/\r$//' arquivo.sh` |
| a janela do campo abre, mas ninguém se mexe | o juiz só começa sozinho com os dois times em campo; com um time só, aperte **Ctrl+K** no monitor |
| o tempo fica em 0 | o jogo ainda não começou (`before_kick_off`); veja a linha acima |
| `juiz: free_kick_fault_l` | regra do futebol: quem cobra uma bola parada não pode tocar de novo antes de outro jogador. Com 1 jogador por time, acontece |
| `o servidor parou de responder` | o servidor não está rodando, ou já existe outro usando a porta 6000 (feche a outra partida) |
| a janela do campo não aparece | o WSL precisa ser o WSL2 com WSLg (Windows 11 já vem); atualize com `wsl --update` |
| saída do jogador some ao usar `timeout` | buffer: use `python3 -u` (Python) ou `stdbuf -oL` (C++), como o `teste_sem_janela.sh` |

## Arquivos desta pasta

| Arquivo | Para quê |
|---|---|
| [instalar.sh](instalar.sh) | instala pacotes, baixa e compila servidor, monitor e jogador C++ |
| [partida.sh](partida.sh) | abre servidor + monitor + Capivaras x Rivais |
| [RoboCup.bat](RoboCup.bat) | o mesmo, pelo Windows (dois cliques) |
| [teste_sem_janela.sh](teste_sem_janela.sh) | partida sem janela, mostrando os comandos e o juiz |

Testado em: Windows 11 + WSL 3.0.5 + Ubuntu 26.04, rcssserver e rcssmonitor do
GitHub (versões de 2024), GCC 15, Boost 1.90, CMake 4.2, Python 3.14 (Ubuntu) e 3.13 (Windows).
