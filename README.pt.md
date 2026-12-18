# SavePhoenix · Beta 05 para Windows

[Español](README.md) · [English](README.en.md) · **Português (Brasil)**

Faça cópias de segurança dos seus jogos de PC, mantenha versões anteriores e leve seu progresso do PC para o Legion Go.

**Code → Download ZIP** baixa o código-fonte, não o executável. Para executar pelo código, use Python 3.11+ com Tcl/Tk e abra `Iniciar.cmd`. Para compilar o ZIP portátil, veja o [guia de compilação](build_windows/README.md).

1. Extraia todo o ZIP portátil para uma pasta permanente e abra **SavePhoenix.exe**. Mantenha o executável junto das pastas incluídas; não é preciso instalar Python para usar o pacote portátil.
2. Use duas pastas de teste, uma para o jogo e outra para as cópias. Cadastre o jogo, faça duas cópias de um arquivo de teste e restaure a primeira com o jogo fechado. A pasta anterior fica ao lado, com o sufixo `.previa-…`.
3. Use uma pasta sincronizada pelo Google Drive para computador ou configure um cliente OAuth de desktop para usar **Vincular Google Drive**. A conexão direta exige a mesma conta, o mesmo cliente OAuth e o mesmo nome de jogo nos dois dispositivos. Consulte [LEEME.txt](LEEME.txt).

A restauração manual é respeitada na próxima execução do jogo pelo SavePhoenix. Crie um novo backup ou desative e reative a opção automática para retomar essa função. Guarde uma cópia independente dos saves reais, evite duas ferramentas restaurando o mesmo jogo e espere o fim da sincronização antes de trocar de dispositivo. A ferramenta conserva versões em conflito, mas não mistura progressos. Os arquivos ZIP não são criptografados ou apagados automaticamente. A beta ainda precisa de testes em Windows real com uma conta Google. O pacote de código inclui `Revisar.cmd` para executar as verificações automatizadas.
