# SavePhoenix · Beta 08 candidata para Windows

[Guia em espanhol](docs/GUIA.md) · [Guide in English](docs/GUIDE.en.md)

**F11** alterna a tela cheia. **Esc** volta à janela média. Em Configurar jogo, escolha o modo automático, manual ou desativado. Mantenha o histórico local separado da pasta sincronizada. Antes de jogar no outro dispositivo, aguarde Nova versão pronta e aplique com o jogo fechado.

[Español](README.md) · [English](README.en.md) · **Português (Brasil)**

Esta versão é uma candidata de desenvolvimento, não um lançamento público. Faça cópias de jogos de PC, inclusive os instalados manualmente, sem alterar a licença do jogo.

**Code → Download ZIP** baixa o código-fonte, não o executável. Para executar pelo código, use Python 3.11+ com Tcl/Tk e abra `Iniciar.cmd`. Para compilar o ZIP portátil, veja o [guia de compilação](build_windows/README.md).

1. Extraia todo o ZIP portátil para uma pasta permanente e abra **SavePhoenix.exe**. Mantenha o executável junto das pastas incluídas; não é preciso instalar Python para usar o pacote portátil.
2. Use duas pastas de teste, uma para o jogo e outra para as cópias. Cadastre o jogo, faça duas cópias de um arquivo de teste e restaure a primeira com o jogo fechado. A pasta anterior fica ao lado, com o sufixo `.previa-…`.
3. Use uma pasta disponível off-line com Drive para computador ou siga os passos para conexão direta. Habilite a API do Drive no Google Cloud e salve o mesmo JSON do cliente OAuth de desktop em `%LOCALAPPDATA%\SavePhoenix\credentials.json` nos dois dispositivos. O cliente não é incluído. Use **Vincular Google Drive** e autorize em cada dispositivo; o aplicativo tenta reconectar em segundo plano e pede nova autorização se necessário. Em **Pasta do Google Drive**, selecione a mesma pasta acessível ao aplicativo ou crie uma. A permissão `drive.file` não lista todas as suas pastas. Ative o Drive direto no perfil de cada jogo e use o mesmo nome nos dois dispositivos. Para migrar, termine as transferências antigas, edite cada perfil e confirme o novo destino. As cópias antigas não são removidas.

Os perfis ficam no SQLite local, por usuário do Windows e dispositivo. A pasta do Drive é separada por conta Google. O JSON antigo é importado sem alteração do original. Use os mesmos identificadores lógicos para as localizações nos dois dispositivos. A restauração antiga de múltiplas localizações posicionais é bloqueada; uma localização compatível continua suportada. Use **Reportar problema** no aplicativo, sem anexar dados privados.

### Backup automático pela Steam ou por atalhos

Nas preferências do jogo, selecione o executável real (não Steam.exe nem um atalho) e ative o backup ao fechar. Deixe o SavePhoenix aberto ou minimizado e inicie o jogo normalmente. O backup começa depois que o último processo correspondente termina. Ative a opção de iniciar com o Windows para abrir minimizado ao entrar na sua conta. A detecção não aplica versões remotas a jogos que já iniciaram. Sincronize e restaure com o jogo fechado antes de mudar de dispositivo.

A restauração manual é respeitada na próxima execução do jogo pelo SavePhoenix. Crie um novo backup ou desative e reative a opção automática para retomar essa função. Guarde uma cópia independente dos saves reais, evite duas ferramentas restaurando o mesmo jogo e espere o fim da sincronização antes de trocar de dispositivo. A ferramenta conserva versões em conflito, mas não mistura progressos. Os arquivos ZIP não são criptografados ou apagados automaticamente. A beta ainda precisa de testes em Windows real com uma conta Google. O pacote de código inclui `Revisar.cmd` para executar as verificações automatizadas.
