// Testes da biblioteca BDI. Os mesmos casos estão em python/tests/test_bdi.py e test_asl.py.
// Sem framework externo: cada teste é uma função; verificar() conta as falhas.
#include <cstdio>
#include <iostream>
#include <string>
#include <vector>

#include "bdi/bdi.hpp"
#include "../exemplos/pasta_agentes.hpp"

using namespace bdi;

int falhas = 0;
std::string teste_atual;

void verificar(bool condicao, const std::string& o_que) {
    if (!condicao) {
        std::cout << "  FALHOU em " << teste_atual << ": " << o_que << "\n";
        falhas++;
    }
}

// Ligações em texto, para comparar fácil: {Item: leite, Q: 20} -> "Item=leite Q=20"
std::string texto(const std::optional<Ligacoes>& ligacoes) {
    if (!ligacoes) {
        return "nada";
    }
    std::string saida;
    for (const auto& [variavel, valor] : *ligacoes) {
        saida += (saida.empty() ? "" : " ") + variavel + "=" + valor.para_texto();
    }
    return saida;
}

std::vector<std::string> textos_dos_eventos(const Agente& agente) {
    std::vector<std::string> textos;
    for (const Evento& evento : agente.eventos) {
        textos.push_back(evento.texto());
    }
    return textos;
}

// Guarda as ações feitas; as ações em "falhas" devolvem false.
class AmbienteDeTeste : public Ambiente {
public:
    std::vector<Crenca> percepcoes;
    std::vector<std::string> feitas;
    std::vector<std::string> falhas;

    std::vector<Crenca> perceber(Agente&) override { return percepcoes; }

    bool executar(Agente&, const Crenca& acao) override {
        feitas.push_back(acao.texto());
        for (const std::string& f : falhas) {
            if (f == acao.texto()) {
                return false;
            }
        }
        return true;
    }
};

using Lista = std::vector<std::string>;

// ----- unificação ------------------------------------------------------------------------

void unificar_liga_variaveis() {
    auto lig = unificar(Crenca("estoque", {"leite", "Q"}), Crenca("estoque", {"leite", 20}), {});
    verificar(texto(lig) == "Q=20", "Q ligado a 20");
}

void unificar_falha_com_predicado_ou_valor_diferente() {
    verificar(!unificar(Crenca("estoque", {"leite"}), Crenca("preco", {"leite"}), {}), "predicado");
    verificar(!unificar(Crenca("estoque", {"leite"}), Crenca("estoque", {"ovo"}), {}), "valor");
    verificar(!unificar(Crenca("estoque", {"leite"}), Crenca("estoque", {"leite", 1}), {}), "aridade");
}

void unificar_respeita_ligacao_existente() {
    verificar(texto(unificar(Crenca("par", {"X", "X"}), Crenca("par", {1, 1}), {})) == "X=1", "X=1");
    verificar(!unificar(Crenca("par", {"X", "X"}), Crenca("par", {1, 2}), {}), "X nao pode ser 1 e 2");
    verificar(!unificar(Crenca("p", {"X"}), Crenca("p", {5}), {{"X", 4}}), "X ja era 4");
}

void variavel_anonima_aceita_tudo_e_nao_liga() {
    verificar(texto(unificar(Crenca("par", {"_", "_"}), Crenca("par", {1, 2}), {})) == "", "nada ligado");
}

// ----- base de crenças --------------------------------------------------------------------

void base_nao_repete_crenca() {
    BaseDeCrencas base;
    verificar(base.adicionar(Crenca("maquina_livre")), "primeira vez entra");
    verificar(!base.adicionar(Crenca("maquina_livre")), "segunda vez nao entra");
    verificar(base.tamanho() == 1, "uma crenca so");
}

void base_consulta_varias_respostas() {
    BaseDeCrencas base;
    base.adicionar(Crenca("estoque", {"leite", 20}));
    base.adicionar(Crenca("estoque", {"ovo", 6}));
    std::vector<Ligacoes> respostas = base.consultar(Crenca("estoque", {"Item", "Q"}));
    verificar(respostas.size() == 2, "duas respostas");
    verificar(texto(respostas[0]) == "Item=leite Q=20", "primeira resposta");
    verificar(texto(respostas[1]) == "Item=ovo Q=6", "segunda resposta");
    verificar(texto(base.consultar_primeiro(Crenca("estoque", {"ovo", "Q"}))) == "Q=6", "ovo");
    verificar(!base.consultar_primeiro(Crenca("estoque", {"sal", "Q"})), "sal nao existe");
}

void base_remove_por_padrao() {
    BaseDeCrencas base;
    base.adicionar(Crenca("estoque", {"leite", 20}));
    std::optional<Crenca> removida = base.remover(Crenca("estoque", {"leite", "_"}));
    verificar(removida && removida->texto() == "estoque(leite, 20)", "removeu a certa");
    verificar(base.tamanho() == 0, "base vazia");
    verificar(!base.remover(Crenca("estoque", {"leite", "_"})), "nada mais para remover");
}

// ----- eventos ----------------------------------------------------------------------------

void mudar_crencas_gera_eventos() {
    Agente agente("ag");
    agente.adicionar_crenca(Crenca("maquina_livre"));
    agente.adicionar_crenca(Crenca("maquina_livre"));       // repetida: sem evento
    agente.remover_crenca(Crenca("maquina_livre"));
    agente.remover_crenca(Crenca("maquina_livre"));         // já não existe: sem evento
    agente.adicionar_objetivo(Crenca("produzir"));
    verificar(textos_dos_eventos(agente) == Lista{"+maquina_livre", "-maquina_livre", "+!produzir"},
              "tres eventos");
}

// ----- planos -----------------------------------------------------------------------------

void escolhe_o_primeiro_plano_cujo_contexto_vale() {
    AmbienteDeTeste ambiente;
    Agente agente("ag");
    ambiente.adicionar_agente(agente);
    auto ocupada = [](const BaseDeCrencas& crencas, const Ligacoes& lig) {
        return crencas.consultar_primeiro(Crenca("maquina_ocupada"), lig);
    };
    auto livre = [](const BaseDeCrencas& crencas, const Ligacoes& lig) {
        return crencas.consultar_primeiro(Crenca("maquina_livre"), lig);
    };
    agente.adicionar_plano(Plano("+!", Crenca("produzir", {"S"}), ocupada, {fazer("esperar")}));
    agente.adicionar_plano(Plano("+!", Crenca("produzir", {"S"}), livre, {fazer("bater", {"S"})}));
    agente.adicionar_plano(Plano("+!", Crenca("produzir", {"S"}), sempre, {fazer("desistir")}));
    agente.crencas.adicionar(Crenca("maquina_livre"));

    std::vector<Opcao> opcoes = agente.planos_aplicaveis(Evento("+!", Crenca("produzir", {"morango"})));
    verificar(opcoes.size() == 2 && opcoes[0].plano.numero == 2 && opcoes[1].plano.numero == 3,
              "planos 2 e 3 aplicaveis");
    verificar(texto(opcoes[0].ligacoes) == "S=morango", "S ligado");

    agente.adicionar_objetivo(Crenca("produzir", {"morango"}));
    ambiente.rodar();
    verificar(ambiente.feitas == Lista{"bater(morango)"}, "rodou o plano 2");
}

void contexto_pode_ligar_novas_variaveis() {
    AmbienteDeTeste ambiente;
    Agente agente("ag");
    ambiente.adicionar_agente(agente);
    auto tem_leite = [](const BaseDeCrencas& crencas, const Ligacoes& lig) {
        return crencas.consultar_primeiro(Crenca("estoque", {"leite", "Q"}), lig);
    };
    agente.adicionar_plano(Plano("+!", Crenca("mostrar"), tem_leite, {fazer("dizer", {"Q"})}));
    agente.crencas.adicionar(Crenca("estoque", {"leite", 20}));
    agente.adicionar_objetivo(Crenca("mostrar"));
    ambiente.rodar();
    verificar(ambiente.feitas == Lista{"dizer(20)"}, "Q veio do contexto");
}

void so_acao_no_ambiente_gasta_o_ciclo() {
    AmbienteDeTeste ambiente;
    Agente agente("ag");
    ambiente.adicionar_agente(agente);
    agente.adicionar_plano(Plano("+!", Crenca("g"), sempre, {
        fazer("a"), crer("feito", {"a"}), esquecer("feito", {"_"}), fazer("b"), crer("fim")}));
    agente.adicionar_objetivo(Crenca("g"));
    agente.ciclo();                      // trata +!g e anda até a 1ª ação
    verificar(ambiente.feitas == Lista{"a"}, "ciclo 1");
    agente.ciclo();                      // crer e esquecer não gastam o ciclo: já faz b
    verificar(ambiente.feitas == Lista{"a", "b"}, "ciclo 2");
    verificar(!agente.crencas.contem(Crenca("feito", {"a"})), "ciclo 2: feito saiu");
    verificar(!agente.crencas.contem(Crenca("fim")), "ciclo 2: fim ainda nao");
    agente.ciclo();
    verificar(agente.crencas.contem(Crenca("fim")), "ciclo 3: fim");
}

void todos_os_eventos_do_ciclo_sao_tratados() {
    AmbienteDeTeste ambiente;
    Agente agente("ag");
    ambiente.adicionar_agente(agente);
    agente.adicionar_plano(Plano("+", Crenca("viu", {"X"}), sempre, {fazer("olhar", {"X"})}));
    for (int n : {1, 2, 3}) {
        agente.adicionar_crenca(Crenca("viu", {n}));
    }
    agente.ciclo();
    verificar(agente.eventos.empty(), "os 3 eventos foram tratados");
    verificar(agente.intencoes.size() == 3, "3 intencoes");
    verificar(ambiente.feitas == Lista{"olhar(1)"}, "so uma acao por ciclo");
    ambiente.rodar();
    verificar(ambiente.feitas == Lista{"olhar(1)", "olhar(2)", "olhar(3)"}, "as outras depois");
}

void subobjetivo_empilha_na_mesma_intencao() {
    AmbienteDeTeste ambiente;
    Agente agente("ag");
    ambiente.adicionar_agente(agente);
    agente.adicionar_plano(Plano("+!", Crenca("principal"), sempre, {
        fazer("antes"), alcancar("sub", {7}), fazer("depois")}));
    agente.adicionar_plano(Plano("+!", Crenca("sub", {"N"}), sempre, {fazer("dentro", {"N"})}));
    agente.adicionar_objetivo(Crenca("principal"));
    ambiente.rodar();
    verificar(ambiente.feitas == Lista{"antes", "dentro(7)", "depois"}, "ordem");
}

void intencoes_intercaladas_round_robin() {
    AmbienteDeTeste ambiente;
    Agente agente("ag");
    ambiente.adicionar_agente(agente);
    agente.adicionar_plano(Plano("+!", Crenca("a"), sempre, {fazer("a1"), fazer("a2"), fazer("a3")}));
    agente.adicionar_plano(Plano("+!", Crenca("b"), sempre, {fazer("b1"), fazer("b2"), fazer("b3")}));
    agente.adicionar_objetivo(Crenca("a"));
    agente.adicionar_objetivo(Crenca("b"));
    ambiente.rodar();
    verificar(ambiente.feitas == Lista{"a1", "b1", "a2", "b2", "a3", "b3"}, "intercaladas");
}

// ----- falhas -----------------------------------------------------------------------------

void falha_de_acao_dispara_menos_objetivo() {
    AmbienteDeTeste ambiente;
    Agente agente("ag");
    ambiente.adicionar_agente(agente);
    ambiente.falhas = {"quebrar"};
    agente.adicionar_plano(Plano("+!", Crenca("g"), sempre, {fazer("quebrar"), fazer("nunca")}));
    agente.adicionar_plano(Plano("-!", Crenca("g"), sempre, {fazer("consertar")}));
    agente.adicionar_objetivo(Crenca("g"));
    ambiente.rodar();
    verificar(ambiente.feitas == Lista{"quebrar", "consertar"}, "rodou o -!g");
}

void objetivo_sem_plano_dispara_menos_objetivo() {
    AmbienteDeTeste ambiente;
    Agente agente("ag");
    ambiente.adicionar_agente(agente);
    agente.adicionar_plano(Plano("-!", Crenca("g", {"X"}), sempre, {fazer("desculpa", {"X"})}));
    agente.adicionar_objetivo(Crenca("g", {1}));
    ambiente.rodar();
    verificar(ambiente.feitas == Lista{"desculpa(1)"}, "rodou o -!g(1)");
}

void falha_sem_tratador_abandona_a_intencao() {
    AmbienteDeTeste ambiente;
    Agente agente("ag");
    ambiente.adicionar_agente(agente);
    ambiente.falhas = {"quebrar"};
    agente.adicionar_plano(Plano("+!", Crenca("g"), sempre, {fazer("quebrar"), fazer("nunca")}));
    agente.adicionar_objetivo(Crenca("g"));
    ambiente.rodar();
    verificar(ambiente.feitas == Lista{"quebrar"}, "parou na falha");
    verificar(agente.intencoes.empty(), "sem intencoes");
}

void falha_sobe_para_o_objetivo_pai() {
    AmbienteDeTeste ambiente;
    Agente agente("ag");
    ambiente.adicionar_agente(agente);
    ambiente.falhas = {"quebrar"};
    agente.adicionar_plano(Plano("+!", Crenca("pai"), sempre, {alcancar("filho"), fazer("nunca")}));
    agente.adicionar_plano(Plano("+!", Crenca("filho"), sempre, {fazer("quebrar")}));
    agente.adicionar_plano(Plano("-!", Crenca("pai"), sempre, {fazer("plano_b")}));
    agente.adicionar_objetivo(Crenca("pai"));
    ambiente.rodar();
    verificar(ambiente.feitas == Lista{"quebrar", "plano_b"}, "o pai tratou");
}

void laco_que_repete_o_objetivo_nao_cresce_a_pilha() {
    AmbienteDeTeste ambiente;
    Agente agente("ag");
    ambiente.adicionar_agente(agente);
    agente.adicionar_plano(Plano("+!", Crenca("andar"), sempre, {fazer("passo"), alcancar("andar")}));
    agente.adicionar_objetivo(Crenca("andar"));
    for (int i = 0; i < 50; i++) {
        agente.ciclo();
    }
    verificar(ambiente.feitas.size() == 50, "50 passos");
    verificar(agente.intencoes[0].quadros.size() == 1, "pilha com 1 quadro");
}

void laco_so_de_pensamento_nao_trava_o_ciclo() {
    AmbienteDeTeste ambiente;
    Agente agente("ag");
    ambiente.adicionar_agente(agente);
    agente.adicionar_plano(Plano("+!", Crenca("pensar"), sempre, {crer("ideia"), alcancar("pensar")}));
    agente.adicionar_objetivo(Crenca("pensar"));
    agente.ciclo();                      // para no limite de passos por ciclo
    verificar(agente.ocupado(), "continua no proximo ciclo");
}

void desistir_larga_a_intencao() {
    AmbienteDeTeste ambiente;
    Agente agente("ag");
    ambiente.adicionar_agente(agente);
    agente.adicionar_plano(Plano("+!", Crenca("andar"), sempre, {fazer("passo"), alcancar("andar")}));
    agente.adicionar_plano(Plano("+", Crenca("parar"), sempre, {desistir("andar"), fazer("sentar")}));
    agente.adicionar_objetivo(Crenca("andar"));
    for (int i = 0; i < 3; i++) {
        agente.ciclo();
    }
    agente.adicionar_crenca(Crenca("parar"));
    ambiente.rodar();
    verificar(ambiente.feitas == Lista{"passo", "passo", "passo", "passo", "sentar"}, "parou de andar");
    verificar(agente.intencoes.empty(), "sem intencoes");
}

void desistir_pelo_programa_com_variavel() {
    AmbienteDeTeste ambiente;
    Agente agente("ag");
    ambiente.adicionar_agente(agente);
    agente.adicionar_plano(Plano("+!", Crenca("ir", {"X"}), sempre, {fazer("passo", {"X"}), alcancar("ir", {"X"})}));
    agente.adicionar_objetivo(Crenca("ir", {"casa"}));
    agente.adicionar_objetivo(Crenca("ir", {"escola"}));
    agente.ciclo();
    verificar(agente.desistir(Crenca("ir", {"_"})) == 2, "largou as 2");
    verificar(!agente.ocupado(), "nada mais a fazer");
}

// ----- percepção e comunicação ------------------------------------------------------------

void percepcoes_viram_crencas_e_eventos() {
    AmbienteDeTeste ambiente;
    Agente agente("ag");
    ambiente.adicionar_agente(agente);
    agente.adicionar_plano(Plano("+", Crenca("maquina_ocupada"), sempre, {fazer("reagir")}));
    ambiente.percepcoes = {Crenca("maquina_livre")};
    agente.ciclo();
    verificar(agente.crencas.buscar(Crenca("maquina_livre"))->fonte == "percepcao", "fonte percepcao");
    ambiente.percepcoes = {Crenca("maquina_ocupada")};
    agente.ciclo();
    verificar(!agente.crencas.contem(Crenca("maquina_livre")), "livre saiu");
    verificar(agente.crencas.contem(Crenca("maquina_ocupada")), "ocupada entrou");
    verificar(ambiente.feitas == Lista{"reagir"}, "+maquina_ocupada tratado no mesmo ciclo");
}

void contar_guarda_a_fonte_e_gera_evento() {
    AmbienteDeTeste ambiente;
    Agente ana("ana");
    Agente beto("beto");
    ambiente.adicionar_agente(ana);
    ambiente.adicionar_agente(beto);
    ana.adicionar_plano(Plano("+!", Crenca("avisar"), sempre, {contar_para("beto", "chuva", {3})}));
    beto.adicionar_plano(Plano("+", Crenca("chuva", {"N"}), sempre, {fazer("abrir_guarda_chuva", {"N"})}));
    ana.adicionar_objetivo(Crenca("avisar"));
    ambiente.rodar();
    verificar(beto.crencas.buscar(Crenca("chuva", {3}))->fonte == "ana", "fonte = ana");
    verificar(ambiente.feitas == Lista{"abrir_guarda_chuva(3)"}, "beto reagiu");
}

void contar_para_quem_nao_existe_falha() {
    AmbienteDeTeste ambiente;
    Agente agente("ag");
    ambiente.adicionar_agente(agente);
    agente.adicionar_plano(Plano("+!", Crenca("g"), sempre, {contar_para("ninguem", "oi")}));
    agente.adicionar_plano(Plano("-!", Crenca("g"), sempre, {fazer("sem_destino")}));
    agente.adicionar_objetivo(Crenca("g"));
    ambiente.rodar();
    verificar(ambiente.feitas == Lista{"sem_destino"}, "falhou e tratou");
}

// Como no RoboCup: a mensagem vai "pelo rádio" em vez de direto para o agente.
class AmbienteComRadio : public AmbienteDeTeste {
public:
    std::vector<std::string> radio;

    bool entregar(Agente& remetente, const std::string& destino, const Crenca& crenca) override {
        radio.push_back(remetente.nome + " -> " + destino + ": " + crenca.texto());
        return true;
    }
};

void entregar_pode_ser_sobrescrito() {
    AmbienteComRadio ambiente;
    Agente agente("camisa10");
    ambiente.adicionar_agente(agente);
    agente.adicionar_plano(Plano("+!", Crenca("avisar"), sempre, {contar_para("time", "tenho_bola")}));
    agente.adicionar_objetivo(Crenca("avisar"));
    ambiente.rodar();
    verificar(ambiente.radio == Lista{"camisa10 -> time: tenho_bola"}, "foi pelo radio");
}

// ----- o leitor de .asl (os mesmos casos de python/tests/test_asl.py) -----------------------

const std::string LOJA_ASL = R"(
carteira(500).
preco(pao, 7).
preco(leite, 5).
pode_pagar(P) :- preco(P, V) & carteira(D) & D >= V.

+!comprar(P) : pode_pagar(P) & preco(P, V) & aberta
    <- pagar(V); -+carteira(500 - V); .send(caixa, achieve, registrar(P)).
+!comprar(P) <- +sem_dinheiro(P).
)";

const std::string CAIXA_ASL = R"(
+!registrar(P)[source(A)] <- .my_name(N); +vendido(P, A, N).
+aviso[source(gerente)] <- +ouviu_o_gerente.
)";

// Ações pagar e quebrar; condição aberta.
class Loja : public Ambiente {
public:
    std::vector<int> pagos;
    bool esta_aberta = true;

    Loja() {
        acao("pagar", &Loja::pagar);
        acao("quebrar", &Loja::quebrar);
        condicao("aberta", &Loja::aberta);
    }
    void pagar(Agente&, int valor) { pagos.push_back(valor); }
    bool quebrar(Agente&) { return false; }          // sempre falha
    bool aberta(Agente&) { return esta_aberta; }
};

struct LojaDeTeste {
    Loja loja;
    Agente cliente{"cliente"};
    Agente caixa{"caixa"};

    explicit LojaDeTeste(const std::string& texto_cliente, const std::string& texto_caixa = CAIXA_ASL) {
        asl::ler_texto(texto_cliente, "cliente.asl").instalar(cliente);
        asl::ler_texto(texto_caixa, "caixa.asl").instalar(caixa);
        loja.adicionar_agente(cliente);
        loja.adicionar_agente(caixa);
    }
};

std::vector<std::string> textos_das_crencas(const std::vector<Crenca>& crencas) {
    std::vector<std::string> textos;
    for (const Crenca& crenca : crencas) {
        textos.push_back(crenca.texto());
    }
    return textos;
}

std::vector<std::string> textos_das_respostas(const std::vector<Ligacoes>& respostas) {
    std::vector<std::string> textos;
    for (const Ligacoes& ligacoes : respostas) {
        textos.push_back(texto(ligacoes));
    }
    return textos;
}

// Roda a função e devolve a mensagem do ErroASL ("" se não houve erro).
template <class Funcao>
std::string erro_de(Funcao funcao) {
    try {
        funcao();
    } catch (const ErroASL& erro) {
        return erro.what();
    }
    return "";
}

bool contem(const std::string& texto, const std::string& pedaco) {
    return texto.find(pedaco) != std::string::npos;
}

void ler_literal_le_numeros_textos_e_variaveis() {
    Crenca literal = asl::ler_literal("estoque(leite, 20, Q)");
    verificar(literal.predicado == "estoque", "predicado");
    verificar(literal.argumentos.size() == 3 && literal.argumentos[0].texto == "leite" &&
              literal.argumentos[1].eh_numero && literal.argumentos[1].numero == 20 &&
              literal.argumentos[2].eh_variavel(), "argumentos");
}

void crencas_regras_e_planos_iniciais() {
    LojaDeTeste t(LOJA_ASL);
    verificar(textos_das_crencas(t.cliente.listar_crencas()) ==
              Lista{"carteira(500)", "preco(pao, 7)", "preco(leite, 5)"}, "crencas");
    verificar(t.cliente.valor("carteira")->numero == 500, "valor carteira");
    verificar(t.cliente.valor("preco", 1)->numero == 7, "valor preco na posicao 1");
    verificar(!t.cliente.valor("nao_existe"), "sem crenca: vazio");
    verificar(t.cliente.listar_planos().size() == 2, "2 planos");
}

void consultar_devolve_todas_as_respostas() {
    LojaDeTeste t(LOJA_ASL);
    verificar(textos_das_respostas(t.cliente.consultar("preco(X, V) & V > 5")) == Lista{"V=7 X=pao"},
              "com comparacao");
    verificar(textos_das_respostas(t.cliente.consultar("preco(X, _)")) == Lista{"X=pao", "X=leite"},
              "varias respostas");
    verificar(t.cliente.consultar("preco(arroz, _)").empty(), "nenhuma resposta");
}

void regra_vale_no_contexto_e_na_consulta() {
    LojaDeTeste t(LOJA_ASL);
    verificar(t.cliente.acredita("pode_pagar(pao)"), "pode pagar com 500");
    t.cliente.crer("carteira(3)");
    t.cliente.esquecer("carteira(500)");
    verificar(!t.cliente.acredita("pode_pagar(pao)"), "nao pode pagar com 3");
}

void plano_usa_regra_condicao_conta_e_mensagem() {
    LojaDeTeste t(LOJA_ASL);
    t.cliente.dar_objetivo("comprar(pao)");
    t.loja.rodar(20);
    verificar(t.loja.pagos == std::vector<int>{7}, "pagou 7");
    verificar(t.cliente.valor("carteira")->numero == 493, "-+carteira(500 - V)");
    verificar(t.caixa.acredita("vendido(pao, cliente, caixa)"), "source(A) e .my_name(N)");
}

void condicao_do_ambiente_decide_o_plano() {
    LojaDeTeste t(LOJA_ASL);
    t.loja.esta_aberta = false;
    t.cliente.dar_objetivo("comprar(pao)");
    t.loja.rodar(20);
    verificar(t.loja.pagos.empty(), "nao pagou");
    verificar(t.cliente.acredita("sem_dinheiro(pao)"), "usou o outro plano");
}

void gatilho_com_fonte_so_aceita_aquela_fonte() {
    LojaDeTeste t(LOJA_ASL);
    t.cliente.contar("caixa", "aviso");
    t.loja.rodar(5);
    verificar(!t.caixa.acredita("ouviu_o_gerente"), "aviso do cliente nao e do gerente");
}

void acao_que_devolve_false_dispara_o_plano_de_falha() {
    LojaDeTeste t("!tentar.\n+!tentar <- quebrar.\n-!tentar <- +desisti.\n");
    t.loja.rodar(10);
    verificar(t.cliente.acredita("desisti"), "-!tentar rodou");
}

void objetivo_inicial_aparece_em_listar_objetivos() {
    LojaDeTeste t("!comprar(pao).\n" + LOJA_ASL);
    verificar(textos_das_crencas(t.cliente.listar_objetivos()) == Lista{"comprar(pao)"}, "objetivos");
}

void erro_de_sintaxe_diz_arquivo_e_linha() {
    std::string erro = erro_de([] { asl::ler_texto("ok.\n+!a <- b(.\n", "ruim.asl"); });
    verificar(contem(erro, "ruim.asl:2"), "arquivo e linha: " + erro);
}

void acao_que_o_ambiente_nao_tem_e_avisada_ao_adicionar() {
    Agente agente("z");
    asl::ler_texto("+!a <- voar(1).", "voar.asl").instalar(agente);
    Loja loja;
    std::string erro = erro_de([&] { loja.adicionar_agente(agente); });
    verificar(contem(erro, "voar.asl:1") && contem(erro, "voar"), "acao inexistente: " + erro);
}

void acao_com_argumentos_errados_e_avisada_ao_adicionar() {
    Agente agente("z");
    asl::ler_texto("+!a <- pagar.", "pagar.asl").instalar(agente);
    Loja loja;
    std::string erro = erro_de([&] { loja.adicionar_agente(agente); });
    verificar(contem(erro, "pagar.asl:1"), "aridade errada: " + erro);
}

void ler_asl_usa_o_nome_do_arquivo() {
    Agente robo = ler_asl(arquivo_de_agente("robo.asl"));
    verificar(robo.nome == "robo", "nome vem do arquivo");
    verificar(textos_das_crencas(robo.listar_objetivos()) == Lista{"limpar_casa"}, "objetivo inicial");
}

// ----- montar o agente pelo código (sem arquivo .asl) --------------------------------------

Agente robo_pelo_codigo() {
    Agente robo("robo");
    robo.crer("carteira(500)");
    robo.adicionar_regra("rico :- carteira(D) & D > 100.");
    robo.adicionar_plano("+!comprar(P) : rico <- pagar(7); +comprou(P).");
    robo.adicionar_plano("+!comprar(P) <- +sem_dinheiro(P).");
    robo.dar_objetivo("comprar(pao)");
    return robo;
}

void agente_montado_pelo_codigo_roda_igual() {
    Loja loja;
    Agente robo = robo_pelo_codigo();
    loja.adicionar_agente(robo);
    loja.rodar(10);
    verificar(loja.pagos == std::vector<int>{7}, "pagou 7");
    verificar(robo.acredita("comprou(pao)"), "comprou");
}

void adicionar_asl_aceita_varias_linhas() {
    Agente robo("robo");
    robo.adicionar_asl(R"(
        carteira(500).
        rico :- carteira(D) & D > 100.
        +!comprar(P) : rico <- +comprou(P).
    )");
    verificar(robo.acredita("rico"), "regra vale");
    verificar(robo.listar_planos().size() == 1, "1 plano");
}

void adicionar_plano_recusa_mais_de_uma_coisa() {
    std::string erro = erro_de([] { Agente("z").adicionar_plano("a. +!x <- y."); });
    verificar(contem(erro, "adicionar_plano"), "recusou: " + erro);
}

void acao_de_plano_do_codigo_tambem_e_conferida() {
    Agente agente("z");
    agente.adicionar_plano("+!a <- voar.");
    Loja loja;
    std::string erro = erro_de([&] { loja.adicionar_agente(agente); });
    verificar(contem(erro, "voar"), "acao inexistente: " + erro);
}

void salvar_asl_e_ler_de_volta() {
    Agente robo = robo_pelo_codigo();
    std::string caminho = "teste_salvar_asl_robo.asl";
    robo.salvar_asl(caminho);
    Agente lido = ler_asl(caminho);
    std::remove(caminho.c_str());
    verificar(lido.listar_planos() == robo.listar_planos(), "mesmos planos");
    verificar(textos_das_crencas(lido.listar_crencas()) == Lista{"carteira(500)"}, "crencas");
    verificar(textos_das_crencas(lido.listar_objetivos()) == Lista{"comprar(pao)"}, "objetivos");
    verificar(lido.acredita("rico"), "regra");
}

// ----- tirar crenças, planos e regras -----------------------------------------------------

void esquecer_tira_uma_e_esquecer_todas_tira_todas() {
    Agente agente("a");
    agente.adicionar_asl("sujo(sala). sujo(quarto). sujo(cozinha).");
    verificar(agente.esquecer("sujo(_)"), "esquecer tirou uma");
    verificar(agente.consultar("sujo(C)").size() == 2, "sobraram 2");
    verificar(agente.esquecer_todas("sujo(_)") == 2, "esquecer_todas tirou 2");
    verificar(!agente.acredita("sujo(_)"), "nao sobrou nenhuma");
}

void abolish_no_asl_tira_todas() {
    LojaDeTeste t("x(1). x(2). x(3).\n!limpar.\n+!limpar <- .abolish(x(_)); +limpo.\n");
    t.loja.rodar(5);
    verificar(t.cliente.acredita("limpo") && !t.cliente.acredita("x(_)"), ".abolish tirou todas");
}

void remover_plano_por_numero_rotulo_gatilho_e_texto() {
    Agente agente("a");
    agente.adicionar_asl(R"(
        @primeiro +!g <- +um.
        +!g : x <- +dois.
        +!h <- +tres.
        +b <- +quatro.
    )");
    verificar(agente.remover_plano("primeiro") == 1, "pelo rotulo");
    verificar(agente.remover_plano("+!g : x <- +dois.") == 1, "pelo texto");
    verificar(agente.remover_plano(2) == 1, "pelo numero");
    verificar(agente.listar_planos() == Lista{"+!h <- +tres."}, "sobrou +!h");
    verificar(agente.remover_plano("+!h") == 1, "pelo gatilho");
    verificar(agente.remover_plano("+!nao_existe") == 0, "nada a tirar");
    verificar(agente.listar_planos().empty(), "sem planos");
}

void plano_removido_nao_e_mais_escolhido() {
    LojaDeTeste t("+!comprar(P) <- pagar(1).\n+!comprar(P) <- pagar(2).\n");
    t.cliente.remover_plano(1);
    t.cliente.dar_objetivo("comprar(pao)");
    t.loja.rodar(5);
    verificar(t.loja.pagos == std::vector<int>{2}, "usou o plano que sobrou");
}

void remover_regra_tira_a_regra() {
    Agente agente("a");
    agente.adicionar_asl("saldo(500). rico :- saldo(S) & S > 100.");
    verificar(agente.acredita("rico"), "regra vale");
    verificar(agente.remover_regra("rico") == 1, "tirou a regra");
    verificar(!agente.acredita("rico"), "nao vale mais");
}

// ----- todos os testes ---------------------------------------------------------------------

struct Teste {
    std::string nome;
    void (*funcao)();
};

int main() {
    std::vector<Teste> testes = {
        {"unificar_liga_variaveis", unificar_liga_variaveis},
        {"unificar_falha_com_predicado_ou_valor_diferente", unificar_falha_com_predicado_ou_valor_diferente},
        {"unificar_respeita_ligacao_existente", unificar_respeita_ligacao_existente},
        {"variavel_anonima_aceita_tudo_e_nao_liga", variavel_anonima_aceita_tudo_e_nao_liga},
        {"base_nao_repete_crenca", base_nao_repete_crenca},
        {"base_consulta_varias_respostas", base_consulta_varias_respostas},
        {"base_remove_por_padrao", base_remove_por_padrao},
        {"mudar_crencas_gera_eventos", mudar_crencas_gera_eventos},
        {"escolhe_o_primeiro_plano_cujo_contexto_vale", escolhe_o_primeiro_plano_cujo_contexto_vale},
        {"contexto_pode_ligar_novas_variaveis", contexto_pode_ligar_novas_variaveis},
        {"so_acao_no_ambiente_gasta_o_ciclo", so_acao_no_ambiente_gasta_o_ciclo},
        {"todos_os_eventos_do_ciclo_sao_tratados", todos_os_eventos_do_ciclo_sao_tratados},
        {"subobjetivo_empilha_na_mesma_intencao", subobjetivo_empilha_na_mesma_intencao},
        {"intencoes_intercaladas_round_robin", intencoes_intercaladas_round_robin},
        {"falha_de_acao_dispara_menos_objetivo", falha_de_acao_dispara_menos_objetivo},
        {"objetivo_sem_plano_dispara_menos_objetivo", objetivo_sem_plano_dispara_menos_objetivo},
        {"falha_sem_tratador_abandona_a_intencao", falha_sem_tratador_abandona_a_intencao},
        {"falha_sobe_para_o_objetivo_pai", falha_sobe_para_o_objetivo_pai},
        {"laco_que_repete_o_objetivo_nao_cresce_a_pilha", laco_que_repete_o_objetivo_nao_cresce_a_pilha},
        {"laco_so_de_pensamento_nao_trava_o_ciclo", laco_so_de_pensamento_nao_trava_o_ciclo},
        {"desistir_larga_a_intencao", desistir_larga_a_intencao},
        {"desistir_pelo_programa_com_variavel", desistir_pelo_programa_com_variavel},
        {"percepcoes_viram_crencas_e_eventos", percepcoes_viram_crencas_e_eventos},
        {"contar_guarda_a_fonte_e_gera_evento", contar_guarda_a_fonte_e_gera_evento},
        {"contar_para_quem_nao_existe_falha", contar_para_quem_nao_existe_falha},
        {"entregar_pode_ser_sobrescrito", entregar_pode_ser_sobrescrito},
        {"ler_literal_le_numeros_textos_e_variaveis", ler_literal_le_numeros_textos_e_variaveis},
        {"crencas_regras_e_planos_iniciais", crencas_regras_e_planos_iniciais},
        {"consultar_devolve_todas_as_respostas", consultar_devolve_todas_as_respostas},
        {"regra_vale_no_contexto_e_na_consulta", regra_vale_no_contexto_e_na_consulta},
        {"plano_usa_regra_condicao_conta_e_mensagem", plano_usa_regra_condicao_conta_e_mensagem},
        {"condicao_do_ambiente_decide_o_plano", condicao_do_ambiente_decide_o_plano},
        {"gatilho_com_fonte_so_aceita_aquela_fonte", gatilho_com_fonte_so_aceita_aquela_fonte},
        {"acao_que_devolve_false_dispara_o_plano_de_falha", acao_que_devolve_false_dispara_o_plano_de_falha},
        {"objetivo_inicial_aparece_em_listar_objetivos", objetivo_inicial_aparece_em_listar_objetivos},
        {"erro_de_sintaxe_diz_arquivo_e_linha", erro_de_sintaxe_diz_arquivo_e_linha},
        {"acao_que_o_ambiente_nao_tem_e_avisada_ao_adicionar", acao_que_o_ambiente_nao_tem_e_avisada_ao_adicionar},
        {"acao_com_argumentos_errados_e_avisada_ao_adicionar", acao_com_argumentos_errados_e_avisada_ao_adicionar},
        {"ler_asl_usa_o_nome_do_arquivo", ler_asl_usa_o_nome_do_arquivo},
        {"agente_montado_pelo_codigo_roda_igual", agente_montado_pelo_codigo_roda_igual},
        {"adicionar_asl_aceita_varias_linhas", adicionar_asl_aceita_varias_linhas},
        {"adicionar_plano_recusa_mais_de_uma_coisa", adicionar_plano_recusa_mais_de_uma_coisa},
        {"acao_de_plano_do_codigo_tambem_e_conferida", acao_de_plano_do_codigo_tambem_e_conferida},
        {"salvar_asl_e_ler_de_volta", salvar_asl_e_ler_de_volta},
        {"esquecer_tira_uma_e_esquecer_todas_tira_todas", esquecer_tira_uma_e_esquecer_todas_tira_todas},
        {"abolish_no_asl_tira_todas", abolish_no_asl_tira_todas},
        {"remover_plano_por_numero_rotulo_gatilho_e_texto", remover_plano_por_numero_rotulo_gatilho_e_texto},
        {"plano_removido_nao_e_mais_escolhido", plano_removido_nao_e_mais_escolhido},
        {"remover_regra_tira_a_regra", remover_regra_tira_a_regra},
    };
    for (const Teste& teste : testes) {
        teste_atual = teste.nome;
        int falhas_antes = falhas;
        teste.funcao();
        std::cout << (falhas == falhas_antes ? "ok    " : "FALHOU") << "  " << teste.nome << "\n";
    }
    std::cout << "\n" << testes.size() << " testes, " << falhas << " verificacoes falharam\n";
    return falhas == 0 ? 0 : 1;
}
