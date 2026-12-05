"""As fases da campanha. Cada fase é fixa: estações, robôs, cargos, cardápio, objetivo e lição.

Como o cardápio de cada fase não muda, o programa de exemplo e a solução sempre servem para ela.
A solução de cada fase é a que o modo demonstração digita (e o botão "Solução" mostra).
"""

MONTAR = ("+!montar : pedido_sabor(S) <- pegar_casquinha; adicionar_sorvete(S).\n"
          "-!montar <- jogar_fora; !montar.")
CALDAR = ("+!caldar(nada) <- verdadeiro.\n"
          "+!caldar(K) <- adicionar_calda(K).")
COBRIR = ("+!cobrir(nada) <- verdadeiro.\n"
          "+!cobrir(T) <- adicionar_cobertura(T).")
FINALIZAR = ("+!finalizar : pedido_calda(K) & pedido_cobertura(T) <- !caldar(K); !cobrir(T).\n"
             + CALDAR + "\n" + COBRIR)
PRODUZIR = ("+!produzir <- perguntar_pedido; !montar; !finalizar; entregar; !produzir.\n"
            "-!produzir <- jogar_fora; !produzir.\n"
            "+!montar : pedido_sabor(S) <- pegar_casquinha; adicionar_sorvete(S).\n" + FINALIZAR)
# vários robôs com o mesmo programa: cada um escolhe um cliente que NINGUÉM anotou e conta aos outros
COMBINADO = ("+!produzir : tem_pedido & pedido_numero(N) <- !montar; !finalizar; entregar;\n"
             "    desmentir(todos, anotado(N)); -anotado(N); !produzir.\n"
             "+!produzir : esperando(N) & nao anotado(N) <- contar(todos, anotado(N)); +anotado(N);\n"
             "    perguntar(N); !produzir.\n"
             "+!produzir <- esperar(0.5); !produzir.\n"
             "-!produzir <- jogar_fora; !produzir.\n"
             "+!montar : pedido_sabor(S) <- pegar_casquinha; adicionar_sorvete(S).\n" + FINALIZAR)
# na franquia chegam robôs novos: o novato CONSULTA os colegas sobre os clientes que já foram anotados
COMBINADO_FRANQUIA = ("cheguei.\n"
                      "+!produzir : cheguei <- -cheguei; consultar(todos, anotado(_N)); !produzir.\n" + COMBINADO)
# linha de produção (fase 8): o robo1 atende e faz a base, o robo2 finaliza e entrega
LINHA_ROBO1 = ("+!produzir : refazer(N) & anotou(N, S, K, T) <- -refazer(N); !base(N, S, K, T); !produzir.\n"
               "+!produzir : refazer(N) <- -refazer(N); !produzir.\n"
               "+!produzir <- perguntar_pedido; !passar; !produzir.\n"
               "-!produzir <- !produzir.\n"
               "+!passar : pedido_numero(N) & pedido_sabor(S) & pedido_calda(K) & pedido_cobertura(T)\n"
               "    <- !base(N, S, K, T).\n"
               "+!base(N, S, K, T) <- pegar_casquinha; adicionar_sorvete(S); deixar(bancada1);\n"
               "    contar(robo2, fazer(N, K, T)).\n"
               "-!base(N, S, K, T) : esperando(N) <- jogar_fora; !base(N, S, K, T).\n"
               "-!base(_N, _S, _K, _T) <- jogar_fora.")
LINHA_ROBO2 = ("+fazer(N, K, T) <- -fazer(N, K, T); !finalizar(N, K, T).\n"
               "+!finalizar(N, K, T) <- pegar(bancada1); !caldar(K); !cobrir(T); entregar_para(N).\n"
               "-!finalizar(N, _K, _T) : esperando(N) <- jogar_fora; contar(robo1, refazer(N)).\n"
               "-!finalizar(_N, _K, _T) <- jogar_fora.\n" + CALDAR + "\n" + COBRIR)
# fase "foi embora": enquanto esperando(N) — se o cliente sai, o robô RECONSIDERA e larga o sorvete
EMBORA_ROBO1 = LINHA_ROBO1.replace("+!base(N, S, K, T) <- ", "+!base(N, S, K, T) enquanto esperando(N) <- ")
EMBORA_ROBO2 = ("+fazer(N, K, T) <- -fazer(N, K, T); !finalizar(N, K, T).\n"
                "+!finalizar(N, K, T) enquanto esperando(N) <- pegar(bancada1); !caldar(K); !cobrir(T);\n"
                "    entregar_para(N).\n"
                "-!finalizar(N, _K, _T) : esperando(N) <- jogar_fora; contar(robo1, refazer(N)).\n"
                "-!finalizar(_N, _K, _T) : segurando <- jogar_fora.\n"
                "-!finalizar(_N, _K, _T) <- pegar(bancada1); jogar_fora.\n" + CALDAR + "\n" + COBRIR)
# fase "mudou de ideia": o atendente lembra o que CONTOU e corrige a crença do sorveteiro
ATENDENTE_ATENTO = ("+!atender : pronto(N) <- -pronto(N); pegar(bancada3); entregar_para(N); !atender.\n"
                    "+!atender : anotou(N, S, K, T) & contei(N, S2, K2, T2) & nao contei(N, S, K, T)\n"
                    "    <- -contei(N, S2, K2, T2); +contei(N, S, K, T);\n"
                    "       desmentir(robo2, pedido(N, S2, K2, T2)); contar(robo2, pedido(N, S, K, T)); !atender.\n"
                    "+!atender : esperando(N) & nao anotou(N, _S, _K, _T) <- perguntar(N); !passar(N); !atender.\n"
                    "+!atender <- esperar(0.3); !atender.\n"
                    "-!atender <- jogar_fora; !atender.\n"
                    "+!passar(N) : anotou(N, S, K, T) <- +contei(N, S, K, T); contar(robo2, pedido(N, S, K, T)).")
# o sorveteiro consulta a crença pedido(N, ...) a cada etapa (nunca guarda o sabor numa variável)
ETAPAS = ("+!sorvete(N) : pedido(N, S, _K, _T) <- adicionar_sorvete(S).\n"
          "+!caldar(N) : pedido(N, _S, nada, _T) <- verdadeiro.\n"
          "+!caldar(N) : pedido(N, _S, K, _T) <- adicionar_calda(K).\n"
          "+!cobrir(N) : pedido(N, _S, _K, nada) <- verdadeiro.\n"
          "+!cobrir(N) : pedido(N, _S, _K, T) <- adicionar_cobertura(T).\n"
          "+!esquecer(N) : pedido(N, S, K, T) <- -pedido(N, S, K, T).\n"
          "+!esquecer(_N) <- verdadeiro.")
# quando o robo1 DESMENTE o pedido, o sorveteiro larga a intenção (desistir) e o novo pedido recomeça
SORVETEIRO_ATENTO = ("+pedido(N, _S, _K, _T) <- !fazer(N).\n"
                     "-pedido(N, _S, _K, _T)[fonte(robo1)] <- desistir(fazer(N)).\n"
                     "+!fazer(N) <- jogar_fora; pegar_casquinha; !sorvete(N); !caldar(N); !cobrir(N);\n"
                     "    deixar(bancada3); !esquecer(N); contar(robo1, pronto(N)).\n"
                     "-!fazer(N) : esperando(N) & pedido(N, _S, _K, _T) <- !fazer(N).\n"
                     "-!fazer(N) <- jogar_fora; !esquecer(N).\n" + ETAPAS)
# fase "quem está livre?": o atendente DEDUZ quem está livre com uma regra
ATENDENTE_REGRA = ("sorveteiro(robo2).\n"
                   "sorveteiro(robo3).\n"
                   "disponivel(R) :- sorveteiro(R) & nao ocupado(R).\n"
                   "+!atender : pronto(N) <- -pronto(N); pegar(bancada3); entregar_para(N); !atender.\n"
                   "+!atender : refazer(N) & anotou(N, S, K, T) & disponivel(R) <- -refazer(N); +ocupado(R);\n"
                   "    pedir(R, base(N, S, K, T)); !atender.\n"
                   "+!atender : refazer(N) & nao anotou(N, _S, _K, _T) <- -refazer(N); !atender.\n"
                   "+!atender : esperando(N) & nao anotou(N, _S, _K, _T) & disponivel(_R) <- perguntar(N); !passar(N);\n"
                   "    !atender.\n"
                   "+!atender <- esperar(0.3); !atender.\n"
                   "-!atender <- jogar_fora; !atender.\n"
                   "+!passar(N) : anotou(N, S, K, T) & disponivel(R) <- +ocupado(R); pedir(R, base(N, S, K, T)).")
SORVETEIRO_BASE = ("+!base(N, S, K, T) : meu_nome(Eu) <- pegar_casquinha; adicionar_sorvete(S); !caldar(K);\n"
                   "    deixar(bancada2); contar(robo4, base_pronta(N, T)); desmentir(robo1, ocupado(Eu)).\n"
                   "-!base(N, S, K, T) : esperando(N) <- jogar_fora; !base(N, S, K, T).\n"
                   "-!base(_N, _S, _K, _T) : meu_nome(Eu) <- jogar_fora; desmentir(robo1, ocupado(Eu)).\n"
                   "-!caldar(K) <- repor_calda; !caldar(K).\n" + CALDAR)
CONFEITEIRO = ("+base_pronta(N, T) <- -base_pronta(N, T); !confeitar(N, T).\n"
               "+!confeitar(N, T) <- pegar(bancada2); !cobrir(T); deixar(bancada3); contar(robo1, pronto(N)).\n"
               "-!confeitar(N, _T) : esperando(N) <- jogar_fora; contar(robo1, refazer(N)).\n"
               "-!confeitar(_N, _T) <- jogar_fora.\n" + COBRIR)
# fase final: dois atendentes e dois sorveteiros completos
ATENDENTE_FINAL = ("sorveteiro(robo3).\n"
                   "sorveteiro(robo4).\n"
                   "disponivel(R) :- sorveteiro(R) & nao ocupado(R).\n"
                   "+!atender : anotou(N, S, K, T) & contei(N, R, S2, K2, T2) & nao contei(N, R, S, K, T)\n"
                   "    <- -contei(N, R, S2, K2, T2); +contei(N, R, S, K, T);\n"
                   "       desmentir(R, pedido(N, S2, K2, T2)); contar(R, pedido(N, S, K, T)); !atender.\n"
                   "+!atender : esperando(N) & nao anotado(N) & nao anotou(N, _S, _K, _T) & disponivel(_R)\n"
                   "    <- contar(todos, anotado(N)); +anotado(N); perguntar(N); !passar(N); !atender.\n"
                   "+!atender <- esperar(0.3); !atender.\n"
                   "-!atender <- !atender.\n"
                   "+!passar(N) : anotou(N, S, K, T) & disponivel(R) <- +ocupado(R); +contei(N, R, S, K, T);\n"
                   "    contar(R, pedido(N, S, K, T)).\n"
                   "+!passar(N) <- esperar(0.3); !passar(N).\n"
                   "-anotado(N) : contei(N, R, S, K, T) <- -contei(N, R, S, K, T).")
SORVETEIRO_FINAL = ("+pedido(N, _S, _K, _T)[fonte(A)] <- +quem_pediu(N, A); !fazer(N).\n"
                    "-pedido(N, _S, _K, _T)[fonte(A)] : A != eu <- desistir(fazer(N)).\n"
                    "+!fazer(N) enquanto esperando(N) <- jogar_fora; pegar_casquinha; !sorvete(N); !caldar(N);\n"
                    "    !cobrir(N); entregar_para(N); !terminar(N).\n"
                    "-!fazer(N) : esperando(N) & pedido(N, _S, _K, _T) <- !fazer(N).\n"
                    "-!fazer(N) <- jogar_fora; !terminar(N).\n"
                    "+!terminar(N) : quem_pediu(N, A) & meu_nome(Eu) <- -quem_pediu(N, A); !esquecer(N);\n"
                    "    desmentir(A, ocupado(Eu)); desmentir(todos, anotado(N)).\n"
                    "+!terminar(N) <- !esquecer(N).\n"
                    "-!sorvete(N) : nao estragado <- limpar; !sorvete(N).\n"
                    "-!caldar(N) : nao estragado <- repor_calda; !caldar(N).\n" + ETAPAS)
TUDO = ["armazem", "maquina", "caldas", "coberturas", "balcao"]
LINHA = ["armazem", "maquina", "bancada1", "caldas", "bancada2", "coberturas", "bancada3", "balcao"]
CARDAPIO = {"sabores": ["creme", "chocolate", "misto"], "caldas": ["morango", "caramelo"],
            "coberturas": ["granulado", "cereja"]}


def fase(titulo, licao, objetivo, solucao, inicial=None, **kw):
    base = {"titulo": titulo, "licao": licao, "objetivo": objetivo, "solucao": solucao,
            "inicial": inicial or {alvo: "" for alvo in solucao},
            "estacoes": ["armazem", "maquina", "balcao"], "robos": 1, "sabores": ["creme"], "caldas": [],
            "coberturas": [], "chance_calda": 0.0, "chance_cobertura": 0.0, "falhas": {}, "chegada": (5.0, 8.0),
            "paciencia": 70.0, "max_fila": 5, "maquina_entope": 0, "entupir_zera": False, "calda_doses": 0,
            "muda_ideia": 0.0, "cargos": {}, "estrelas": (60, 120), "comandos": ""}
    base.update(kw)
    return base


FASES = [
    fase("O primeiro sorvete",
         "Os robôs não são controlados pelo teclado: você escreve o PROGRAMA deles.\n"
         "+!comecar é um OBJETIVO. Depois do <- vêm os comandos, separados por ; e com . no fim.\n"
         "Executar faz cada robô começar pelo objetivo principal da janela (um +! que nenhum outro plano "
         "chama).\n"
         "Para vender: pergunte o pedido no balcão, pegue uma casquinha, ponha sorvete de creme "
         "e entregue.",
         {"vendas": 1},
         {"todos": "+!comecar <- perguntar_pedido; pegar_casquinha; adicionar_sorvete(creme); entregar."},
         {"todos": "+!comecar <- pegar_casquinha."},
         comandos="perguntar_pedido · pegar_casquinha · adicionar_sorvete(creme) · entregar",
         estrelas=(20, 40)),

    fase("Sem parar",
         "Um objetivo pode chamar outro: !produzir no corpo quer dizer \"agora persiga o objetivo "
         "produzir\".\n"
         "Se o objetivo chama A SI MESMO no fim, o robô repete para sempre (o botão ■ para).\n"
         "Venda 5 sorvetes sem apertar Executar de novo.",
         {"vendas": 5},
         {"todos": "+!produzir <- perguntar_pedido; pegar_casquinha; adicionar_sorvete(creme); entregar;\n"
                   "    !produzir."},
         {"todos": "+!comecar <- perguntar_pedido; pegar_casquinha; adicionar_sorvete(creme); entregar."},
         comandos="!objetivo (repetir chamando o próprio objetivo)", estrelas=(60, 100)),

    fase("Quando dá errado",
         "Agora as casquinhas QUEBRAM de vez em quando. Um comando que falha faz o objetivo falhar, "
         "e o robô procura um plano -!objetivo.\n"
         "Separe a montagem num objetivo !montar. Em -!montar, jogue fora o que sobrou e tente de novo.\n"
         "Depois do -!montar o robô CONTINUA de onde estava: entregar.",
         {"vendas": 5},
         {"todos": "+!produzir <- perguntar_pedido; !montar; entregar; !produzir.\n"
                   "+!montar <- pegar_casquinha; adicionar_sorvete(creme).\n"
                   "-!montar <- jogar_fora; !montar."},
         {"todos": "+!produzir <- perguntar_pedido; pegar_casquinha; adicionar_sorvete(creme); entregar;\n"
                   "    !produzir."},
         falhas={"pegar_casquinha": 0.3}, comandos="-!objetivo · jogar_fora", estrelas=(70, 120)),

    fase("Cada um pede um sabor",
         "Os clientes pedem creme, chocolate ou misto. Depois de perguntar, o robô PERCEBE o pedido: "
         "a crença pedido_sabor(chocolate), por exemplo.\n"
         "Um plano pode ter CONDIÇÃO depois do :. Um nome com Maiúscula é uma VARIÁVEL: em "
         "pedido_sabor(S), S recebe o sabor e adicionar_sorvete(S) usa esse valor.\n"
         "Sabor errado o cliente recusa.",
         {"vendas": 6},
         {"todos": "+!produzir <- perguntar_pedido; !montar; entregar; !produzir.\n" + MONTAR},
         {"todos": "+!produzir <- perguntar_pedido; !montar; entregar; !produzir.\n"
                   "+!montar <- pegar_casquinha; adicionar_sorvete(creme).\n"
                   "-!montar <- jogar_fora; !montar."},
         sabores=["creme", "chocolate", "misto"], falhas={"pegar_casquinha": 0.15},
         comandos="condição  :  · variáveis (S) · pedido_sabor(S)", estrelas=(80, 140)),

    fase("Calda e cobertura",
         "O sorvete agora tem 4 etapas, nesta ordem: casquinha, sorvete, CALDA e COBERTURA. O robô percebe "
         "pedido_calda(K) e pedido_cobertura(T); quando o cliente não quer, o valor é nada.\n"
         "Vários planos para o mesmo objetivo: o robô usa o PRIMEIRO que serve. +!caldar(nada) só serve "
         "para nada; +!caldar(K) serve para o resto. verdadeiro é um plano que não faz nada.\n"
         "Se a cobertura escorrega, o sorvete estraga: -!produzir joga fora e recomeça (o robô lembra o "
         "pedido).",
         {"vendas": 6},
         {"todos": PRODUZIR},
         {"todos": "+!produzir <- perguntar_pedido; !montar; entregar; !produzir.\n" + MONTAR},
         estacoes=TUDO, **CARDAPIO, chance_calda=0.6, chance_cobertura=0.6,
         falhas={"pegar_casquinha": 0.1, "adicionar_cobertura": 0.15},
         comandos="adicionar_calda(K) · adicionar_cobertura(T) · pedido_calda(K) · nada · verdadeiro",
         estrelas=(110, 180)),

    fase("Memória",
         "A máquina ENTOPE a cada 3 sorvetes e precisa ser limpa. O robô não percebe isso: ele precisa "
         "LEMBRAR.\n"
         "feitos(0). sozinho numa linha é uma crença inicial. -+feitos(N + 1) troca a crença antiga "
         "pela nova. Com uma comparação (N >= 3) na condição, ele limpa na hora certa.\n"
         "Se a máquina entupir, as vendas desta fase voltam a zero.",
         {"vendas": 7},
         {"todos": "feitos(0).\n"
                   "+!produzir <- perguntar_pedido; !montar; !finalizar; entregar; !produzir.\n"
                   "-!produzir <- jogar_fora; !produzir.\n"
                   "+!montar : feitos(N) & N >= 3 <- limpar; -+feitos(0); !montar.\n"
                   "+!montar : pedido_sabor(S) & feitos(N) <- pegar_casquinha; adicionar_sorvete(S);\n"
                   "    -+feitos(N + 1).\n" + FINALIZAR},
         {"todos": PRODUZIR},
         estacoes=TUDO, **CARDAPIO, chance_calda=0.5, chance_cobertura=0.5, falhas={"pegar_casquinha": 0.1},
         maquina_entope=3, entupir_zera=True, estrelas=(140, 210),
         comandos="crenças próprias · -+crenca · limpar · N >= 3"),

    fase("Dois robôs, uma fila",
         "Chegou o robo2, com o MESMO programa. Cada robô é um agente com a SUA mente: um não sabe o que o "
         "outro perguntou. Com perguntar_pedido os dois perguntam ao mesmo cliente, que responde \"já falei!\" "
         "e paga a METADE.\n"
         "Cada cliente tem um número (#3) e todos os robôs veem esperando(N). Escolha um cliente que ninguém "
         "anotou (nao anotado(N)), CONTE aos outros com contar(todos, anotado(N)) e pergunte com perguntar(N). "
         "Depois de entregar, desmentir(todos, anotado(N)) limpa essa lembrança da mente de todos.\n"
         "Meta em dinheiro: pergunta repetida custa caro.",
         {"dinheiro": 150, "tempo": 140},
         {"todos": COMBINADO},
         {"todos": PRODUZIR},
         estacoes=TUDO, robos=2, **CARDAPIO, chance_calda=0.5, chance_cobertura=0.5,
         falhas={"pegar_casquinha": 0.1, "adicionar_cobertura": 0.1}, chegada=(3.0, 4.5), paciencia=45.0,
         estrelas=(110, 125),
         comandos="esperando(N) · perguntar(N) · contar(todos, anotado(N)) · desmentir(todos, anotado(N))"),

    fase("Linha de produção",
         "Agora cada robô tem um CARGO e só trabalha nas estações dele. O robo1 atende e faz a base; o robo2 "
         "põe calda e cobertura e entrega. O sorvete passa pela bancada1.\n"
         "O robo2 não fala com os clientes: só sabe o pedido se o robo1 CONTAR. contar(robo2, fazer(N, K, T)) "
         "põe a crença fazer(N, K, T) na mente dele, e o plano +fazer(...) reage.\n"
         "Se a cobertura escorrega, o robo2 não sabe o sabor: ele conta refazer(N) ao robo1, que ainda tem "
         "anotou(N, S, K, T) e refaz a base.",
         {"dinheiro": 140, "tempo": 160},
         {"robo1": LINHA_ROBO1, "robo2": LINHA_ROBO2},
         {"robo1": PRODUZIR, "robo2": "+fazer(N, K, T) <- imprimir(\"o robo1 contou:\", N, K, T)."},
         estacoes=["armazem", "maquina", "bancada1", "caldas", "coberturas", "balcao"], robos=2, **CARDAPIO,
         chance_calda=0.6, chance_cobertura=0.7, falhas={"pegar_casquinha": 0.1, "adicionar_cobertura": 0.2},
         cargos={"robo1": ("atende e faz a base", ["balcao", "armazem", "maquina", "bancada1"]),
                 "robo2": ("calda, cobertura e entrega", ["bancada1", "caldas", "coberturas", "balcao"])},
         chegada=(3.5, 5.0), paciencia=55.0, estrelas=(140, 160),
         comandos="cargos · contar(robo2, fazer(N, K, T)) · deixar(bancada1) · pegar(bancada1) · "
                  "entregar_para(N) · refazer(N)"),

    fase("O cliente foi embora",
         "A mesma linha de produção, mas os clientes estão com PRESSA: se demoram, vão embora. Sem cuidado, o "
         "robô termina o sorvete e só descobre no balcão que não tem para quem entregar.\n"
         "Um plano pode ter uma condição de MANUTENÇÃO: +!base(N, S, K, T) enquanto esperando(N) <- ... Enquanto o "
         "robô executa o plano, ele confere a condição a cada instante. Se ela deixa de valer, ele RECONSIDERA: "
         "para na hora (\"desisti!\") e o objetivo falha, então o -!base trata (joga fora).\n"
         "É a diferença entre o robô cego e o robô que percebe que o mundo mudou no meio da tarefa.",
         {"dinheiro": 100, "tempo": 200},
         {"robo1": EMBORA_ROBO1, "robo2": EMBORA_ROBO2},
         {"robo1": LINHA_ROBO1, "robo2": LINHA_ROBO2},
         estacoes=["armazem", "maquina", "bancada1", "caldas", "coberturas", "balcao"], robos=2, **CARDAPIO,
         chance_calda=0.6, chance_cobertura=0.6, falhas={"pegar_casquinha": 0.1, "adicionar_cobertura": 0.15},
         cargos={"robo1": ("atende e faz a base", ["balcao", "armazem", "maquina", "bancada1"]),
                 "robo2": ("calda, cobertura e entrega", ["bancada1", "caldas", "coberturas", "balcao"])},
         chegada=(3.5, 5.0), paciencia=(12.0, 45.0), estrelas=(140, 170),
         comandos="enquanto condição · o robô larga o plano quando a condição deixa de valer"),

    fase("O cliente mudou de ideia",
         "Às vezes o cliente MUDA o sabor depois de pedir. Só o robo1 (atendente) percebe: a percepção "
         "anotou(N, S, K, T) dele muda sozinha. O robo2 (sorveteiro) só sabe o que lhe CONTARAM.\n"
         "O robo1 lembra o que contou (contei(N, ...)). Quando anotou e contei não batem, ele CORRIGE a mente do "
         "robo2: desmentir(robo2, pedido velho) e contar(robo2, pedido novo).\n"
         "No robo2, -pedido(...)[fonte(robo1)] reage só quando foi o robo1 que desmentiu (quando ele mesmo "
         "esquece o pedido, a fonte é eu). Aí desistir(fazer(N)) LARGA a intenção velha e o +pedido novo "
         "começa outra: revisão de crença levando a uma nova intenção. Cada !fazer começa com jogar_fora, "
         "para largar o sorvete abandonado.",
         {"dinheiro": 120, "tempo": 160},
         {"robo1": ATENDENTE_ATENTO, "robo2": SORVETEIRO_ATENTO},
         {"robo1": "+!atender : esperando(N) & nao anotou(N, _S, _K, _T) <- perguntar(N); !passar(N); !atender.\n"
                   "+!atender <- esperar(0.3); !atender.\n"
                   "+!passar(N) : anotou(N, S, K, T) <- contar(robo2, pedido(N, S, K, T)).",
          "robo2": "+pedido(N, S, K, T) <- imprimir(\"pedido\", N, S, K, T)."},
         estacoes=["armazem", "maquina", "caldas", "coberturas", "bancada3", "balcao"], robos=2, **CARDAPIO,
         chance_calda=0.5, chance_cobertura=0.5, falhas={"pegar_casquinha": 0.05}, muda_ideia=0.45,
         cargos={"robo1": ("atendente", ["balcao", "bancada3"]),
                 "robo2": ("sorveteiro", ["armazem", "maquina", "caldas", "coberturas", "bancada3"])},
         chegada=(4.5, 6.5), paciencia=60.0, estrelas=(150, 160),
         comandos="desmentir(robo2, crença) · -crença[fonte(robo1)] · desistir(objetivo) · contei(N, ...)"),

    fase("Quem está livre?",
         "Quatro robôs: o atendente, DOIS sorveteiros com o mesmo programa (janela Todos os robôs) e o "
         "confeiteiro. O atendente só passa um pedido a quem está livre, e ninguém conta a ele quem está livre: "
         "ele DEDUZ.\n"
         "disponivel(R) :- sorveteiro(R) & nao ocupado(R). é uma REGRA: a crença disponivel(R) vale sempre que as condições "
         "valem, sem ninguém precisar adicioná-la. Ao mandar o pedido, o atendente acredita em ocupado(R); quando "
         "o sorveteiro termina, ele DESMENTE essa crença na mente do atendente, e disponivel(R) volta a valer sozinha.\n"
         "meu_nome(Eu) é o nome do próprio robô. Cada calda dá 5 doses: -!caldar repõe e tenta de novo.",
         {"dinheiro": 200, "tempo": 150},
         {"robo1": ATENDENTE_REGRA, "todos": SORVETEIRO_BASE, "robo4": CONFEITEIRO},
         {"robo1": "sorveteiro(robo2).\n"
                   "sorveteiro(robo3).\n"
                   "+!atender : pronto(N) <- -pronto(N); pegar(bancada3); entregar_para(N); !atender.\n"
                   "+!atender <- esperar(0.3); !atender.",
          "todos": "+!base(N, S, K, T) <- imprimir(\"base\", N, S, K, T).", "robo4": CONFEITEIRO},
         estacoes=["armazem", "maquina", "caldas", "bancada2", "coberturas", "bancada3", "balcao"], robos=4,
         **CARDAPIO, chance_calda=0.7, chance_cobertura=0.6, calda_doses=5,
         falhas={"pegar_casquinha": 0.1, "adicionar_cobertura": 0.15},
         cargos={"robo1": ("atendente", ["balcao", "bancada3"]),
                 "robo2": ("sorveteiro", ["armazem", "maquina", "caldas", "bancada2"]),
                 "robo3": ("sorveteiro", ["armazem", "maquina", "caldas", "bancada2"]),
                 "robo4": ("confeiteiro", ["bancada2", "coberturas", "bancada3"])},
         chegada=(2.4, 3.6), paciencia=55.0, max_fila=6, estrelas=(110, 130),
         comandos="regra  disponivel(R) :- ...  · crenças sobre os colegas · desmentir(robo1, ocupado(Eu)) · meu_nome(Eu)"),

    fase("A franquia",
         "O GERENTE é um agente sem corpo: não faz sorvete, mas percebe dinheiro(D), preco(robo, P) e robos(N), "
         "e pode comprar(robo).\n"
         "Cada robô novo segue a janela \"Todos os robôs\". Sem cargos, todos fazem tudo: o programa combinado "
         "da fase 7 evita perguntar duas vezes ao mesmo cliente. Mas o robô NOVO não ouviu os "
         "contar(todos, anotado(N)) de antes.\n"
         "consultar(todos, anotado(_N)) PERGUNTA o que os outros acreditam: cada colega que tem crenças "
         "anotado(...) responde, e as respostas chegam como se ele tivesse contado. Meta: 4 robôs e $150.",
         {"robos": 4, "dinheiro": 150},
         {"todos": COMBINADO_FRANQUIA,
          "gerente": "+dinheiro(D) : preco(robo, P) & robos(N) & N < 4 & D >= P <- comprar(robo)."},
         {"todos": COMBINADO, "gerente": "+dinheiro(D) : D > 1000 <- imprimir(\"rico!\")."},
         estacoes=TUDO, **CARDAPIO, chance_calda=0.5, chance_cobertura=0.5,
         falhas={"pegar_casquinha": 0.1, "adicionar_cobertura": 0.1}, chegada=(4.0, 6.0), paciencia=50.0,
         estrelas=(160, 200), comandos="agente gerente · comprar(robo) · consultar(todos, crença) · cheguei"),

    fase("A sorveteria completa",
         "A inauguração. Dois atendentes (robo1 e robo2) e dois sorveteiros completos (robo3 e robo4), e tudo "
         "acontece ao mesmo tempo: clientes que mudam de ideia, clientes com pressa, casquinha que quebra, "
         "cobertura que escorrega, calda que acaba e máquina que entope.\n"
         "Os atendentes combinam quem atende cada cliente (anotado), DEDUZEM quem está livre (regra) e corrigem "
         "o sorveteiro quando o cliente muda de ideia. O sorveteiro sabe QUEM lhe pediu cada sorvete "
         "(+pedido(...)[fonte(A)]) e avisa esse atendente quando termina; larga o pedido velho (desistir) e "
         "larga o sorvete de quem foi embora (enquanto).\n"
         "Cada programa usa só o que você já aprendeu. A janela Todos os robôs vale para os sorveteiros.",
         {"dinheiro": 240, "tempo": 180},
         {"robo1": ATENDENTE_FINAL, "robo2": ATENDENTE_FINAL, "todos": SORVETEIRO_FINAL},
         {"robo1": "+!atender <- perguntar_pedido; !atender.", "robo2": "+!atender <- perguntar_pedido; !atender.",
          "todos": "+pedido(N, S, K, T) <- imprimir(N, S, K, T)."},
         estacoes=TUDO, robos=4, **CARDAPIO, chance_calda=0.6, chance_cobertura=0.6, calda_doses=6,
         maquina_entope=6, muda_ideia=0.25,
         falhas={"pegar_casquinha": 0.1, "adicionar_cobertura": 0.12},
         cargos={"robo1": ("atendente", ["balcao"]), "robo2": ("atendente", ["balcao"]),
                 "robo3": ("sorveteiro", ["armazem", "maquina", "caldas", "coberturas", "balcao"]),
                 "robo4": ("sorveteiro", ["armazem", "maquina", "caldas", "coberturas", "balcao"])},
         chegada=(2.6, 3.8), paciencia=40.0, max_fila=6, estrelas=(170, 180),
         comandos="tudo junto: contar · desmentir · consultar · regras · [fonte(A)] · desistir · enquanto"),
]

PRECOS_ROBO = [30, 45, 60, 80, 100]
NOMES_JANELA = {"todos": "Todos os robôs", "gerente": "Gerente"}


def nome_janela(alvo: str) -> str:
    return NOMES_JANELA.get(alvo, alvo)


def texto_objetivo(f: dict) -> str:
    o = f["objetivo"]
    if "robos" in o:
        return f"{o['robos']} robôs e ${o['dinheiro']} no caixa"
    if "dinheiro" in o:
        txt = f"${o['dinheiro']} no caixa"
    else:
        txt = f"{o['vendas']} venda" + ("s" if o["vendas"] > 1 else "") + " certa" + ("s" if o["vendas"] > 1 else "")
    if o.get("tempo"):
        txt += f" em {o['tempo'] // 60}:{o['tempo'] % 60:02d}"
    return txt
