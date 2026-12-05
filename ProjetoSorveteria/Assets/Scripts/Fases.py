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
             "-esperando(N) <- -anotado(N).\n"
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
                    "+!passar(N) : anotou(N, S, K, T) <- +contei(N, S, K, T); contar(robo2, pedido(N, S, K, T)).\n"
                    "-esperando(N) : contei(N, S, K, T) <- -contei(N, S, K, T).")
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
# fase final: dois atendentes e dois sorveteiros completos. O sorveteiro deixa o sorvete na SUA bancada e conta
# ao atendente que pediu; o atendente busca e entrega. Os atendentes contam um ao outro quem ocuparam.
ATENDENTE_FINAL = ("atendente(robo1).\n"
                   "atendente(robo2).\n"
                   "sorveteiro(robo3).\n"
                   "sorveteiro(robo4).\n"
                   "disponivel(R) :- sorveteiro(R) & nao ocupado(R).\n"
                   "colega(O) :- meu_nome(Eu) & atendente(O) & O != Eu.\n"
                   "+!atender : pronto(N, B) <- -pronto(N, B); pegar(B); entregar_para(N); !atender.\n"
                   "+!atender : anotou(N, S, K, T) & contei(N, R, S2, K2, T2) & nao contei(N, R, S, K, T)\n"
                   "    <- -contei(N, R, S2, K2, T2); +contei(N, R, S, K, T);\n"
                   "       desmentir(R, pedido(N, S2, K2, T2)); contar(R, pedido(N, S, K, T)); !atender.\n"
                   "+!atender : esperando(N) & nao anotado(N) & nao anotou(N, _S, _K, _T) & disponivel(_R) & colega(O)\n"
                   "    <- contar(O, anotado(N)); +anotado(N); perguntar(N); !passar(N); !atender.\n"
                   "+!atender <- esperar(0.3); !atender.\n"
                   "-!atender <- jogar_fora; !atender.\n"
                   "+!passar(N) : anotou(N, S, K, T) & disponivel(R) & colega(O)\n"
                   "    <- +ocupado(R); contar(O, ocupado(R)); +contei(N, R, S, K, T); contar(R, pedido(N, S, K, T)).\n"
                   "+!passar(N) : anotou(N, _S, _K, _T) <- esperar(0.3); !passar(N).\n"
                   "+!passar(_N) <- verdadeiro.\n"
                   "-esperando(N) : contei(N, R, S, K, T) <- -anotado(N); -contei(N, R, S, K, T).\n"
                   "-esperando(N) <- -anotado(N).")
SORVETEIRO_FINAL = ("minha_bancada(robo3, bancada1).\n"
                    "minha_bancada(robo4, bancada2).\n"
                    "+pedido(N, _S, _K, _T)[fonte(A)] <- +quem_pediu(N, A); !fazer(N).\n"
                    "-pedido(N, _S, _K, _T)[fonte(A)] : A != eu <- desistir(fazer(N)).\n"
                    "+!fazer(N) enquanto esperando(N) <- jogar_fora; pegar_casquinha; !sorvete(N); !caldar(N);\n"
                    "    !cobrir(N); !deixar(N).\n"
                    "-!fazer(N) : esperando(N) & pedido(N, _S, _K, _T) <- !fazer(N).\n"
                    "-!fazer(N) <- jogar_fora; !terminar(N).\n"
                    "+!deixar(N) : quem_pediu(N, A) & meu_nome(Eu) & minha_bancada(Eu, B)\n"
                    "    <- deixar(B); contar(A, pronto(N, B)); !terminar(N).\n"
                    "+!terminar(N) : quem_pediu(N, A) & meu_nome(Eu) <- -quem_pediu(N, A); !esquecer(N);\n"
                    "    desmentir(robo1, ocupado(Eu)); desmentir(robo2, ocupado(Eu)).\n"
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
         "O que fazer: vender 1 sorvete de creme.\n"
         "Como: escreva um PLANO. +!comecar é o objetivo; depois do <- vêm os comandos, separados por ; e com um . no fim. O robô faz um comando de cada vez, na ordem.\n"
         "Os comandos são: perguntar_pedido (vai ao balcão e ouve o cliente), pegar_casquinha, adicionar_sorvete(creme) e entregar.\n"
         "Dica: escreva e aperte Executar (Ctrl+Enter). O programa inicial só pega a casquinha: complete o resto.",
         {"vendas": 1},
         {"todos": "+!comecar <- perguntar_pedido; pegar_casquinha; adicionar_sorvete(creme); entregar."},
         {"todos": "+!comecar <- pegar_casquinha."},
         comandos="perguntar_pedido · pegar_casquinha · adicionar_sorvete(creme) · entregar",
         estrelas=(20, 40)),

    fase("Sem parar",
         'O que fazer: vender 5 sorvetes sem apertar Executar de novo.\n'
         'Como: um objetivo pode chamar outro: !produzir no fim do plano quer dizer "agora persiga produzir". Se o plano +!produzir termina com !produzir, o robô recomeça sozinho, para sempre.\n'
         'Dica: troque +!comecar por +!produzir e acrescente ; !produzir antes do ponto. O botão ■ para.',
         {"vendas": 5},
         {"todos": "+!produzir <- perguntar_pedido; pegar_casquinha; adicionar_sorvete(creme); entregar;\n"
                   "    !produzir."},
         {"todos": "+!comecar <- perguntar_pedido; pegar_casquinha; adicionar_sorvete(creme); entregar."},
         comandos="!objetivo (repetir chamando o próprio objetivo)", estrelas=(60, 100)),

    fase("Quando dá errado",
         "O que fazer: vender 5 sorvetes mesmo com casquinhas quebrando.\n"
         "Como: quando um comando falha, o OBJETIVO falha e o robô procura um plano -!objetivo. Separe a montagem num objetivo próprio, !montar, e escreva -!montar <- jogar_fora; !montar. (jogue fora e tente de novo).\n"
         "Por quê: depois do -!montar o robô continua de onde parou (entregar). Sem ele, a falha para tudo.",
         {"vendas": 5},
         {"todos": "+!produzir <- perguntar_pedido; !montar; entregar; !produzir.\n"
                   "+!montar <- pegar_casquinha; adicionar_sorvete(creme).\n"
                   "-!montar <- jogar_fora; !montar."},
         {"todos": "+!produzir <- perguntar_pedido; pegar_casquinha; adicionar_sorvete(creme); entregar;\n"
                   "    !produzir."},
         falhas={"pegar_casquinha": 0.3}, comandos="-!objetivo · jogar_fora", estrelas=(70, 120)),

    fase("Cada um pede um sabor",
         "O que fazer: vender 6 sorvetes, cada um com o sabor que o cliente pediu.\n"
         "Como: depois de perguntar, o robô PERCEBE o pedido como uma crença, por exemplo pedido_sabor(chocolate). Use uma CONDIÇÃO depois do : no plano: +!montar : pedido_sabor(S) <- ... adicionar_sorvete(S).\n"
         "Dica: nome com letra Maiúscula (S) é uma VARIÁVEL: ela recebe o sabor que está na crença.",
         {"vendas": 6},
         {"todos": "+!produzir <- perguntar_pedido; !montar; entregar; !produzir.\n" + MONTAR},
         {"todos": "+!produzir <- perguntar_pedido; !montar; entregar; !produzir.\n"
                   "+!montar <- pegar_casquinha; adicionar_sorvete(creme).\n"
                   "-!montar <- jogar_fora; !montar."},
         sabores=["creme", "chocolate", "misto"], falhas={"pegar_casquinha": 0.15},
         comandos="condição  :  · variáveis (S) · pedido_sabor(S)", estrelas=(80, 140)),

    fase("Calda e cobertura",
         "O que fazer: vender 6 sorvetes completos: casquinha, sorvete, calda e cobertura, nessa ordem.\n"
         "Como: o robô percebe pedido_calda(K) e pedido_cobertura(T); quando o cliente não quer, o valor é nada. Escreva DOIS planos para o mesmo objetivo: +!caldar(nada) <- verdadeiro. e +!caldar(K) <- adicionar_calda(K). O robô usa o primeiro que serve.\n"
         "Dica: verdadeiro é um plano que não faz nada. Se a cobertura escorrega, -!produzir joga fora e recomeça.",
         {"vendas": 6},
         {"todos": PRODUZIR},
         {"todos": "+!produzir <- perguntar_pedido; !montar; entregar; !produzir.\n" + MONTAR},
         estacoes=TUDO, **CARDAPIO, chance_calda=0.6, chance_cobertura=0.6,
         falhas={"pegar_casquinha": 0.1, "adicionar_cobertura": 0.15},
         comandos="adicionar_calda(K) · adicionar_cobertura(T) · pedido_calda(K) · nada · verdadeiro",
         estrelas=(110, 180)),

    fase("Memória",
         "O que fazer: vender 7 sorvetes sem deixar a máquina entupir (ela entope a cada 3 sorvetes).\n"
         "Como: o robô não vê que a máquina vai entupir: ele precisa LEMBRAR quantos fez. feitos(0). numa linha sozinha é uma crença inicial. -+feitos(N + 1) troca o número antigo pelo novo. Um plano com a condição feitos(N) & N >= 3 limpa a máquina na hora certa.\n"
         "Atenção: se a máquina entupir, as vendas desta fase voltam a zero.",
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
         "O que fazer: $150 em 2:20 com dois robôs, sem perguntar duas vezes ao mesmo cliente.\n"
         "Como: cada robô tem a SUA mente: um não sabe o que o outro perguntou. Cada cliente tem um número e todos veem esperando(N). Escolha um cliente que ninguém anotou (nao anotado(N)), avise os outros com contar(todos, anotado(N)) e pergunte com perguntar(N).\n"
         "Depois de entregar, desmentir(todos, anotado(N)) apaga essa lembrança de todos. E -esperando(N) <- -anotado(N). esquece o cliente que foi embora.\n"
         "Atenção: pergunta repetida faz o cliente pagar só a metade.",
         {"dinheiro": 150, "tempo": 140},
         {"todos": COMBINADO},
         {"todos": PRODUZIR},
         estacoes=TUDO, robos=2, **CARDAPIO, chance_calda=0.5, chance_cobertura=0.5,
         falhas={"pegar_casquinha": 0.1, "adicionar_cobertura": 0.1}, chegada=(3.0, 4.5), paciencia=45.0,
         estrelas=(110, 125),
         comandos="esperando(N) · perguntar(N) · contar(todos, anotado(N)) · desmentir(todos, anotado(N))"),

    fase("Linha de produção",
         "O que fazer: $140 em 2:40 com uma linha de produção.\n"
         "Como: cada robô tem um CARGO e só usa as estações dele. O robo1 atende e faz a base (casquinha e sorvete) e deixa na bancada1; o robo2 pega, põe calda e cobertura e entrega.\n"
         "O robo2 não fala com o cliente: só sabe o pedido se o robo1 CONTAR. contar(robo2, fazer(N, K, T)) põe a crença na mente dele, e um plano +fazer(N, K, T) <- ... reage a ela.\n"
         "Dica: se a cobertura escorregar, o robo2 conta refazer(N) ao robo1, que ainda sabe o sabor.",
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
         'O que fazer: $100 em 3:20. Os clientes estão com pressa e vão embora se demorar.\n'
         'Como: acrescente uma condição de MANUTENÇÃO ao plano: +!base(N, S, K, T) enquanto esperando(N) <- ... Enquanto o plano roda, o robô confere a condição a cada instante. Se o cliente sai, ela deixa de valer: o robô para na hora ("desisti!") e o -!base joga o sorvete fora.\n'
         'Por quê: sem isso o robô termina o sorvete e só descobre no balcão que não tem para quem entregar.',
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
         "O que fazer: $120 em 2:40. Às vezes o cliente muda o sabor depois de pedir.\n"
         "Como: só o robo1 (atendente) percebe a mudança: a percepção anotou(N, S, K, T) dele muda. Ele lembra o que contou (contei(N, ...)); quando os dois não batem, ele CORRIGE a mente do robo2: desmentir(robo2, pedido velho) e contar(robo2, pedido novo).\n"
         "No robo2, -pedido(...)[fonte(robo1)] reage quando foi o robo1 que desmentiu, e desistir(fazer(N)) LARGA o sorvete velho. O +pedido novo começa outro.\n"
         "Dica: [fonte(robo1)] diz de quem veio a crença. Quando o próprio robô esquece, a fonte é eu.",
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
         "O que fazer: $200 em 2:30 com 4 robôs: atendente, dois sorveteiros (mesmo programa) e confeiteiro.\n"
         "Como: o atendente só passa um pedido a quem está livre, e ninguém conta isso a ele: ele DEDUZ com uma REGRA: disponivel(R) :- sorveteiro(R) & nao ocupado(R). A crença disponivel(R) vale sempre que as condições valem, sem ninguém adicioná-la.\n"
         "Ao passar o pedido, o atendente faz +ocupado(R); quando termina, o sorveteiro faz desmentir(robo1, ocupado(Eu)) e disponivel(R) volta a valer sozinha.\n"
         "Dica: meu_nome(Eu) é o nome do próprio robô. Cada calda dá 5 doses: -!caldar repõe e tenta de novo.",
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
         "O que fazer: chegar a 4 robôs e $150 no caixa.\n"
         "Como: o GERENTE é um agente sem corpo: percebe dinheiro(D), preco(robo, P) e robos(N) e pode comprar(robo). Cada robô novo segue a janela Todos os robôs.\n"
         "O robô NOVO não ouviu os contar(todos, anotado(N)) de antes. consultar(todos, anotado(_N)) PERGUNTA aos colegas: cada um responde com as crenças anotado(...) que tem.\n"
         "Dica: a crença cheguei. (inicial) faz o novato consultar só uma vez.",
         {"robos": 4, "dinheiro": 150},
         {"todos": COMBINADO_FRANQUIA,
          "gerente": "+dinheiro(D) : preco(robo, P) & robos(N) & N < 4 & D >= P <- comprar(robo)."},
         {"todos": COMBINADO, "gerente": "+dinheiro(D) : D > 1000 <- imprimir(\"rico!\")."},
         estacoes=TUDO, **CARDAPIO, chance_calda=0.5, chance_cobertura=0.5,
         falhas={"pegar_casquinha": 0.1, "adicionar_cobertura": 0.1}, chegada=(4.0, 6.0), paciencia=50.0,
         estrelas=(160, 200), comandos="agente gerente · comprar(robo) · consultar(todos, crença) · cheguei"),

    fase("A sorveteria completa",
         "O que fazer: $350 em 5:00 com 4 robôs: dois atendentes (robo1 e robo2) e dois sorveteiros (robo3 e robo4), todos trabalhando ao mesmo tempo.\n"
         "Como (atendentes): combinam quem atende cada cliente (contar(O, anotado(N)) ao colega), DEDUZEM quem está livre (regra), contam ao colega quem ocuparam, corrigem o sorveteiro quando o cliente muda de ideia e, quando recebem pronto(N, B), buscam o sorvete na bancada B e entregam.\n"
         "Como (sorveteiros): sabem QUEM pediu cada sorvete (+pedido(...)[fonte(A)]), largam o pedido velho (desistir) e o sorvete de quem foi embora (enquanto), deixam o pronto na SUA bancada e avisam o atendente.\n"
         "Dica: -esperando(N) é a hora de esquecer o cliente (anotado, contei): assim as mentes não acumulam lixo.",
         {"dinheiro": 350, "tempo": 300},
         {"robo1": ATENDENTE_FINAL, "robo2": ATENDENTE_FINAL, "todos": SORVETEIRO_FINAL},
         {"robo1": "+!atender <- perguntar_pedido; !atender.", "robo2": "+!atender <- perguntar_pedido; !atender.",
          "todos": "+pedido(N, S, K, T) <- imprimir(N, S, K, T)."},
         estacoes=TUDO + ["bancada1", "bancada2"], robos=4, **CARDAPIO, chance_calda=0.6, chance_cobertura=0.6,
         calda_doses=6,
         maquina_entope=6, muda_ideia=0.25,
         falhas={"pegar_casquinha": 0.1, "adicionar_cobertura": 0.12},
         cargos={"robo1": ("atendente", ["balcao", "bancada1", "bancada2"]),
                 "robo2": ("atendente", ["balcao", "bancada1", "bancada2"]),
                 "robo3": ("sorveteiro", ["armazem", "maquina", "caldas", "coberturas", "bancada1"]),
                 "robo4": ("sorveteiro", ["armazem", "maquina", "caldas", "coberturas", "bancada2"])},
         chegada=(2.6, 3.8), paciencia=45.0, max_fila=6, estrelas=(240, 280),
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
