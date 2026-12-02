# Enfoque OS 1.0.14 - N960K 1.7.8.40

- Atualiza apenas a extensao TEF distribuida, mantendo a ponte USB e os demais componentes da 1.0.13.
- Le o total liquido do SIGE e confere o desconto. Para pagamento unico TEF com valor bruto antigo, atualiza o campo nativo Valor Recebido e verifica a linha antes de enviar.
- Pagamentos mistos nao sao rateados automaticamente. Divergencias interrompem a cobranca; troco somente dentro do dinheiro recebido. Alteracao de total ou das linhas apos envio bloqueia finalizacao ate revisao.
- Mantem a autorizacao nativa do desconto e a confirmacao pelo operador. Testes simulados, sem transacao bancaria real.
- Extensao segue inativa por padrao, sem instalacao forcada em caixas sem TEF. Copias manuais fora do caminho do pacote devem ser atualizadas/recarregadas individualmente, sem interromper vendas.
- Publicacao APT assinada sem recompilacao da ISO.
