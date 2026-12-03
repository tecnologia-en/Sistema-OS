# Enfoque OS 1.0.15 — interface homologada em piloto FEIRA1

- Menu iniciar: pre-realizacao, deslizamento de 96 ms sem fade, alternancia abrir/fechar por botao e tecla Windows; fechamento por clique externo.
- Barra: fundo com alfa 0,76, mascote original aprovada em vez da marca Windows, contorno pela transparencia e tamanho +16%; hover e pressao; novos SVGs de identificacao do PC, seta e estados Ethernet/Wi-Fi/offline.
- Bateria: cinco niveis, raio sobre a mesma bateria apenas quando sysfs informa Charging; sem raio quando Full/Discharging/Not charging. Sem indicador falso em desktop.
- Gaveta de segundo plano: popup sem foco, ancorado na seta, contagem, icones e controle de brilho com porcentagem; sem incorporar janelas XEmbed. SNI/DBusMenu preservados; AnyDesk legado tem atalho nativo enquanto o processo estiver em execucao. Outros clientes exclusivamente XEmbed nao aparecem automaticamente na gaveta; sua integracao futura exige validacao separada.
- Preserva N960K e demais componentes da 1.0.14. Configuracoes do piloto identificadas e migradas com backup no proximo login grafico; demais perfis personalizados preservados.
- Publicacao do core APT assinado. O novo visual entra na proxima sessao grafica; nao e necessario reiniciar os aplicativos dos funcionarios durante a publicacao. Nenhuma nova ISO faz parte desta entrega.
