// Eventos, passos e planos.
//
// Um plano no Jason:    +!produzir(S) : maquina_livre <- fazer_sorvete(S).
// O mesmo plano aqui:   Plano("+!", Crenca("produzir", {"S"}), maquina_livre,
//                             {fazer("fazer_sorvete", {"S"})})
#pragma once

#include <functional>
#include <optional>
#include <string>
#include <vector>

#include "bdi/crencas.hpp"

namespace bdi {

class Agente;   // definido em agente.hpp

// Função de um passo "interno" (e do contexto lido de um .asl): recebe o agente e as
// ligações; devolve as ligações (pode acrescentar variáveis) ou std::nullopt se falhou.
using FuncaoInterna = std::function<std::optional<Ligacoes>(Agente&, const Ligacoes&)>;

// Os quatro tipos de evento (iguais aos do Jason)
const std::string ADICIONOU_CRENCA = "+";   // +b  : passou a acreditar em b
const std::string REMOVEU_CRENCA = "-";     // -b  : deixou de acreditar em b
const std::string NOVO_OBJETIVO = "+!";     // +!g : quer alcançar g
const std::string OBJETIVO_FALHOU = "-!";   // -!g : tentou alcançar g e falhou

// Algo que aconteceu e pode disparar um plano: tipo ("+", "-", "+!", "-!") + literal.
struct Evento {
    std::string tipo;
    Crenca literal;

    Evento(const std::string& tipo, const Crenca& literal) : tipo(tipo), literal(literal) {}

    std::string texto() const { return tipo + literal.texto(); }
};

// Um item do corpo do plano. tipo: "fazer", "+", "-", "!", "desistir", "contar" ou "interno".
struct Passo {
    std::string tipo;
    Crenca literal;
    std::string destino;    // só usado em "contar": o nome do agente que recebe
    FuncaoInterna funcao;   // só usado em "interno" (veja a função interno abaixo)

    Passo(const std::string& tipo, const Crenca& literal, const std::string& destino = "")
        : tipo(tipo), literal(literal), destino(destino) {}
};

// Funções curtas para escrever o corpo do plano sem repetir Passo(...) toda hora.
Passo fazer(const std::string& nome, const std::vector<Termo>& argumentos = {});            // ação no ambiente
Passo crer(const std::string& predicado, const std::vector<Termo>& argumentos = {});        // +b
Passo esquecer(const std::string& predicado, const std::vector<Termo>& argumentos = {});    // -b
Passo alcancar(const std::string& objetivo, const std::vector<Termo>& argumentos = {});     // !g
Passo desistir(const std::string& objetivo, const std::vector<Termo>& argumentos = {});     // .drop_intention(g)
Passo contar_para(const std::string& destino, const std::string& predicado,
                  const std::vector<Termo>& argumentos = {});                               // .send(tell)
// (quem entrega o contar_para é o Ambiente: o destino pode ser um agente, "time"... o que ele entender)

// Passo feito por uma função sua, sem gastar o ciclo (o leitor de .asl usa para .print,
// .send, X = expressão...). A função devolve as ligações ou std::nullopt (= falhou).
Passo interno(const std::string& nome, FuncaoInterna funcao);

// contexto(crencas, ligacoes): devolve as ligações (podendo acrescentar novas)
// se o plano serve agora, ou std::nullopt se não serve.
using Contexto = std::function<std::optional<Ligacoes>(const BaseDeCrencas&, const Ligacoes&)>;

// Contexto que vale sempre (o plano sem ':' no Jason).
std::optional<Ligacoes> sempre(const BaseDeCrencas& crencas, const Ligacoes& ligacoes);

// gatilho (tipo + literal) + contexto + corpo.
struct Plano {
    Evento gatilho;
    Contexto contexto;
    std::vector<Passo> corpo;
    std::optional<Termo> fonte;     // +b[source(F)] do Jason: vazio aceita qualquer fonte
    int numero = 0;                 // posição no agente (1, 2, 3...), só para o rastro
    std::string texto_original;     // como estava escrito no .asl (o leitor preenche)
    std::string rotulo;             // o @rotulo do .asl, se tinha
    FuncaoInterna contexto_do_agente;   // usado no lugar de "contexto" quando existe (.asl)

    Plano(const std::string& tipo, const Crenca& literal, Contexto contexto = sempre,
          const std::vector<Passo>& corpo = {}, std::optional<Termo> fonte = std::nullopt)
        : gatilho(tipo, literal), contexto(contexto), corpo(corpo), fonte(fonte) {}

    // O plano como texto: o do .asl, ou um resumo para planos montados em C++.
    std::string texto() const;
};

// Um plano aplicável e as ligações com que ele vai rodar.
struct Opcao {
    Plano plano;
    Ligacoes ligacoes;
};

}  // namespace bdi
