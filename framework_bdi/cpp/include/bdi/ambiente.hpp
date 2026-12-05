// O ambiente: o "mundo" onde os agentes vivem.
//
// A biblioteca não sabe nada do seu mundo. Você herda de Ambiente e escreve:
//   perceber(agente)             -> lista de Crenca que o agente vê agora
//   um método para cada AÇÃO     -> registrado no construtor com o nome que o .asl usa:
//                                   acao("aspirar", &Casa::aspirar);
//                                   bool aspirar(Agente& agente, std::string comodo)
//                                   (devolver false = a ação falhou; void = sempre deu certo)
//   um método para cada CONDIÇÃO -> usada no contexto de um plano:
//                                   condicao("tem_bateria", &Casa::tem_bateria);
//                                   bool tem_bateria(Agente& agente)
//
// (O C++ não acha um método pelo nome sozinho, como o Python; por isso o registro.)
// Quem prefere decidir tudo num lugar só pode sobrescrever executar(agente, acao).
#pragma once

#include <functional>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <type_traits>
#include <utility>
#include <vector>

#include "bdi/agente.hpp"
#include "bdi/crencas.hpp"

namespace bdi {

// Converte um argumento do .asl para o tipo do parâmetro do seu método.
template <class Tipo>
Tipo converter_termo(const Termo& termo) {
    using Puro = std::decay_t<Tipo>;
    if constexpr (std::is_same_v<Puro, Termo>) {
        return termo;
    } else if constexpr (std::is_same_v<Puro, std::string>) {
        return termo.para_texto();
    } else {
        static_assert(std::is_arithmetic_v<Puro>, "parâmetro de ação: use int, double, std::string ou Termo");
        return static_cast<Puro>(termo.numero);
    }
}

class Ambiente {
public:
    // Guarda só o endereço: o agente precisa continuar existindo enquanto o ambiente roda.
    std::vector<Agente*> agentes;
    int ciclo_atual = 0;

    virtual ~Ambiente() = default;

    // ----- o que o seu programa escreve -----
    virtual std::vector<Crenca> perceber(Agente& agente);           // padrão: não vê nada
    virtual bool executar(Agente& agente, const Crenca& acao);      // padrão: chama o método registrado

    // Registra um método como ação do .asl. Ex.: acao("aspirar", &Casa::aspirar);
    template <class Classe, class Retorno, class... Parametros>
    void acao(const std::string& nome, Retorno (Classe::*metodo)(Agente&, Parametros...)) {
        Classe* objeto = static_cast<Classe*>(this);
        registrar<Retorno, Parametros...>(nome, [objeto, metodo](Agente& agente, Parametros... valores) {
            return (objeto->*metodo)(agente, valores...);
        });
    }
    template <class Classe, class Retorno, class... Parametros>   // o mesmo, para métodos const
    void acao(const std::string& nome, Retorno (Classe::*metodo)(Agente&, Parametros...) const) {
        Classe* objeto = static_cast<Classe*>(this);
        registrar<Retorno, Parametros...>(nome, [objeto, metodo](Agente& agente, Parametros... valores) {
            return (objeto->*metodo)(agente, valores...);
        });
    }

    // Registra um método como condição do contexto. Ex.: condicao("tem_bateria", &Casa::tem_bateria);
    // (é o mesmo registro das ações: um nome, um método que devolve bool)
    template <class Classe, class... Parametros>
    void condicao(const std::string& nome, bool (Classe::*metodo)(Agente&, Parametros...)) {
        acao(nome, metodo);
    }
    template <class Classe, class... Parametros>
    void condicao(const std::string& nome, bool (Classe::*metodo)(Agente&, Parametros...) const) {
        acao(nome, metodo);
    }

    // ----- agentes -----
    // Põe o agente neste mundo. Se ele veio de um .asl, confere na hora se cada ação tem
    // um método registrado: um erro de digitação aparece antes de rodar, com a linha do .asl.
    Agente& adicionar_agente(Agente& agente);
    // Atalho: lê o .asl, guarda o agente aqui dentro (o ambiente cuida dele) e o adiciona.
    Agente& criar_agente(const std::string& nome, const std::string& arquivo_asl, bool rastro = false);
    void verificar_acoes(const Agente& agente) const;
    Agente* buscar_agente(const std::string& nome);
    Agente* agente(const std::string& nome) { return buscar_agente(nome); }

    // ----- métodos registrados -----
    bool tem_metodo(const std::string& nome) const;
    // Condição do contexto: chama o método; vazio se ele não existe ou não aceita os argumentos.
    std::optional<bool> avaliar_condicao(Agente& agente, const std::string& nome,
                                         const std::vector<Termo>& argumentos);

    // Entrega na memória, para agentes no mesmo programa. Sobrescreva se a mensagem tem
    // que ir pela rede (ex.: no RoboCup vira um "say"; quando chega um "hear", o seu
    // ambiente chama agente.receber(crenca, remetente)).
    virtual bool entregar(Agente& remetente, const std::string& destino, const Crenca& crenca);

    // Para mundos simulados por você: um ciclo de cada agente por vez, até ninguém ter
    // mais nada a fazer. Num simulador que manda no tempo (RoboCup, jogo em tempo real),
    // não use rodar: chame agente.ciclo() a cada ciclo do simulador.
    int rodar(int maximo_de_ciclos = 1000);   // devolve quantos ciclos rodaram

private:
    struct Metodo {
        size_t quantos_argumentos = 0;
        std::function<bool(Agente&, const std::vector<Termo>&)> chamar;
    };
    std::map<std::string, Metodo> metodos_;
    std::vector<std::unique_ptr<Agente>> agentes_criados_;   // os de criar_agente

    template <class Retorno, class... Parametros, class Funcao>
    void registrar(const std::string& nome, Funcao funcao) {
        Metodo registrado;
        registrado.quantos_argumentos = sizeof...(Parametros);
        registrado.chamar = [funcao](Agente& agente, const std::vector<Termo>& argumentos) {
            return chamar_com<Retorno, Parametros...>(funcao, agente, argumentos,
                                                      std::index_sequence_for<Parametros...>{});
        };
        metodos_[nome] = registrado;
    }

    // Chama a função convertendo cada argumento do .asl para o tipo do parâmetro.
    template <class Retorno, class... Parametros, class Funcao, size_t... Indices>
    static bool chamar_com(const Funcao& funcao, Agente& agente, const std::vector<Termo>& argumentos,
                           std::index_sequence<Indices...>) {
        if constexpr (std::is_void_v<Retorno>) {
            funcao(agente, converter_termo<Parametros>(argumentos[Indices])...);
            return true;                                    // void: sempre deu certo
        } else {
            return static_cast<bool>(funcao(agente, converter_termo<Parametros>(argumentos[Indices])...));
        }
    }
};

}  // namespace bdi
