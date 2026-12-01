# Enfoque OS 1.0.12 — Compartilhamento LAN dinamico

O servidor CUPS autorizado acompanha a concessao DHCP local, sem VPS. A
cada minuto o timer enfoque-printer-lan verifica o endereco atual e a
identidade da interface. Reaproveita exclusivamente o compartilhamento
explicitamente autorizado no firewall e ACL do CUPS; nao abre uma nova
porta em PCs sem essa configuracao. Somente sub-redes privadas /24 a /28,
uma interface, administracao local, impressoras nao termicas.
A alteracao e validada por cupsd, nft e IPP, com backup e rollback; adia
durante impressao ativa. NIC ou rede alterada exige revisao TI.

Novos clientes: o comando existente enfoque-printer-share client aceita
ipp://HOST.local:631/printers/FILA ou o IP atual no momento do cadastro.
O cliente valida a fila e UUID via IPP, associa o servico DNS-SD local
com o UUID correspondente e grava URI dnssd, nao o IP numerico.
Avahi e ativado somente em clientes/servidores opt-in; cups-browsed segue
desativado. O cliente usa a resolucao DNS-SD nativa de CUPS para localizar
o servico a cada conexao. Sem acesso a rede local/multicast, aguarda
a disponibilidade da fila. Nao e autenticacao criptografica da LAN.

Exemplo (TI):
    sudo enfoque-printer-share share --queue FILA_USB --bind-ip 192.168.0.129 --subnet 192.168.0.0/24 --interface enp2s0
    sudo enfoque-printer-share client --queue FILA_REDE --uri ipp://bancada-icarai.local:631/printers/FILA_USB

Compartilhamentos antigos com uma unica regra reconhecida sao adotados
pelo timer. Clientes legados exigem associacao unica pelo comando client
com host/fila confirmados pela TI: nao se pode deduzir com seguranca
a identidade de uma impressora a partir de um IP DHCP antigo.
As filas legadas existentes sao preservadas; migracao explicita atualiza
apenas URI, nao libera trabalhos pausados, nao muda a impressora padrao.
O reconciliador da VPS em Icarai deve permanecer ate a migracao local
ter sido validada, depois ser desativado para evitar dois gestores.

Versao: scripts/sync-release-version.py --set X.Y.Z sincroniza o manifesto
oficial com GRUB e Syslinux. CI e build ISO sincronizam e validam.
No branch oficial a publicacao permanente em partes verificadas nao
depende de upload redundante da ISO completa como artefato Actions.
O sincronizador APT continua exigindo proveniencia e hashes, mas aceita
um banco de drivers que satisfaca a dependencia Debian real do core.
