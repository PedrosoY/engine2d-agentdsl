// Leitor de AgentSpeak (.asl): o MESMO arquivo serve para a versão em C++ e em Python.
//
// O que dá para escrever (a sintaxe do Jason):
//
//     // comentário de linha        /* comentário de bloco */
//     bateria_minima(20).                                  crença inicial
//     !limpar_casa.                                        objetivo inicial
//     tem_bateria :- bateria(B) & B >= 20.                 regra (crença deduzida)
//
//     @rotulo +!limpar(C) : sujo(C) & tem_bateria <- aspirar(C); !limpar(C).
//     gatilhos:   +b  -b  +!g  -!g      (com fonte: +pedido(X)[source(A)])
//     contexto:   literal, not literal, &, |, ( ), true, false,
//                 X > 3, X >= 3, X < 3, X <= 3, X == 3, X \== 3, X = expressão
//     corpo:      acao(...)             ação no ambiente (o método registrado com esse nome)
//                 +b   -b   -+b         crer, esquecer, trocar (tira b(_) e põe o novo)
//                 !g   !!g   ?b         subobjetivo, objetivo novo em paralelo, consulta
//                 X = expressão         conta: + - * / div mod e math.abs/min/max/sqrt/floor/ceil/round
//                 .print(...)  .send(agente, tell|untell|achieve, literal)  .broadcast(tell, literal)
//                 .drop_intention(g)  .abolish(b)  .my_name(N)  .fail  true
//
// Um literal do contexto vale se: (1) há uma crença que encaixa, ou (2) uma regra com
// esse nome vale, ou (3) o ambiente tem uma CONDIÇÃO registrada com esse nome que
// devolve true (ex.: condicao("tem_bateria", &Casa::tem_bateria)).
//
// Por dentro: o texto vira tokens (lexer), os tokens viram uma árvore (parser) e a
// árvore vira Planos da biblioteca (instalar). A versão em Python (python/bdi/asl.py)
// segue os mesmos passos, com os mesmos nomes.
#pragma once

#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

#include "bdi/agente.hpp"
#include "bdi/crencas.hpp"
#include "bdi/planos.hpp"

namespace bdi {
namespace asl {

// Erro no .asl (ou entre o .asl e o ambiente), com arquivo e linha.
class ErroASL : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;
};

// ----- a árvore ----------------------------------------------------------------------------
struct No;
using NoPtr = std::shared_ptr<const No>;

struct No {
    enum Tipo { NUMERO, TEXTO, VARIAVEL, LITERAL, CONTA, FUNCAO, E, OU, NAO, CONSTANTE, COMPARACAO };
    Tipo tipo = NUMERO;
    double numero = 0;          // NUMERO
    std::string texto;          // TEXTO: o valor; VARIAVEL, LITERAL, FUNCAO: o nome;
                                // CONTA, COMPARACAO: o operador
    bool valor = false;         // CONSTANTE: true ou false
    std::vector<NoPtr> filhos;  // LITERAL, FUNCAO: os argumentos; CONTA, E, OU, COMPARACAO:
                                // esquerda e direita; NAO: a condição
    NoPtr fonte;                // LITERAL: o F de [source(F)], ou nada
    int linha = 0;
};

// Um passo do corpo como foi lido. tipo: "acao", "+", "-", "-+", "!", "!!", "?", "=" ou "interna".
struct PassoLido {
    std::string tipo;
    NoPtr literal;                  // o literal (ou a variável do "=")
    NoPtr expressao;                // o lado direito do "="
    std::string nome;               // "interna": .print, .send...
    std::vector<NoPtr> argumentos;  // "interna": os argumentos
    int linha = 0;
};

struct PlanoLido {
    std::string rotulo;
    std::string tipo;               // "+", "-", "+!" ou "-!"
    NoPtr gatilho;
    NoPtr contexto;                 // ou nada
    std::vector<PassoLido> corpo;
    int linha = 0;
    std::string texto;              // o plano como estava escrito (sem quebras de linha)
};

struct Regra {
    NoPtr cabeca;                   // um LITERAL
    NoPtr corpo;                    // a árvore do contexto
    std::string texto;              // a regra como estava escrita (para salvar_asl)
};

// O que um .asl declarou. instalar(agente) põe tudo no agente.
struct Programa {
    std::string arquivo;
    std::vector<NoPtr> crencas;
    std::vector<NoPtr> objetivos;
    std::vector<std::shared_ptr<const Regra>> regras;
    std::vector<PlanoLido> planos;

    void instalar(Agente& agente) const;
};

// ----- entradas ----------------------------------------------------------------------------
Programa ler_texto(const std::string& texto, const std::string& arquivo = "<texto>");
Programa ler_arquivo(const std::string& caminho);

// Lê um agente de um arquivo .asl, como o pandas lê uma tabela com read_csv:
//     Agente robo = bdi::ler_asl("agentes/robo.asl");      // o nome do agente é "robo"
//     casa.adicionar_agente(robo);
// O nome padrão é o do arquivo, sem a extensão. rastro=true mostra cada plano escolhido.
Agente ler_asl(const std::string& caminho, const std::string& nome = "", bool rastro = false);

// "estoque(leite, 20)" -> Crenca("estoque", {"leite", 20}). Aceita variáveis: "sujo(C)".
Crenca ler_literal(const std::string& texto);

// Responde uma pergunta (um contexto em AgentSpeak) com as crenças, regras e condições.
std::vector<Ligacoes> consultar(Agente& agente, const std::string& pergunta);

// tell passa pelo Ambiente::entregar (que pode ir pela rede); untell e achieve são na memória.
bool enviar_mensagem(Agente& remetente, const std::string& destino, const std::string& tipo,
                     const Crenca& mensagem);

}  // namespace asl

using asl::ErroASL;
using asl::ler_asl;

}  // namespace bdi
