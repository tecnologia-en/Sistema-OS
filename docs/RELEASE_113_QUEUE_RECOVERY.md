# Enfoque OS 1.0.13 — Filas CUPS resilientes

A politica de erro das filas locais ociosas passa a ser retry-job,
independentemente do fabricante, modelo ou backend. Falhas ordinarias
permitem retentativa do CUPS. Alguns backends devolvem explicitamente
status 4 (stop printer), que o scheduler pode aplicar mesmo com retry-job.

O servico existente enfoque-ipp-recovery passa a verificar todas as filas
locais a cada 10 segundos, sem exigir IPP direto, Canon, estado remoto sem
alertas, papel, tinta, conectividade ou limite de 10 minutos. Correlaciona
o evento de parada automatica com o job e o instante da fila usando o log
CUPS atual e rotacoes disponiveis. O job causador e retido se ainda
pendente: nao cancela, reenvia nem libera documentos retidos. Os demais
jobs seguem normalmente. A fila e reabilitada mesmo se a falha fisica
persistir; o dispositivo ainda pode impedir a impressao.

Pausas/rejeicoes administrativas e filas sem evidencia suficiente nao sao
reabilitadas. O servico nao troca URI, driver, impressora padrao, ACLs,
nem reinicia o CUPS. O scheduler pode parar brevemente entre verificacoes;
nao se promete impedir todo estado stopped em falhas do spooler ou logs
indisponiveis. Inspecao: journalctl -u enfoque-ipp-recovery.
Desativacao administrativa: /etc/enfoque-os/disable-ipp-recovery.
