# Enfoque OS 1.0.16 - NetBoot Lite (candidato)

Unico modo de rede: NFSv3 TCP somente leitura e hard mount. Kernel e initrd
via HTTP/iPXE; imagem Live por blocos, sem fetch integral/toram. Instalacao
USB continua disponivel. A ISO original run134 e o APT permanecem intactos.
O hash completo e calculado em blocos antes de tocar o disco; o servidor
deve manter os arquivos imutaveis. Durante falhas temporarias, o cliente
NFS espera o retorno do servidor. Falha permanente pode impedir a conclusao.

## PC auxiliar Linux (na mesma LAN cabeada)
1. Reconstruir e conferir o bundle com SHA256_NETBOOT e SHA256SUMS.
2. Extrair os arquivos em /srv/enfoque-netboot, mantendo live/filesystem.squashfs.
   Usar permissoes de leitura para o NFS; somente o administrador pode alterar
   os arquivos. Nao exportar outros diretorios.
3. Ajustar o IPv4 em boot.ipxe (HTTP e nfsroot) para o IPv4 LAN do auxiliar.
   Exportar /srv/enfoque-netboot apenas para o IP do alvo ou a sub-rede
   autorizada (ro,sync,no_subtree_check,all_squash). Exemplo de configuracao
   NFS para IP de teste: /srv/enfoque-netboot 192.168.1.50(ro,sync,no_subtree_check,all_squash).
   Configurar NFSv3 TCP, rpcbind e mountd, com firewall limitado a LAN.
   O auxiliar precisa estar ligado ate a instalacao acabar.
4. Servir kernel, initrd e boot.ipxe via HTTP em interface LAN controlada.
   Exemplo: python3 -m http.server 8080 --bind IP_DO_PC --directory /srv/enfoque-netboot
5. Usar PXE/iPXE existente: undionly.kpxe (BIOS) ou ipxe.efi (UEFI x86_64).
   Encadear boot.ipxe pela URL HTTP. Nao iniciar DHCP autoritativo concorrente.
   Secure Boot e firmware especifico ainda nao homologados.
6. Escolher Network Boot IPv4 no alvo. Ele entra no Live; a escolha do disco
   e confirmacao manual continuam obrigatorias. Nao desconectar nenhum cabo.
   O menu de distribuicao nao possui comandos de formatacao automatica.

A build testa boot NFS em VMs de 2 e 4 GiB, checksum, NFS hard/ro e reconhecimento
de disco descartavel. Tambem tenta instalacao completa num qcow2 em VM de 2 GiB.
Aprovacao do CI nao equivale a homologacao de todos os firmwares, drivers ou
primeiro reboot no hardware real. Validar em equipamento nao critico primeiro.
