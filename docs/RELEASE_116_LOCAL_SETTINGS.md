# Enfoque OS 1.0.16 — configurações locais sem solicitação de senha

- Autoriza ajustes rotineiros de Wi-Fi e Ethernet pelo NetworkManager, filas
  de impressoras pelo cups-pk-helper, idioma, teclado e fuso horário.
- A exceção vale exclusivamente para sessões locais ativas de usuários que
  já pertencem ao grupo sudo. Quiosque e TEF continuam excluídos.
- Não altera a senha de login, o sudoers, a autenticação SSH, o firewall,
  as credenciais de Wi-Fi ou o PIN de pareamento Bluetooth. Instalação de
  software, administração genérica como root, discos do sistema e serviços
  continuam sujeitos às políticas existentes.
- Inclui cups-pk-helper como dependência, inclusive na ISO futura, para o
  gerenciador gráfico de impressão usar as autorizações específicas sem
  substituir a autenticação geral do CUPS.
- APT: reempacotar o core 1.0.15 já publicado com a nova regra e a versão
  1.0.16, preservando os demais componentes e o banco de drivers existente.
  Não gerar ISO ou recompilar binários. Validação estática não equivale a
  homologação gráfica em uma loja; testar os ajustes em sessão local.
