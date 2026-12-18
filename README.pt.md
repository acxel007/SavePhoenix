# SavePhoenix • Beta 04 para Windows

[Español](README.md) · [English](README.en.md) · **Português** · [Baixar ZIP](https://github.com/acxel007/SavePhoenix/archive/refs/heads/main.zip)

Faça backup dos seus saves, experimente outro caminho no jogo e recupere o progresso anterior. Teste gratuito por tempo limitado, ainda sem data de encerramento. Esta versão não expira automaticamente.

## Primeiros passos

1. Extraia o ZIP em uma pasta permanente. Instale o [Python 3.11 ou superior](https://www.python.org/downloads/windows/) com Tk e o inicializador do Python.
2. Abra **Iniciar.cmd** e selecione Português (Brasil) no topo. A escolha fica salva para a próxima execução e para **Demostracion.cmd**, uma demonstração offline com arquivos temporários. Os controles do Windows podem seguir o idioma do sistema.
3. Crie duas pastas independentes, SavesDemo e BackupDemo. Salve um arquivo de texto com “Nível 1” em SavesDemo. Clique em **Adicionar jogo**, digite Demo e selecione SavesDemo e BackupDemo. Recuse a conexão direta com o Drive neste exercício.
4. Clique em **Fazer backup agora**, altere o texto para “Nível 2” e faça outro backup. Selecione a primeira versão e clique em **Restaurar versão selecionada**. Confira se o texto voltou para “Nível 1”.

**Feche o jogo antes de restaurar. A pasta inteira será substituída.** A pasta anterior fica ao lado com o sufixo .previa-. Guarde uma cópia independente. Nunca selecione a pasta Documentos inteira nem a pasta do usuário. Use pastas pequenas e exclusivas e apenas backups confiáveis. Os ZIPs ficam sem criptografia e não são excluídos automaticamente.

## Jogar e trocar de dispositivo

Ative separadamente a restauração antes de jogar e o backup ao sair. Abra o EXE do jogo pelo SavePhoenix e deixe o aplicativo aberto. Um inicializador que fecha cedo pode disparar o backup antes da hora.

Para testar outro caminho, pause outros serviços de nuvem e escolha **Criar backup e iniciar modo de teste**. Depois de jogar, feche o jogo e clique em **Encerrar teste**. Sim restaura a pasta anterior, Não mantém as mudanças e Cancelar continua o teste. Conquistas e progresso no servidor não são revertidos.

Use uma pasta sincronizada exclusiva para cada jogo e aguarde a sincronização antes de trocar de dispositivo. Para conectar diretamente ao Google Drive, ative a API do Drive no [Google Cloud](https://console.cloud.google.com/), configure o consentimento, adicione seu usuário de teste e solicite o escopo drive.file. Crie um cliente OAuth para computador. Salve o JSON como credentials.json ao lado de Partidas.py nos dois PCs. Nunca compartilhe o arquivo. Execute **PrepararGoogle.cmd** e clique em **Vincular Google Drive** antes de adicionar o jogo. Use a mesma conta, projeto e nome do jogo nas duas máquinas. Trocar de idioma mantém os nomes dos jogos.

Sincronize os dois dispositivos antes de resolver um conflito. Em apenas um deles, escolha uma linha marcada como Ramo e clique em **Continuar a partir deste ramo**. Os dois backups serão mantidos. Sincronize o outro dispositivo antes de jogar. Recupere os backups ausentes antes de retomar a restauração automática.

[Relate problemas](https://github.com/acxel007/SavePhoenix/issues/new) informando idioma, versões do Windows e do Python, jogo, passos e resultados esperado e observado. Remova caminhos pessoais, credenciais e saves. Os testes automatizados simulam o Drive e os controles da interface. Ainda falta validar a execução no Windows e o login real no Google.
