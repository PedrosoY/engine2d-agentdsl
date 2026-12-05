# Gramática da AgentDSL

Gramática livre de contexto G = (V, Σ, P, S), com S = `programa`, em EBNF.
`{ x }` = zero ou mais repetições, `[ x ]` = opcional, `|` = alternativa.
É LL(1): o parser descendente recursivo (`agentdsl/parser.py`) decide cada
regra olhando só o próximo token.

```ebnf
programa     = { agente } ;

agente       = ( "agente" | "modelo" ) IDENT [ ":" IDENT ] [ decl_sprite ]
               "{" { crenca | regra | plano } "}" ;
decl_sprite  = "sprite" TEXTO [ "em" "(" numero "," numero ")" ] [ "camada" numero ] ;
numero       = [ "-" ] NUM ;

crenca       = literal "." ;
regra        = literal ":-" contexto "." ;         (* crença deduzida: vale quando o contexto vale *)
plano        = evento [ ":" contexto ] [ "enquanto" contexto ] "<-" corpo "." ;
evento       = ( "+" | "-" ) "!" literal          (* +!g novo objetivo, -!g o objetivo falhou *)
             | ( "+" | "-" ) literal [ fonte ] ;   (* +b / -b, opcionalmente só de uma fonte *)
fonte        = "[" "fonte" "(" ( IDENT | VAR ) ")" "]" ;

contexto     = condicao { "&" condicao } ;
condicao     = "verdadeiro"
             | "nao" literal [ fonte ]
             | literal [ fonte ]
             | arg op_rel arg ;
op_rel       = "<" | "<=" | ">" | ">=" | "==" | "!=" ;

corpo        = acao { ";" acao } ;
acao         = ( "+" | "-" | "-+" ) literal      (* altera a base de crenças *)
             | "!" literal                       (* persegue um objetivo: dispara +!literal *)
             | ato "(" destino "," literal ")"   (* comunicação com outro agente *)
             | "desistir" "(" literal ")"        (* larga as intenções que perseguem esse objetivo *)
             | IDENT [ "(" [ args ] ")" ] ;      (* ação enviada à engine    *)
ato          = "contar" | "desmentir" | "pedir" | "consultar" ;
destino      = IDENT | VAR ;                     (* nome do agente, "todos" ou variável ligada *)

literal      = IDENT [ "(" [ args ] ")" ] ;
args         = arg { "," arg } ;
arg          = TEXTO | expr ;
expr         = termo { ( "+" | "-" ) termo } ;
termo        = fator { ( "*" | "/" | "%" ) fator } ;
fator        = NUM | VAR | IDENT | "(" expr ")" | "-" fator ;
```

`agente` declara uma instância única, criada quando o programa começa
(ex.: uma arma, o diretor de ondas). `modelo` declara um TIPO: nada é criado
no início; o jogo (ou a ação `invocar`) cria quantas instâncias quiser, cada
uma com a própria base de crenças (ex.: cada zumbi, cada torre).

Observação sobre `condicao`: quando começa com `IDENT`, o parser lê um
`literal`; se o token seguinte for um operador relacional, o literal (sem
argumentos) é reinterpretado como átomo do lado esquerdo da comparação.
Isso mantém a decisão com um token de lookahead.

## Tokens (léxico)

| Token | Expressão regular | Exemplo |
|---|---|---|
| IDENT | `[a-z][a-zA-Z0-9_]*` (exceto palavras reservadas) | `vivo`, `jogador_perto` |
| VAR | `[A-Z_][a-zA-Z0-9_]*` | `V`, `X`, `_Ignorado` |
| NUM | `[0-9]+(\.[0-9]+)?` | `3`, `0.85` |
| TEXTO | `"([^"\\\n]|\\.)*"` | `"guarda.png"` |
| reservadas | `agente modelo sprite em camada nao verdadeiro contar desmentir pedir consultar desistir enquanto` | |
| símbolos | `{ } ( ) [ ] , . ; : :- & + - * / % < > <= >= == != <- -+ !` | |
| comentários | `//...` até o fim da linha, `/* ... */` | |

Regra do maior lexema: `<-` é um token só (não `<` seguido de `-`), assim
como `:-`, `-+`, `<=`, `>=`, `==`, `!=`. A palavra `fonte` dentro de `[ ]` é um IDENT comum
(o parser exige que seja `fonte`), para não tirar o nome dos programas. Em `vida(3).` o número termina antes do
ponto porque a parte fracionária exige um dígito depois do `.`.

## Regras semânticas

1. Nomes de agentes e modelos são únicos; o pai (`modelo filho : pai`) deve
   existir e ser declarado antes (o que também impede herança cíclica).
2. Crenças iniciais são fatos: não podem conter variáveis.
3. Escopo de variáveis = o plano. Uma variável é **ligada** quando aparece no
   evento ou num literal positivo do contexto; usá-la antes (numa ação, numa
   comparação ou num `nao`) é erro.
4. Ações externas precisam existir no catálogo da engine/aplicação e receber
   o número e os tipos certos de argumentos (`num`, `atomo`, `texto`).
   Dois tipos especiais de parâmetro: `modelo` (o átomo precisa ser um `modelo`
   declarado — `invocar(zumbi, 3)`; usar um `agente` único dá erro) e `crenca`
   (nome de crença que a ação vai adicionar — `temporizador(1.5, pronta)` conta
   como fonte do evento `+pronta`).
5. Tipos das crenças são inferidos (crenças iniciais, percepções declaradas,
   `+lit` nos corpos) e precisam ser consistentes; variáveis herdam o tipo do
   argumento em que foram ligadas e passam a `num` quando usadas em conta.
6. Aritmética (`+ - * / %`) e `< <= > >=` só com números; divisão ou resto
   por zero constante é erro.
7. Comunicação: em `contar/desmentir/pedir(Dest, lit)` a variável `Dest` e as variáveis de `lit`
   precisam estar ligadas; um destino átomo que não é agente, modelo nem `todos` gera aviso (com
   sugestão de nome parecido); `pedir(D, g)` exige que algum agente tenha um plano `+!g` com a mesma
   aridade. Crenças enviadas com `contar` contam como fonte dos eventos `+b`/`-b` em todos os agentes.
8. Regras (`cabeca :- condicoes.`): toda variável da cabeça precisa aparecer num literal positivo
   das condições (senão é erro); uma regra não gera eventos, então um plano `+b` para uma crença
   que só é deduzida gera aviso.
9. Fonte (`[fonte(F)]`): uma variável fica ligada como átomo; um átomo precisa ser `eu`,
   `percepcao` ou o nome de um agente (senão aviso). Objetivos não têm fonte (erro).
10. `consultar(D, lit)` e `desistir(g)` aceitam variáveis livres (são a pergunta / "qualquer valor");
    `desistir(g)` exige que exista um plano `+!g` (erro, com sugestão de nome parecido).
11. Avisos (não impedem a execução): evento que nunca será gerado, variável que
   aparece uma só vez, alvo de `perseguir`/`fugir` que não é agente nem objeto
   do ambiente, crença usada com aridades diferentes.

## Semântica de execução

- Adicionar uma crença que ainda não existe gera o evento `+b`; remover uma
  que existe gera `-b` (alterações que não mudam a base não geram evento).
- As crenças iniciais geram eventos `+b` ao iniciar (como no Jason).
- Para cada evento, os planos relevantes são testados **na ordem do código**
  (os do filho antes dos herdados); o primeiro cujo gatilho unifica e cujo
  contexto é satisfeito é executado inteiro.
- `-+lit` remove todas as crenças com o mesmo nome/aridade e adiciona `lit`.
- `nao lit` é negação por falha: verdadeiro se nenhuma crença unifica. Variáveis anônimas (`_X`) podem aparecer livres: `nao carregando(_X)` = não carrega nada.
- Cada agente processa no máximo N eventos por ciclo (padrão 64), o que
  impede que um laço de eventos trave o quadro da engine.
- Um erro em tempo de execução (ex.: divisão por zero com variáveis) é
  registrado no log e interrompe só aquele plano; o jogo continua.
- **Regras** são avaliadas por encadeamento para trás (profundidade até 12) sempre que uma condição
  usa a crença, inclusive dentro de `nao`. A crença deduzida aparece no painel Mentes como DEDUZ.
- **Fonte**: toda crença guarda de onde veio: `percepcao` (colocada pelo jogo), `eu` (o próprio
  agente fez `+b`, ou foi deduzida) ou o nome do agente que contou. No evento `-b` a fonte é quem
  fez a crença sumir: o agente que desmentiu, `eu` quando o próprio agente tirou, `percepcao` quando o
  mundo mudou. `+pedido(N)[fonte(robo1)]` só reage ao que o robo1 contou.
- **Manutenção** (`enquanto`): no começo de cada ciclo, cada intenção confere a condição dos planos
  em andamento. Se deixou de valer, a ação pendente é cancelada, os quadros de cima são cortados e o
  objetivo falha com o motivo "enquanto X deixou de valer" (vale o `-!g`). Um plano que já executou
  todas as ações não é mais conferido.
- **desistir(g)** larga, sem falha, as intenções que estão perseguindo `g` (ou prestes a chamar `!g`)
  e foram criadas antes da atual; a intenção que nasceu do mesmo evento novo não é largada.
- **Intercalação**: no modo com intenções cada agente tem várias intenções. A intenção "da vez"
  executa normalmente; as outras avançam só ações mentais (mudar crenças, comunicação, `desistir`,
  `imprimir`). Uma ação externa ou um subobjetivo espera a vez. Assim um recado é tratado na hora,
  mesmo com o corpo ocupado.
- Na engine, o ciclo de raciocínio roda em `atualizar_tardio` (depois dos scripts do quadro):
  primeiro os componentes do jogo geram as percepções do quadro, depois os
  agentes reagem. Percepções que não mudaram não geram eventos; "pulsos"
  (como `atingido(D)`) entram num quadro e saem no seguinte.

## Comunicação entre agentes

Em vez de deixar um recado no mundo e cada agente ir olhar, um agente pode mexer direto na mente do
outro (são os atos de fala `tell`, `untell`, `achieve` e `askAll` do Jason):

| Ação | Efeito no destino |
|---|---|
| `contar(robo2, pronto)` | `robo2` passa a acreditar em `pronto` (evento `+pronto` nele) |
| `desmentir(robo2, pronto)` | `robo2` deixa de acreditar em `pronto` (evento `-pronto`) |
| `pedir(robo2, limpar_maquina)` | `robo2` ganha o objetivo (evento `+!limpar_maquina`) |
| `consultar(robo2, anotado(_N))` | pergunta: `robo2` conta de volta cada `anotado(...)` em que acredita (fatos e regras); sem resposta, nada acontece |

O destino pode ser o nome de um agente ou instância (`robo2`), uma variável ligada (`contar(R, ...)`
com `vez(R)` no contexto) ou `todos` (todos os outros agentes vivos; sozinho, não faz nada e não falha).
A crença `meu_nome(Eu)` é colocada em cada agente no início (como `.my_name` do Jason). Cada crença recebida guarda quem
a contou (como a anotação `source` do Jason) e aparece assim no painel **Mentes**. No modo com
intenções, um destino que não existe faz a ação falhar (e o agente procura um plano `-!g`).

```
agente robo1 {
    +!produzir <- perguntar_pedido; !montar; deixar_na_bancada; contar(robo2, pronto); !produzir.
}
agente robo2 {
    +pronto <- -pronto; !finalizar.
    +!finalizar <- pegar_da_bancada; entregar.
}
```

## Painel Mentes (F2)

Em qualquer jogo com `ServicoAgentes`, F2 abre um painel com a mente do agente escolhido (pelas abas
ou clicando no personagem). É uma janela que se arrasta pelo título, muda de tamanho pelo canto e rola
com a roda. Seções: **CRENÇAS** (todas, separadas pela origem: *vê* = percepções, *guardou* = +crença do
programa, *contaram* = agrupado por quem contou), **O QUE ELE DEDUZ** (crenças vindas de regras), **O QUE ESTÁ
FAZENDO** (cada intenção: cadeia de objetivos, o evento que a criou, a ação de agora e as próximas,
variáveis), **PARA PENSAR** (eventos na fila) e **ÚLTIMOS PENSAMENTOS** (log; desistências e
`enquanto` em laranja, consultas em roxo). Cada seção recolhe e abre clicando no título (a setinha mostra
o estado), para esconder o que não interessa na hora; vale para todos os agentes. A aba Todos resume cada
agente numa linha.

## Ações da engine (disponíveis em qualquer jogo)

| Ação | Efeito |
|---|---|
| `mover(dx, dy)` / `posicionar(x, y)` | desloca / coloca o objeto |
| `rotacionar(g)` / `girar(g_por_s)` / `escalar(f)` | rotação única / contínua / escala |
| `velocidade(vx, vy)` / `inverter` / `parar` | movimento contínuo |
| `perseguir(alvo, v)` / `fugir(alvo, v)` | segue / foge de um objeto pelo nome |
| `mudar_camada(n)` / `cor(r, g, b)` / `piscar` | aparência |
| `trocar_imagem("x.png")` / `sumir` / `aparecer` | sprite |
| `temporizador(seg, crenca)` | após `seg` segundos adiciona a crença |
| `invocar(modelo, n)` / `invocar_aqui(modelo, n)` | cria instâncias (onde o jogo decidir / no lugar do agente) |
| `invocar_serie(modelo, n, intervalo)` | cria n instâncias, uma a cada `intervalo` segundos |
| `morrer` | destrói o GameObject (e a instância do agente) |
| `imprimir(...)` | escreve no log/HUD |

Cada jogo acrescenta as suas (ex.: `atirar`, `pagar`, `soltar_xp`) declarando
a assinatura em Python; a análise semântica usa essas assinaturas.


## Objetivos (estilo AgentSpeak / Jason)

Além de crenças, um agente pode ter **objetivos**. `+!g` é o evento "quero alcançar g"; o plano diz
como. `!g` no corpo de um plano persegue o objetivo; `-!g` é o evento "o objetivo g falhou".

```
+ligado <- !produzir_sorvete.
+!produzir_sorvete <- pegar_casquinha(medio); adicionar_sorvete(creme); entregar; !produzir_sorvete.
-!produzir_sorvete <- jogar_fora; !produzir_sorvete.
```

Regras semânticas: todo `!g` precisa de um plano `+!g` com a mesma aridade (senão é erro, com sugestão
de nome parecido); um `-!g` sem `+!g` gera aviso. Objetivos não são crenças: não entram na base de
crenças, só na fila de eventos. Se um `+!g` não tiver plano aplicável, o objetivo falha (o ambiente é
avisado por `sem_plano`). O ambiente também pode decidir *quando* o objetivo começa (`objetivo`): no
jogo da sorveteria o robô só começa `!g` depois dos comandos anteriores, e a falha de um comando sobe
pelos objetivos até achar um com plano `-!` (como a pilha de intenções do Jason).

## Segunda versão do front-end com PLY (só para comparação)

A engine usa o lexer e o parser escritos à mão (`agentdsl/lexer.py` e `agentdsl/parser.py`).
Para comparar com a abordagem por gerador, `agentdsl/parser_ply.py` refaz as duas fases com o
[PLY](https://www.dabeaz.com/ply/) (lex/yacc para Python):

| | À mão (usado pela engine) | PLY (comparação) |
|---|---|---|
| Léxico | autômato escrito em código, maior lexema | uma expressão regular por token (`t_SETA = r"<-"`) |
| Sintático | descendente recursivo, LL(1) | ascendente LALR(1), tabela gerada (110 estados, 70 regras, 0 conflitos) |
| Gramática no código | um método por não terminal | regra BNF na docstring de cada `p_*` |
| `condicao` com `IDENT` | lê o literal e reinterpreta como átomo se vier um operador | o próprio LALR decide pelo lookahead (`fator : IDENT`) |
| Erros | mensagem específica ("esperava '<-' entre o evento/contexto e as ações") e modo pânico | `p_error` só sabe o token inesperado; recuperação com `item : error PONTO` |
| Tempo (148.941 tokens) | ~1,9 s | ~2,4 s |

As duas produzem **a mesma AST, com as mesmas posições linha:coluna**, em todos os `.agt` do
projeto (`tests/test_parser_ply.py`). Para ver os tokens e a árvore pela versão PLY:

```
python -m agentdsl.parser_ply ProjetoArena/Assets/Agentes/arena.agt
```
