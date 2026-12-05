// O sorveteiro da fábrica de sorvete: quer fazer 5 sorvetes.
// O mesmo arquivo roda em python/exemplos/sorveteria.py e em cpp/exemplos/sorveteria.cpp.
//
// Vem do ambiente (a classe Fabrica):
//   percepções:  estoque(leite, Q), maquina_livre | maquina_ocupada | maquina_quebrada
//   ações:       fazer_sorvete(Sabor), esperar, consertar_maquina

!fazer_lote.

+!fazer_lote
    <- !produzir(chocolate); !produzir(morango); !produzir(baunilha);
       !produzir(limao); !produzir(creme).

+!produzir(S) : maquina_livre & estoque(leite, Q) & Q >= 5 <- fazer_sorvete(S).
+!produzir(S) : maquina_ocupada  <- esperar; !produzir(S).
+!produzir(S) : maquina_quebrada <- consertar_maquina; !produzir(S).

// quando produzir falha (acabou o leite): pede leite e lembra o que faltou fazer
-!produzir(S) <- .send(estoquista, tell, falta(leite)); +pendente(S).

+leite_entregue : pendente(S) <- -pendente(S); -leite_entregue; !produzir(S).
