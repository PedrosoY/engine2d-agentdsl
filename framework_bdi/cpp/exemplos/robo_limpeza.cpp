// Exemplo do tutorial: o robô de limpeza.
//
// Uma casa com três cômodos. O robô quer deixar a casa limpa: aspira o que está
// sujo e, quando a bateria está baixa, recarrega antes. No fim, avisa o dono,
// que agradece.
//
// Os agentes estão em AgentSpeak: agentes/robo.asl e agentes/dono.asl.
// Aqui fica só o mundo: o que os agentes percebem e o que cada ação faz.
//
// A versão em Python (python/exemplos/robo_limpeza.py) usa os mesmos .asl e imprime a mesma saída.
// O passo a passo está em cpp/Tutorial_BDI_Cpp.pdf.
#include <iostream>
#include <string>
#include <utility>
#include <vector>

#include "bdi/bdi.hpp"
#include "pasta_agentes.hpp"

using namespace bdi;

class Casa : public Ambiente {
public:
    std::vector<std::pair<std::string, std::string>> comodos = {
        {"sala", "sujo"}, {"quarto", "sujo"}, {"cozinha", "limpo"}};
    int bateria = 30;

    // O construtor liga cada nome do .asl a um método desta classe.
    Casa() {
        acao("aspirar", &Casa::aspirar);
        acao("recarregar", &Casa::recarregar);
        acao("agradecer", &Casa::agradecer);
        condicao("tem_bateria", &Casa::tem_bateria);
    }

    // ----- percepções: o que o agente vê -------------------------------------------------
    std::vector<Crenca> perceber(Agente& agente) override {
        if (agente.nome != "robo") {
            return {};                                  // o dono não olha a casa
        }
        std::vector<Crenca> percepcoes = {Crenca("bateria", {bateria})};
        for (const auto& [comodo, estado] : comodos) {
            if (estado == "sujo") {
                percepcoes.push_back(Crenca("sujo", {comodo}));
            }
        }
        return percepcoes;
    }

    // ----- ações: aspirar(C) no .asl chama aspirar(agente, C) aqui -----------------------
    bool aspirar(Agente&, std::string comodo) {
        if (bateria < 20) {
            return false;                               // false = a ação falhou
        }
        for (auto& [nome, estado] : comodos) {
            if (nome == comodo) {
                estado = "limpo";
            }
        }
        bateria -= 20;
        return true;
    }

    void recarregar(Agente&) { bateria = 100; }        // void = sempre dá certo

    void agradecer(Agente&) {}

    // ----- condições: tem_bateria no contexto chama este método --------------------------
    bool tem_bateria(Agente&) { return bateria >= 20; }

    // ----- só para ver o que acontece: toda ação passa por aqui ----------------------------
    bool executar(Agente& agente, const Crenca& acao) override {
        bool deu_certo = Ambiente::executar(agente, acao);   // chama o método da ação
        std::string resultado = "FALHOU";
        if (deu_certo) {
            resultado = agente.nome == "robo" ? "bateria=" + std::to_string(bateria) : "ok";
        }
        std::cout << "ciclo " << ciclo_atual << ": " << agente.nome << " faz " << acao.texto()
                  << " -> " << resultado << "\n";
        return deu_certo;
    }
};

int main() {
    // 1. ler os agentes (como o pandas lê uma tabela); rastro=true mostra cada plano escolhido
    Agente robo = ler_asl(arquivo_de_agente("robo.asl"), "", true);
    Agente dono = ler_asl(arquivo_de_agente("dono.asl"), "", true);

    // 2. pôr os agentes no mundo e rodar até ninguém ter mais nada a fazer
    Casa casa;
    casa.adicionar_agente(robo);
    casa.adicionar_agente(dono);
    int ciclos = casa.rodar(50);

    // 3. olhar o que os agentes sabem no fim
    std::cout << "Fim em " << ciclos << " ciclos. Crencas do robo:\n";
    for (const Crenca& crenca : robo.listar_crencas()) {
        std::cout << "  " << crenca.texto() << "  (fonte: " << crenca.fonte << ")\n";
    }
    std::cout << "Bateria no fim: " << *robo.valor("bateria") << "\n";
    std::cout << "Ainda tem algo sujo? " << (robo.acredita("sujo(_)") ? "sim" : "nao") << "\n";
    return 0;
}
