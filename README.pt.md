# SavePhoenix · Beta privada - Rescate 01 · Windows x64

**Novidades de Rescate 01.** Adicionar abre diretamente o formulário de jogo. Na biblioteca do Drive, é possível confirmar a restauração de uma versão local elegível, atual ou anterior, mesmo sem versão nova. Configurações mostra o registro de inicialização e a permissão do Windows separadamente. Os perfis de aplicativos e documentos já existentes continuam disponíveis.

**Rescate 01.** Após aceitar os termos, digite um nome opcional no primeiro passo e avance ou deixe o campo vazio. No avatar, abra **Usuário atual → Editar nome**. O mesmo menu permite conectar o Google. O modo local e cada conta têm nomes separados neste PC. Use um apelido como Luna, pois ele aparece na pasta das próximas exportações USB. Os arquivos anteriores permanecem onde estão. Ao conectar o Google manualmente pela primeira vez, edite a sugestão local e escolha **Salvar nome** ou **Pular**. A escolha fica neste PC para essa conta. Se pular, a pergunta não se repete.

**Esta branch contém código e guias.** O botão verde **Code → Download ZIP** baixa o código-fonte. Não há instalador público aqui. Para testar o aplicativo, extraia `SavePhoenix-BetaPrivada-Rescate01-Windows-x64.zip` e abra `SavePhoenix.exe`.

Leia as minutas da beta privada (beta-2) antes de aceitar. Você pode relê-las nas configurações. Feche o tutorial antes de jogar, pois a detecção e a sincronização ficam pausadas. O backup manual dispensa o executável. O histórico local é criado automaticamente. Se já houver cópias, a importação PG avisa antes de abrir o seletor de arquivos. Para recuperar uma delas, use **Restaurar versão selecionada**. Nunca apague o histórico para importar.

Selecione uma versão no histórico para exportar. Em **Recuperação e USB**, copie a versão para outra pasta ou use **Importar ZIP do SavePhoenix** em um histórico vazio. A restauração exige confirmação separada.

Os ZIPs de backup PG aceitam somente entradas sem criptografia do tipo STORED ou DEFLATED. Essa verificação preserva as cópias existentes e não impõe novos limites de tamanho aos dados salvos.

**Proteção das partidas.** Antes de importar ou restaurar, o SavePhoenix rejeita índices PG corrompidos ou duplicados e caminhos ambíguos. O limite de 16 MiB vale apenas para `index.json`. Se uma restauração em vários locais for interrompida, a recuperação verifica o registro, os destinos e as cópias anteriores antes de mover arquivos. Se a verificação falhar, mantenha o jogo fechado, preserve os arquivos e o registro e recupere o acesso a todos os locais antes de tentar novamente.

**Sete idiomas** · Español · English · Português (Brasil) · Français · Deutsch · 简体中文 · 日本語

No Linux, com um jogo simulado em execução, as médias ficaram entre 0,29% e 0,72% de um núcleo, com cerca de 33 MiB de memória residente. Com o jogo ativo ou em estado incerto, não houve operações de ZIP, backup, cópia, sincronização ou rede. Faltam medições no Windows e no Legion Go. As capturas podem mostrar versões anteriores.

A validação física desta beta no Windows, no Legion Go e com USB e Drive reais ainda está pendente. Use dados fictícios. Para jogos fora do catálogo, use **+ Pasta** ou **+ Arquivos**.

**Voluntários da beta.** Usem cópias locais ou USB sem conectar o Google. O pacote padrão não inclui cliente OAuth. Não solicitem nem compartilhem o JSON, tokens ou credenciais.

**Somente para o mantenedor autorizado.** Se faltar o cliente, escolha **Configurações → Google Drive → Importar cliente OAuth do Google** e selecione o JSON original para computador sem renomeá-lo. Não o inclua em pacotes para terceiros. A atualização no mesmo usuário do Windows preserva os perfis e o cliente local já importado. Se mudar de cliente, autorize novamente a mesma conta e confira o destino.

[Roteiro PC ↔ Legion Go e USB em espanhol e inglês](docs/PRUEBAS.md)

[Guia em espanhol](docs/GUIA.md) · [Guide in English](docs/GUIDE.en.md)

**F11** alterna a tela cheia. **Esc** volta à janela média. Em Configurar jogo, escolha o modo automático, manual ou desativado. Mantenha o histórico local separado da pasta sincronizada. Antes de jogar no outro dispositivo, aguarde Nova versão pronta e aplique com o jogo fechado.

[Español](README.md) · [English](README.en.md) · **Português (Brasil)** · [Français](docs/GUIDE.fr.md) · [Deutsch](docs/GUIDE.de.md) · [简体中文](docs/GUIDE.zh-CN.md) · [日本語](docs/GUIDE.ja.md)

Esta versão é uma candidata de desenvolvimento, não um lançamento público. Faça cópias de jogos de PC, inclusive os instalados manualmente, sem alterar a licença do jogo.

**Code → Download ZIP** baixa o código-fonte, não o executável. Para executar pelo código, use Python 3.11+ com Tcl/Tk e abra `Iniciar.cmd`. Para compilar o ZIP portátil, veja o [guia de compilação](build_windows/README.md).

1. Extraia todo o ZIP portátil para uma pasta permanente e abra **SavePhoenix.exe**. Mantenha o executável junto das pastas incluídas; não é preciso instalar Python para usar o pacote portátil.
2. Use duas pastas de teste, uma para o jogo e outra para as cópias. Cadastre o jogo, faça duas cópias de um arquivo de teste e restaure a primeira com o jogo fechado. A pasta anterior fica ao lado, com o sufixo `.previa-…`.
3. Use uma pasta disponível off-line com Drive para computador ou siga os passos para conexão direta. Confira a configuração local do Drive acima. Clientes já importados têm prioridade. Use **Usuário atual → Conectar com o Google** e autorize em cada dispositivo; o aplicativo tenta reconectar em segundo plano e pede nova autorização se necessário. Em **Configurações → Google Drive**, selecione a mesma pasta acessível ao aplicativo ou crie uma. A permissão `drive.file` não lista todas as suas pastas. Ative o Drive direto no primeiro computador e vincule o backup pela biblioteca do Drive no segundo. Para migrar, termine as transferências antigas, edite cada perfil e confirme o novo destino. As cópias antigas não são removidas.

Os perfis ficam no SQLite local, por usuário do Windows e dispositivo. A pasta do Drive é separada por conta Google. O JSON antigo é importado sem alteração do original. Use os mesmos identificadores lógicos para as localizações nos dois dispositivos. A restauração antiga de múltiplas localizações posicionais é bloqueada; uma localização compatível continua suportada. Use **Reportar problema** no aplicativo, sem anexar dados privados.

### Backup automático pela Steam ou por atalhos

Nas preferências do jogo, selecione o executável real (não Steam.exe nem um atalho) e ative o backup ao fechar. Deixe o SavePhoenix aberto ou minimizado e inicie o jogo normalmente. O backup começa depois que o último processo correspondente termina. Confirme a ativação em **Configurações → Início com o Windows** para abrir minimizado ao entrar na sua conta. A detecção não aplica versões remotas a jogos que já iniciaram. Sincronize e restaure com o jogo fechado antes de mudar de dispositivo.

A restauração manual é respeitada na próxima execução do jogo pelo SavePhoenix. Crie um novo backup ou desative e reative a opção automática para retomar essa função. Guarde uma cópia independente dos saves reais, evite duas ferramentas restaurando o mesmo jogo e espere o fim da sincronização antes de trocar de dispositivo. A ferramenta conserva versões em conflito, mas não mistura progressos. Os arquivos ZIP não são criptografados ou apagados automaticamente. A beta ainda precisa de testes em Windows real com uma conta Google. O pacote de código inclui `Revisar.cmd` para executar as verificações automatizadas.

## Teste descartável em Windows · 10–15 minutos

A validação física ainda está pendente. Com os dois aparelhos preparados, crie um jogo manual local fictício com duas versões de um texto no PC. Restaure a primeira e exporte a segunda para uma pasta vazia no USB. Aguarde a confirmação antes de ejetar. No Legion Go, configure o mesmo nome e tipo de pasta com histórico vazio. Importe o ZIP PG e confira que o texto local não mudou. Com o jogo fechado, confirme a restauração e verifique a segunda versão.

O pacote padrão vem sem credenciais. Google-Test é exclusivo do mantenedor para testes autorizados. Em projetos OAuth **External** em **Testing**, o token de atualização do Drive expira após **7 dias**. Se a autorização expirar ou for revogada, as tentativas dessa sessão serão pausadas. Confira o ZIP local antes e depois de autorizar novamente a mesma conta, verificar a pasta e repetir a sincronização.

## Privacidade do diagnóstico

O ZIP local contém apenas texto por padrão. Nada é enviado. Antes de marcar a opção de incluir PNG/JPEG originais na prévia, confira os dados visíveis e os metadados EXIF, que podem revelar sua localização. O relato no GitHub é público. Não publique dados pessoais nem capturas sem revisão.

Revise os dados pessoais do comentário em `diagnostico.txt`. Com métricas ativas e dados disponíveis, abra a aba **Métricas locais** e confira `metricas.json`. Marque a caixa própria para incluir o resumo, separadamente das fotos. Se os dados mudarem, revise novamente. Escolha uma pasta local sem sincronização. Desativar as métricas não apaga ZIPs exportados. O relatório mínimo de interrupção nunca inclui métricas. Se abrir um rascunho de e-mail, anexe o ZIP manualmente após a revisão.

Guarde os dois tipos de relatório e o JSON em uma pasta local sem sincronização, fora de partidas, importações, históricos e destinos de backup. Se o USB configurado estiver desconectado ou não puder ser verificado, conecte a unidade correta ou confira o destino antes de tentar novamente. Nem todo sincronizador externo pode ser detectado. Não há caixa de e-mail configurada nem envio automático.

## Métricas locais opcionais

Para identificar etapas lentas, abra **Ver opções** antes de adicionar ou configurar um jogo. Fechar ou recusar dispensa o aviso nesta sessão. Em **Configurações → Métricas locais**, você pode ativar, apagar ou desativar e apagar. Até 1000 tentativas manuais ficam agrupadas por faixa de duração e resultado (sucesso, erro ou cancelamento) na memória até sair. Confira a prévia antes de confirmar a exportação local. Apagar as métricas não remove arquivos já exportados. Use **Relatar problema** mesmo com as métricas desligadas. Nada é enviado ou anexado automaticamente.

## Possível encerramento inesperado

Um marcador local guarda apenas o estado da sessão. Não identifica a causa de uma interrupção e pode falhar se não houver acesso ao arquivo. Se o aplicativo iniciar minimizado, restaure a janela para ver o aviso. **Revisar relatório** mostra a versão atual e o código `POSSIBLE_UNCLEAN_EXIT`. Salvar gera um ZIP local de texto e remove o aviso. **Adiar** ou fechar mantém um único aviso para a próxima abertura. **Descartar aviso** remove o aviso sem exportar. Nada é enviado. Use **Relatar problema** separadamente para adicionar detalhes. Uma falha na inicialização pode deixar um código genérico e a versão em `startup-error-v1.txt`. Registros antigos não são lidos nem anexados.

## Buscar partidas conhecidas no Windows

Em **Adicionar**, escolha **Buscar partidas conhecidas** com o jogo fechado. O menu abre sem consultar a Steam. Para qualquer loja, recomendamos **Escolher por nome sem Steam**, selecione um título e clique em **Buscar pasta**. Não precisa digitar um número. A busca verifica só a pasta padrão do título escolhido. Ela pode existir mesmo após a desinstalação.

Para consultar as instalações do catálogo, escolha **Buscar jogos instalados na Steam (opcional)**. **Explorar pastas locais e Steam (avançado)** mantém a busca anterior em pastas locais e na biblioteca principal da Steam. Para indicar o local diretamente, use **+ Pasta** ou **+ Arquivos** no editor.

Confira o caminho e a fonte oficial no painel de detalhes. Use **Revisar pasta** e confirme antes de salvar. A resposta padrão é **Não**. A busca não lê partidas nem inicia backup ou restauração. Para incluir apenas o progresso de Hades, Hades II ou Transistor, cancele e use **+ Arquivos**.

Além de Stardew Valley e Factorio, Rescate 01 inclui Cyberpunk 2077, The Witcher 3, Hades II e Fallout 4. Os quatro novos jogos não estão no ZIP Feedback 01 já entregue. Confira os [AppIDs e as fontes](docs/GUIA.md). O catálogo de dez títulos também inclui Baldur's Gate 3 (Public), Skyrim (2011), Hades e Transistor. Se o Hades usar outro local com /alternatesavemount ou pela Microsoft Store, selecione a pasta ativa manualmente.

Com o Google conectado, abra a biblioteca do Drive e escolha **Exportar biblioteca para USB**. Selecione uma pasta privada e confirme. Todas as versões verificáveis já no Drive são copiadas, inclusive de jogos sem perfil local. Os ZIPs não são criptografados. Aguarde a conclusão antes de remover a unidade. Se faltar o índice ou `complete` for falso, a cópia está incompleta.
