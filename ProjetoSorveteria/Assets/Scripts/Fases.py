"""As fases da campanha. Cada fase é fixa: estações, robôs, cardápio, objetivo e lição.

Como o cardápio de cada fase não muda, o programa de exemplo e a solução sempre servem para ela.
A solução de cada fase é a que o modo demonstração digita (e o botão "Solução" mostra).
"""

MONTAR = ("+!montar : pedido_sabor(S) <- pegar_casquinha; adicionar_sorvete(S).\n"
          "-!montar <- jogar_fora; !montar.")
COBRIR = ("+!cobrir : pedido_cobertura(C) <- adicionar_cobertura(C).\n"
          "+!cobrir : nao pedido_cobertura(_) <- verdadeiro.")
FAZER_COMANDA = ("+!fazer(N, S, C) <- pegar_casquinha; adicionar_sorvete(S); !cobrir(C); entregar_para(N).\n"
                 "-!fazer(N, S, C) : esperando(N) <- jogar_fora; !fazer(N, S, C).\n"
                 "-!fazer(_N, _S, _C) <- jogar_fora.\n"
                 "+!cobrir(nada) <- verdadeiro.\n"
                 "+!cobrir(C) <- adicionar_cobertura(C).")
PRODUZIR_COMPLETO = ("+!produzir <- perguntar_pedido; !montar; !cobrir; entregar; !produzir.\n"
                     "-!produzir <- jogar_fora; !produzir.\n"
                     + MONTAR + "\n" + COBRIR)


def fase(titulo, licao, objetivo, solucao, inicial=None, **kw):
    base = {"titulo": titulo, "licao": licao, "objetivo": objetivo, "solucao": solucao,
            "inicial": inicial or {alvo: "" for alvo in solucao},
            "estacoes": ["armazem", "maquina", "balcao"], "robos": 1, "sabores": ["creme"],
            "coberturas": [], "chance_cobertura": 0.0, "falhas": {}, "chegada": (5.0, 8.0),
            "paciencia": 70.0, "max_fila": 5, "maquina_entope": 0, "estrelas": (60, 120),
            "comandos": "", "comandas": False, "maquina_trava": False}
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

    fase("Com ou sem cobertura",
         "Alguns clientes querem cobertura (granulado ou cereja), outros não.\n"
         "Com vários planos para o mesmo objetivo, o robô testa de cima para baixo e usa o PRIMEIRO "
         "cuja condição vale. nao inverte uma condição; verdadeiro sozinho é um plano que não faz nada.\n"
         "Se a cobertura escorrega, o sorvete estraga: -!produzir joga fora e recomeça (ele lembra o "
         "pedido).",
         {"vendas": 6},
         {"todos": PRODUZIR_COMPLETO},
         {"todos": "+!produzir <- perguntar_pedido; !montar; entregar; !produzir.\n" + MONTAR},
         estacoes=["armazem", "maquina", "coberturas", "balcao"], sabores=["creme", "chocolate", "misto"],
         coberturas=["granulado", "cereja"], chance_cobertura=0.6,
         falhas={"pegar_casquinha": 0.1, "adicionar_cobertura": 0.15},
         comandos="adicionar_cobertura(C) · pedido_cobertura(C) · nao · verdadeiro", estrelas=(100, 170)),

    fase("Dois robôs",
         "Chegou o robo2! A janela \"Todos os robôs\" vale para os dois: cada robô é um AGENTE, com "
         "suas próprias crenças, então cada um pergunta e atende o SEU cliente.\n"
         "Os clientes estão com pressa: são 12 vendas em 1:40, difícil demais para um robô só.\n"
         "Se um cliente desistir antes da entrega, entregar falha e -!produzir recomeça.",
         {"vendas": 12, "tempo": 100},
         {"todos": PRODUZIR_COMPLETO},
         {"todos": PRODUZIR_COMPLETO},
         estacoes=["armazem", "maquina", "coberturas", "balcao"], robos=2,
         sabores=["creme", "chocolate", "misto"], coberturas=["granulado", "cereja"], chance_cobertura=0.5,
         falhas={"pegar_casquinha": 0.1}, chegada=(3.0, 5.0), paciencia=40.0, estrelas=(70, 85),
         comandos="vários agentes com o mesmo programa"),

    fase("Memória",
         "A máquina ENTOPE a cada 3 sorvetes e precisa de limpar. O robô não percebe isso: ele precisa "
         "LEMBRAR.\n"
         "feitos(0). sozinho numa linha é uma crença inicial. -+feitos(N + 1) troca a crença antiga "
         "pela nova. Com uma comparação (N >= 3) na condição, ele limpa na hora certa.\n"
         "Se a máquina entupir, as vendas desta fase voltam a zero.",
         {"vendas": 8},
         {"todos": "feitos(0).\n"
                   "+!produzir <- perguntar_pedido; !montar; !cobrir; entregar; !produzir.\n"
                   "-!produzir <- jogar_fora; !produzir.\n"
                   "+!montar : feitos(N) & N >= 3 <- limpar; -+feitos(0); !montar.\n"
                   "+!montar : pedido_sabor(S) & feitos(N) <- pegar_casquinha; adicionar_sorvete(S);\n"
                   "    -+feitos(N + 1).\n"
                   "-!montar <- jogar_fora; !montar.\n" + COBRIR},
         {"todos": PRODUZIR_COMPLETO},
         estacoes=["armazem", "maquina", "coberturas", "balcao"], sabores=["creme", "chocolate", "misto"],
         coberturas=["granulado", "cereja"], chance_cobertura=0.5, falhas={"pegar_casquinha": 0.1},
         maquina_entope=3, estrelas=(130, 200), comandos="crenças próprias · -+crenca · limpar · N >= 3"),

    fase("Linha de produção",
         "Agora cada robô tem a SUA janela. O robo1 monta a base, deixa na bancada e CONTA ao robo2: "
         "contar(robo2, pronto) coloca a crença pronto na cabeça do robo2.\n"
         "O robo2 não tem objetivo inicial: ele REAGE ao evento +pronto. Uma crença que ele já tem não gera "
         "evento de novo, então ele apaga o recado assim que lê (-pronto).\n"
         "O pedido viaja junto com o sorvete.",
         {"vendas": 12, "tempo": 150},
         {"robo1": "+!produzir <- perguntar_pedido; !montar; deixar_na_bancada; contar(robo2, pronto);\n"
                   "    !produzir.\n"
                   "-!produzir <- jogar_fora; !produzir.\n" + MONTAR,
          "robo2": "+pronto <- -pronto; !finalizar.\n"
                   "+!finalizar <- pegar_da_bancada; !cobrir; entregar.\n"
                   "-!finalizar <- jogar_fora.\n"
                   "+!cobrir : pedido_cobertura(C) <- adicionar_cobertura(C).\n"
                   "+!cobrir <- verdadeiro."},
         {"robo1": PRODUZIR_COMPLETO, "robo2": "+pronto <- dancar."},
         estacoes=["armazem", "maquina", "bancada", "coberturas", "balcao"], robos=2,
         sabores=["creme", "chocolate", "misto"], coberturas=["granulado", "cereja"], chance_cobertura=0.8,
         falhas={"pegar_casquinha": 0.1}, chegada=(3.5, 5.5), paciencia=45.0, estrelas=(110, 135),
         comandos="contar(robo, crença) · deixar_na_bancada · pegar_da_bancada · -crença"),

    fase("Atendente e sorveteiro",
         "O robo1 agora só ATENDE: perguntar_pedido dá ao cliente uma senha e o robo1 percebe "
         "anotou(N, S, C): senha, sabor e cobertura (nada = sem cobertura).\n"
         "O robo2 fica na cozinha e não vê os clientes: ele só sabe o que o robo1 CONTAR. Mande a comanda "
         "inteira com contar(robo2, pedido(N, S, C)); o robo2 faz e leva com entregar_para(N).\n"
         "Se o cliente N foi embora, esperando(N) deixa de valer: aí é só jogar fora.",
         {"vendas": 8},
         {"robo1": "+!atender <- perguntar_pedido; !passar; !atender.\n"
                   "+!passar : anotou(N, S, C) <- contar(robo2, pedido(N, S, C)).",
          "robo2": "+pedido(N, S, C) <- -pedido(N, S, C); !fazer(N, S, C).\n" + FAZER_COMANDA},
         {"robo1": "+!atender <- perguntar_pedido; !atender.",
          "robo2": "+pedido(N, S, C) <- imprimir(\"o robo1 contou: senha\", N, S, C)."},
         estacoes=["armazem", "maquina", "coberturas", "balcao"], robos=2, comandas=True,
         sabores=["creme", "chocolate", "misto"], coberturas=["granulado", "cereja"], chance_cobertura=0.5,
         falhas={"pegar_casquinha": 0.1}, chegada=(5.0, 8.0), paciencia=80.0, estrelas=(75, 100),
         comandos="anotou(N, S, C) · contar(robo2, pedido(N, S, C)) · entregar_para(N) · esperando(N)"),

    fase("O zelador",
         "A máquina entope a cada 3 sorvetes, mas o robo1 não quer parar de trabalhar para limpar.\n"
         "pedir(robo2, limpar_maquina) dá ao robo2 o OBJETIVO limpar_maquina: aparece o evento "
         "+!limpar_maquina na cabeça dele. O robo1 não espera, segue trabalhando.\n"
         "Nesta fase a máquina entupida só falha (não zera as vendas).",
         {"vendas": 9},
         {"robo1": "feitos(0).\n"
                   "+!produzir <- perguntar_pedido; !montar; !cobrir; entregar; !produzir.\n"
                   "-!produzir <- jogar_fora; !produzir.\n"
                   "+!montar : feitos(N) & N >= 3 <- pedir(robo2, limpar_maquina); -+feitos(0); !montar.\n"
                   "+!montar : pedido_sabor(S) & feitos(N) <- pegar_casquinha; adicionar_sorvete(S);\n"
                   "    -+feitos(N + 1).\n"
                   "-!montar <- jogar_fora; !montar.\n" + COBRIR,
          "robo2": "+!limpar_maquina <- limpar."},
         {"robo1": PRODUZIR_COMPLETO, "robo2": "+!limpar_maquina <- dancar."},
         estacoes=["armazem", "maquina", "coberturas", "balcao"], robos=2, maquina_entope=3, maquina_trava=True,
         sabores=["creme", "chocolate", "misto"], coberturas=["granulado", "cereja"], chance_cobertura=0.5,
         falhas={"pegar_casquinha": 0.1}, estrelas=(90, 120),
         comandos="pedir(robo, objetivo) · +!objetivo vindo de outro agente"),

    fase("A equipe",
         "Dois sorveteiros, robo2 e robo3, com o MESMO programa (janela Todos os robôs). O atendente "
         "reveza os pedidos entre eles: o destino do contar pode ser uma VARIÁVEL.\n"
         "vez(robo2) e depois(robo2, robo3) são crenças do atendente: contar(R, ...) manda para quem está "
         "na vez, e -+vez(R2) passa a vez.\n"
         "Os clientes chegam rápido: 12 vendas em 1:20. Um sorveteiro sozinho não dá conta.",
         {"vendas": 12, "tempo": 80},
         {"robo1": "vez(robo2).\n"
                   "depois(robo2, robo3).\n"
                   "depois(robo3, robo2).\n"
                   "+!atender <- perguntar_pedido; !passar; !atender.\n"
                   "+!passar : anotou(N, S, C) & vez(R) & depois(R, R2) <- contar(R, pedido(N, S, C));\n"
                   "    -+vez(R2).",
          "todos": "+pedido(N, S, C) <- -pedido(N, S, C); !fazer(N, S, C).\n" + FAZER_COMANDA},
         {"robo1": "+!atender <- perguntar_pedido; !passar; !atender.\n"
                   "+!passar : anotou(N, S, C) <- contar(robo2, pedido(N, S, C)).",
          "todos": "+pedido(N, S, C) <- -pedido(N, S, C); !fazer(N, S, C).\n" + FAZER_COMANDA},
         estacoes=["armazem", "maquina", "coberturas", "balcao"], robos=3, comandas=True,
         sabores=["creme", "chocolate", "misto"], coberturas=["granulado", "cereja"], chance_cobertura=0.5,
         falhas={"pegar_casquinha": 0.1}, chegada=(3.0, 5.0), paciencia=70.0, estrelas=(62, 72),
         comandos="destino em variável: contar(R, ...) · vez(R) · -+vez(R2)"),

    fase("A franquia",
         "O GERENTE é um agente sem corpo: não faz sorvete, mas percebe dinheiro(D), preco(robo, P) e "
         "robos(N), e pode comprar(robo).\n"
         "Cada robô novo segue a janela \"Todos os robôs\" e começa a trabalhar na hora.\n"
         "Meta final: 4 robôs e $120 no caixa para abrir a FRANQUIA. Aqui só o gerente compra.",
         {"robos": 4, "dinheiro": 120},
         {"todos": PRODUZIR_COMPLETO,
          "gerente": "+dinheiro(D) : preco(robo, P) & robos(N) & N < 4 & D >= P <- comprar(robo)."},
         {"todos": PRODUZIR_COMPLETO, "gerente": "+dinheiro(D) : D > 1000 <- imprimir(\"rico!\")."},
         estacoes=["armazem", "maquina", "coberturas", "balcao"], sabores=["creme", "chocolate", "misto"],
         coberturas=["granulado", "cereja"], chance_cobertura=0.5,
         falhas={"pegar_casquinha": 0.1, "adicionar_cobertura": 0.1}, chegada=(4.0, 6.0), paciencia=50.0,
         estrelas=(260, 340), comandos="agente gerente · dinheiro(D) · preco(robo, P) · comprar(robo)"),
]

PRECOS_ROBO = [30, 45, 60, 80, 100]
NOMES_JANELA = {"todos": "Todos os robôs", "gerente": "Gerente"}


def nome_janela(alvo: str) -> str:
    return NOMES_JANELA.get(alvo, alvo)


def texto_objetivo(f: dict) -> str:
    o = f["objetivo"]
    if "robos" in o:
        return f"{o['robos']} robôs e ${o['dinheiro']} no caixa"
    txt = f"{o['vendas']} venda" + ("s" if o["vendas"] > 1 else "") + " certa" + ("s" if o["vendas"] > 1 else "")
    if o.get("tempo"):
        txt += f" em {o['tempo'] // 60}:{o['tempo'] % 60:02d}"
    return txt
