// O robô de limpeza (o exemplo dos tutoriais).
// O mesmo arquivo roda em python/exemplos/robo_limpeza.py e em cpp/exemplos/robo_limpeza.cpp.
//
// Vem do ambiente (a classe Casa):
//   percepções:  sujo(Comodo), bateria(Carga)
//   ações:       aspirar(Comodo), recarregar          -> métodos Casa.aspirar e Casa.recarregar
//   condição:    tem_bateria                           -> método Casa.tem_bateria

!limpar_casa.                                           // o objetivo com que o robô começa

+!limpar_casa
    <- !limpar(sala);
       !limpar(quarto);
       !limpar(cozinha);
       .send(dono, tell, casa_limpa).

+!limpar(C) : sujo(C) & tem_bateria <- aspirar(C).                  // sujo e com bateria
+!limpar(C) : sujo(C)               <- recarregar; !limpar(C).      // sujo, mas sem bateria
+!limpar(C)                         <- +ja_estava_limpo(C).         // senão: já estava limpo
