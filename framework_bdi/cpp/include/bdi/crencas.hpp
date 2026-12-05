// Crenças, unificação e a base de crenças.
//
// Uma crença é um fato que o agente acredita, escrito como no Jason:
//     estoque(leite, 20)   ->  Crenca("estoque", {"leite", 20})
//     maquina_livre        ->  Crenca("maquina_livre")
//
// Argumentos podem ser textos ("leite") ou números (20). Um texto que começa com
// letra MAIÚSCULA ou com "_" é uma VARIÁVEL ("Q", "Sabor", "_"): ela serve para
// perguntar "qual valor encaixa aqui?" na hora de consultar a base.
#pragma once

#include <map>
#include <ostream>
#include <optional>
#include <string>
#include <vector>

namespace bdi {

// Um argumento: ou número ou texto. (No Python não existe esta classe: lá o
// argumento já é um int/float ou uma str.)
struct Termo {
    bool eh_numero = false;
    double numero = 0;
    std::string texto;

    // Construtores sem "explicit" de propósito: assim dá para escrever {"leite", 20}.
    Termo(const char* t) : texto(t) {}
    Termo(const std::string& t) : texto(t) {}
    Termo(int n) : eh_numero(true), numero(n) {}
    Termo(double n) : eh_numero(true), numero(n) {}

    bool eh_variavel() const;           // "Q", "Sabor" e "_" são variáveis
    std::string para_texto() const;     // 20.0 aparece como "20"
};

bool termos_iguais(const Termo& a, const Termo& b);   // número só é igual a número
std::ostream& operator<<(std::ostream& saida, const Termo& termo);   // std::cout << termo

// Variável -> valor. Ex.: {"Q": 20}
using Ligacoes = std::map<std::string, Termo>;

// Predicado + argumentos. A fonte diz quem contou: "eu", "percepcao" ou o nome de um agente.
struct Crenca {
    std::string predicado;
    std::vector<Termo> argumentos;
    std::string fonte = "eu";

    Crenca(const std::string& predicado, const std::vector<Termo>& argumentos = {},
           const std::string& fonte = "eu")
        : predicado(predicado), argumentos(argumentos), fonte(fonte) {}

    std::string texto() const;                   // estoque(leite, 20) (sem a fonte)
    bool mesma_que(const Crenca& outra) const;   // mesmo fato, seja quem for a fonte
};

std::ostream& operator<<(std::ostream& saida, const Crenca& crenca);   // std::cout << crenca

// Tenta encaixar o padrão (que pode ter variáveis) numa crença sem variáveis.
// Devolve as ligações aumentadas ou "nada" (std::nullopt) se não encaixa.
std::optional<Ligacoes> unificar(const Crenca& padrao, const Crenca& crenca, const Ligacoes& ligacoes);

// Troca as variáveis pelos valores ligados: produzir(S) com {S: morango} -> produzir(morango).
Crenca substituir(const Crenca& literal, const Ligacoes& ligacoes);

// Lista de crenças do agente, na ordem em que foram adicionadas.
class BaseDeCrencas {
public:
    bool adicionar(const Crenca& crenca);                    // true se era nova
    std::optional<Crenca> remover(const Crenca& padrao);     // a que saiu, ou nada
    bool contem(const Crenca& crenca) const;
    std::optional<Crenca> buscar(const Crenca& padrao, const Ligacoes& ligacoes = {}) const;
    std::vector<Ligacoes> consultar(const Crenca& padrao, const Ligacoes& ligacoes = {}) const;
    std::optional<Ligacoes> consultar_primeiro(const Crenca& padrao, const Ligacoes& ligacoes = {}) const;
    std::vector<Crenca> todas() const { return crencas_; }
    size_t tamanho() const { return crencas_.size(); }

private:
    std::vector<Crenca> crencas_;
};

}  // namespace bdi
