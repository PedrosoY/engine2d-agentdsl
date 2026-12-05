// Exemplo: a fábrica de sorvete.
//
// O sorveteiro quer fazer 5 sorvetes. Ele percebe o estoque de leite e o estado
// da máquina (livre, ocupada ou quebrada) e tem um plano para cada estado.
// Quando o leite acaba, o objetivo falha e o plano de falha pede leite ao
// estoquista, que entrega e avisa de volta.
//
// Os agentes estão em AgentSpeak: agentes/sorveteiro.asl e agentes/estoquista.asl.
// Aqui fica só o mundo.
//
// A versão em Python (python/exemplos/sorveteria.py) usa os mesmos .asl e imprime a mesma saída.
#include <iostream>
#include <string>

#include "bdi/bdi.hpp"
#include "pasta_agentes.hpp"

using namespace bdi;

const int LEITE_POR_SORVETE = 5;

// O mundo: quanto leite há e como está a máquina.
class Fabrica : public Ambiente {
public:
    int leite = 20;
    std::string maquina = "livre";      // livre, ocupada ou quebrada
    int sorvetes_feitos = 0;

    // O construtor liga cada nome do .asl a um método desta classe.
    Fabrica() {
        acao("fazer_sorvete", &Fabrica::fazer_sorvete);
        acao("esperar", &Fabrica::esperar);
        acao("consertar_maquina", &Fabrica::consertar_maquina);
        acao("entregar_leite", &Fabrica::entregar_leite);
    }

    // ----- percepções ---------------------------------------------------------------------
    std::vector<Crenca> perceber(Agente& agente) override {
        if (agente.nome != "sorveteiro") {
            return {};                  // o estoquista não olha a máquina
        }
        return {Crenca("estoque", {"leite", leite}), Crenca("maquina_" + maquina)};
    }

    // ----- ações ----------------------------------------------------------------------------
    bool fazer_sorvete(Agente&, std::string) {
        if (maquina != "livre" || leite < LEITE_POR_SORVETE) {
            return false;
        }
        leite -= LEITE_POR_SORVETE;
        sorvetes_feitos++;
        // a terceira produção quebra a máquina (para mostrar o plano de conserto)
        maquina = sorvetes_feitos == 3 ? "quebrada" : "ocupada";
        return true;
    }

    void esperar(Agente&) { maquina = "livre"; }

    void consertar_maquina(Agente&) { maquina = "livre"; }

    void entregar_leite(Agente&) { leite += 20; }

    // ----- toda ação passa por aqui: mostra o que aconteceu --------------------------------
    bool executar(Agente& agente, const Crenca& acao) override {
        bool deu_certo = Ambiente::executar(agente, acao);
        std::string resultado = deu_certo
            ? "leite=" + std::to_string(leite) + " maquina=" + maquina
            : "FALHOU";
        std::cout << "ciclo " << ciclo_atual << ": " << agente.nome << " faz " << acao.texto()
                  << " -> " << resultado << "\n";
        return deu_certo;
    }
};

int main() {
    Agente sorveteiro = ler_asl(arquivo_de_agente("sorveteiro.asl"), "", true);
    Agente estoquista = ler_asl(arquivo_de_agente("estoquista.asl"), "", true);
    Fabrica fabrica;
    fabrica.adicionar_agente(sorveteiro);
    fabrica.adicionar_agente(estoquista);

    std::cout << "=== Fabrica de sorvete ===\n";
    int ciclos = fabrica.rodar(200);

    std::cout << "=== Fim: " << ciclos << " ciclos, " << fabrica.sorvetes_feitos << " sorvetes ===\n";
    std::cout << "Crencas do sorveteiro:\n";
    for (const Crenca& crenca : sorveteiro.listar_crencas()) {
        std::cout << "  " << crenca.texto() << "  (fonte: " << crenca.fonte << ")\n";
    }
    return 0;
}
