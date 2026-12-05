// O estoquista da fábrica de sorvete: entrega leite quando alguém avisa que falta.
// Ação (método do ambiente Fabrica): entregar_leite.

+falta(leite) <- entregar_leite; .send(sorveteiro, tell, leite_entregue); -falta(leite).
