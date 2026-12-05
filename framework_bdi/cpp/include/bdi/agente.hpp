// O agente BDI e o seu ciclo de raciocínio.
//
// A cada ciclo o agente:
//   1. percebe o ambiente (as percepções viram crenças e geram eventos);
//   2. trata TODOS os eventos que estão na fila, do mais antigo ao mais novo:
//      para cada um procura os planos aplicáveis (gatilho encaixa e contexto vale),
//      escolhe o primeiro e cria uma intenção com ele;
//   3. avança as intenções, revezando entre elas (round-robin), até fazer UMA
//      ação no ambiente. Passos que só mexem na "cabeça" (+b, -b, !g, contar,
//      desistir) não gastam o ciclo; a ação no ambiente gasta, porque o agente
//      tem um corpo só (no RoboCup, por exemplo, é um comando por ciclo).
//
// Assim o mesmo agente serve num mundo por turnos (chame Ambiente::rodar) e num
// mundo em tempo real (chame agente.ciclo() a cada ciclo do simulador).
#pragma once

#include <deque>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "bdi/crencas.hpp"
#include "bdi/planos.hpp"

namespace bdi {

class Ambiente;   // definido em ambiente.hpp (um conhece o outro)
namespace asl {
struct Regra;     // definido em asl.hpp: uma regra "cabeca :- corpo." do .asl
}

// Uma ação que o .asl usa: o ambiente confere se ela existe ao receber o agente.
struct AcaoUsada {
    std::string nome;
    size_t quantos_argumentos;
    std::string onde;       // "arquivo.asl:linha"
};

// Proteção contra laço infinito de pensamento (ex.: +!g <- !g.): no máximo
// tantos passos por ciclo; o que sobrar continua no próximo ciclo.
const int MAXIMO_DE_PASSOS_POR_CICLO = 100;

// Um plano em andamento: qual plano, com que variáveis e em que passo está.
struct Quadro {
    Plano plano;
    Ligacoes ligacoes;
    Evento evento;          // o evento que escolheu este plano (para saber o objetivo)
    size_t proximo = 0;     // índice do próximo passo do corpo

    Quadro(const Plano& plano, const Ligacoes& ligacoes, const Evento& evento)
        : plano(plano), ligacoes(ligacoes), evento(evento) {}

    bool terminou() const { return proximo >= plano.corpo.size(); }
};

// Uma pilha de planos: embaixo o objetivo principal, em cima o subobjetivo atual.
struct Intencao {
    int id = 0;
    std::vector<Quadro> quadros;
};

class Agente {
public:
    std::string nome;
    BaseDeCrencas crencas;
    std::vector<Plano> planos;
    std::deque<Evento> eventos;         // fila: o primeiro que entra é o primeiro tratado
    std::vector<Intencao> intencoes;    // a primeira da lista é a próxima a andar
    Ambiente* ambiente = nullptr;       // preenchido por Ambiente::adicionar_agente
    bool mostrar_rastro = false;
    std::vector<std::shared_ptr<const asl::Regra>> regras;   // regras do .asl, usadas nas consultas
    std::vector<AcaoUsada> acoes_usadas;                      // ações do .asl (para conferir)

    explicit Agente(const std::string& nome, bool rastro = false) : nome(nome), mostrar_rastro(rastro) {}

    // ----- olhar dentro do agente (do seu programa) -----
    std::vector<Crenca> listar_crencas() const;          // todas, na ordem em que entraram
    std::vector<Crenca> listar_objetivos() const;        // o que está perseguindo agora
    std::vector<std::string> listar_planos() const;      // os planos como texto
    // carteira(500) -> valor("carteira") == 500; vazio se não tem a crença
    std::optional<Termo> valor(const std::string& predicado, size_t posicao = 0) const;
    // pergunta em AgentSpeak: consultar("estoque(leite, Q)") -> {{Q: 20}}; vazio se não há
    std::vector<Ligacoes> consultar(const std::string& pergunta);
    bool acredita(const std::string& pergunta);           // acredita("sujo(sala)")

    // ----- mudar o agente pelo seu programa (texto em AgentSpeak) -----
    bool crer(const std::string& crenca);                 // crer("carteira(600)")
    bool esquecer(const std::string& crenca);             // esquecer("carteira(_)"): tira a primeira
    int esquecer_todas(const std::string& crenca);        // esquecer_todas("sujo(_)"): .abolish
    void dar_objetivo(const std::string& objetivo);       // dar_objetivo("limpar(sala)")
    bool contar(const std::string& destino, const std::string& crenca);   // .send(tell)
    bool pedir(const std::string& destino, const std::string& objetivo);  // .send(achieve)

    // ----- montar o agente pelo código (a outra opção, sem arquivo .asl) -----
    //     Agente robo("robo");
    //     robo.crer("bateria_minima(20)");
    //     robo.adicionar_regra("tem_bateria :- bateria(B) & B >= 20.");
    //     robo.adicionar_plano("+!limpar(C) : sujo(C) & tem_bateria <- aspirar(C).");
    //     robo.dar_objetivo("limpar_casa");
    //     robo.salvar_asl("agentes/robo.asl");      // opcional: vira um .asl de verdade
    Agente& adicionar_asl(const std::string& texto);     // crenças, !objetivos, regras e planos
    Agente& adicionar_plano(const std::string& plano);   // um plano: "+!g : ctx <- corpo."
    Agente& adicionar_regra(const std::string& regra);   // uma regra: "b :- ctx."
    // Tira planos: pelo número (1 = o primeiro), pelo rótulo ("pegar_bola" ou "@pegar_bola"),
    // pelo gatilho ("+!limpar(C)", tira todos daquele evento) ou pelo plano inteiro.
    // Espaços não importam. Devolve quantos saíram.
    int remover_plano(int numero);
    int remover_plano(const std::string& qual);
    // Tira regras: pelo nome da cabeça ("rico"), pela cabeça ("pode_pagar(P)") ou pela regra inteira.
    int remover_regra(const std::string& qual);
    std::string para_asl() const;                        // o agente como texto AgentSpeak
    void salvar_asl(const std::string& caminho) const;   // grava o .asl (ler_asl lê de volta)

    // ----- montar o agente -----
    Agente& adicionar_plano(const Plano& plano);
    bool adicionar_crenca(const Crenca& crenca);     // gera +crença se era nova
    bool remover_crenca(const Crenca& padrao);       // gera -crença se removeu
    void adicionar_objetivo(const Crenca& objetivo); // gera +!objetivo
    int desistir(const Crenca& objetivo);            // larga as intenções que tentam o objetivo

    // ----- comunicação -----
    bool contar(const std::string& destino, const Crenca& crenca);
    void receber(const Crenca& crenca, const std::string& remetente);

    // ----- percepção e ciclo -----
    void atualizar_percepcoes(const std::vector<Crenca>& percepcoes);
    void ciclo();
    bool ocupado() const;
    std::vector<Opcao> planos_aplicaveis(const Evento& evento) const;
    void anotar(const std::string& texto) const;

private:
    int ultimo_id_ = 0;
    int passos_neste_ciclo_ = 0;

    std::optional<Opcao> primeiro_aplicavel(const Evento& evento) const;
    void tratar_eventos();
    void empilhar_plano(Intencao& intencao, const Evento& evento);
    void executar_intencoes();
    bool avancar_ate_agir(Intencao& intencao);
    void tirar_quadros_terminados(Intencao& intencao);
    bool executar_passo(Intencao& intencao);
    void executar_interno(Intencao& intencao, const Passo& passo);
    void alcancar(Intencao& intencao, const Crenca& objetivo);
    bool persegue(const Intencao& intencao, const Crenca& objetivo) const;
    void falhar_quadro_do_topo(Intencao& intencao);
    void tratar_falha(Intencao& intencao, const Crenca& objetivo);
};

}  // namespace bdi
