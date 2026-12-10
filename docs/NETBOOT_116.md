# Enfoque OS 1.0.16 - NetBoot experimental

Branch isolada. Nao substitui a ISO original run134 nem publica pacotes no APT.
A imagem Live usa Debian live-boot fetch=HTTP para baixar filesystem.squashfs
para RAM. O instalador verifica montagem ramfs/tmpfs e SHA-256 antes de qualquer
formatacao. O hash protege contra corrupcao durante transporte; nao autentica
um servidor PXE malicioso. Usar somente rede cabeada confiavel, servidor TI
controlado e hash validado a partir dos artefatos do GitHub.

## Preparacao de uma loja
1. Em um PC auxiliar, extrair o bundle verificado, conferir SHA256SUMS e
   substituir o IP 10.0.2.2 em boot.ipxe pelo IPv4 LAN desse PC (porta 8080).
2. Servir a pasta pelo HTTP apenas na interface LAN; por exemplo:
   python3 -m http.server 8080 --bind IP_DO_PC --directory /pasta/netboot
3. Configurar o servidor PXE/iPXE existente para chainload do binario de
   firmware (undionly.kpxe em BIOS, ipxe.efi ou snponly.efi em UEFI x86_64),
   e passar a URL http://IP_DO_PC:8080/boot.ipxe ao iPXE. Nao ativar um
   segundo servidor DHCP autoritativo; usar proxyDHCP ou DHCP existente,
   com autorizacao do administrador da rede. Secure Boot nao homologado.
4. Selecionar Network Boot IPv4 no computador alvo. O boot e somente Live;
   a formatacao exige escolha e confirmacao manual no instalador.
   Recomenda-se 8 GiB de RAM. Verificar a capacidade em hardware real.
5. A VM de CI testa download HTTP via kernel/initrd, SHA-256, montagem RAM
   e reconhecimento de disco descartavel. Isso nao comprova PXE da BIOS,
   UEFI, compatibilidade de cada NIC ou instalacao/reboot de disco real.

Nenhum dado de loja e apagado pela inicializacao de rede. Nao habilitar
campanhas automaticas nem publicar o pacote experimental em repositorios.
