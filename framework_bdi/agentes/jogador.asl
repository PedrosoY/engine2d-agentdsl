// Um jogador do RoboCup Soccer Simulation 2D.
// O mesmo arquivo roda em python/exemplos/robocup.py e em cpp/exemplos/robocup.cpp.
//
// Vem do ambiente (a classe CampoRoboCup):
//   percepções:  bola(Distancia, Direcao), bola_no_pe, gol(Distancia, Direcao)
//   ações:       correr(Potencia), girar(Angulo), chutar(Potencia, Direcao)
//                (viram os comandos dash, turn e kick do servidor)
//   .send(time, tell, ...) vira o comando say: o RoboCup não deixa escolher quem ouve.

!jogar.

+!jogar : bola_no_pe & gol(_, A)        <- chutar(100, A); !jogar.
+!jogar : bola_no_pe                    <- girar(60); !jogar.      // procura o gol
+!jogar : bola(_, A) & math.abs(A) > 15 <- girar(A); !jogar.       // vira para a bola
+!jogar : bola(_, _)                    <- correr(80); !jogar.     // vai até a bola
+!jogar                                 <- girar(60); !jogar.      // procura a bola

+bola_no_pe <- .send(time, tell, tenho_bola).                      // avisa os colegas
