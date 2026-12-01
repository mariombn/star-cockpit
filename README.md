# Star Cockpit

**Star Citizen** adiciona 39 ações independentes ao menu **Tipo de Ação** do [go-deck](https://github.com/mariombn/go-deck). Escolha o jogo no editor e atribua a função desejada a qualquer botão. Os ícones acompanham o estado observado no PC e aparecem tanto no navegador do celular quanto no Rise Mode Vision 2. O usuário organiza os grids e escolhe quando navegar entre eles.

![Ícone Star Cockpit](icons/star-cockpit.png)

## Instalação

No desktop, abra o catálogo de plugins do go-deck, escolha Star Citizen e instale. Para instalar manualmente, selecione o ZIP correspondente a seu sistema em [Releases](https://github.com/mariombn/star-cockpit/releases). As distribuições incluem o interpretador e as dependências para Windows x64 ou Linux x86-64. O go-deck inicia o processo do plugin e controla o hardware. O plugin também funciona só com o celular.

Os botões **+1 PIP** e **−1 PIP** também funcionam em sessões sem telemetria. Eles enviam o atalho configurado quando o jogo está em foco. A indicação de personagem a pé ou em EVA bloqueia esses comandos quando disponível. O MFD de energia da nave mostra a alocação resultante.

Para os estados ao vivo, o cliente do jogo deve disponibilizar o fluxo gRPC local na porta 2942. Na build usada para desenvolver o painel, o RSI Launcher precisa herdar **GRPC_CLIENT_SERVER_ENABLED=true** antes de iniciar o jogo. No Windows, um exemplo para uma sessão do PowerShell é:

```powershell
$env:GRPC_CLIENT_SERVER_ENABLED = 'true'
& 'C:\Program Files\Roberts Space Industries\RSI Launcher\RSI Launcher.exe'
```

No Linux com LUG Helper, inclua `export GRPC_CLIENT_SERVER_ENABLED=true` no script que abre o RSI Launcher. Se o launcher já estiver rodando, encerre-o antes de reabri-lo com a variável. A telemetria começa quando o personagem entra em uma sessão.

- **Linux** utiliza a janela Wine via X11/XWayland e requer acesso de escrita a `/dev/uinput` para os atalhos. O envio verifica o foco real da janela do jogo antes e durante cada comando.
- **Windows** utiliza a janela nativa em primeiro plano e a API SendInput. Execute go-deck e jogo com o mesmo nível de privilégios.
- O diretório do canal vem do processo do jogo. O plugin usa como alternativa a instalação LIVE padrão do Windows ou do LUG Helper. Para outra instalação, inicie o **go-deck** com a variável **STAR_CITIZEN_LIVE** contendo o caminho completo da pasta LIVE, PTU ou outro canal que contenha Game.log e Bin64.
- O plugin relê os atalhos personalizados do teclado em `user/client/0/Profiles/default/actionmaps.xml`. Um comando sem tecla configurada apresenta **SEM ATALHO**. As teclas de nave exigem que o personagem ocupe um posto da nave. As teclas FPS exigem movimento a pé ou EVA.

## Ações

| Grupo | Ações disponíveis |
| --- | --- |
| Nave | Armas, Motor, Escudo, Energia geral, Preparar para voo, Chamar hangar, Trem de pouso, VTOL, Faróis, Visão noturna, Tripulação, SCM/NAV, Acoplar, Destravar portas |
| Energia | +1 e −1 pip para Armas, Motor e Escudo, Redefinir distribuição, Refrigeração, Sensores, Vida a bordo |
| FPS | Inventário, Capacete, Lanterna, Limpar viseira, mobiGlas, Arma primária, Arma secundária, Pistola, Recarregar, Coldre, Mapa, Dispositivo, Saúde, Oxigênio, Movimento |

Os ícones dos módulos mostram LEDs verdes e vermelhos para os estados confirmados. Trem e VTOL usam âmbar durante o movimento. Nos seis controles de pips, o sinal grande diferencia a operação e o ícone menor identifica o módulo. O HUD da nave informa a contagem de pips.

O plugin lê as letras do HUD para a borda vermelha de **SCM** e azul de **NAV**. A iluminação do ícone de troca acompanha o modo. A leitura exige uma primeira pessoa com o HUD visível, em foco, e um desenho de indicador compatível. Os modelos foram obtidos no visor de uma F8C a 1080p. A cor volta ao neutro quando a confirmação expira.

Capacete, armas, coldre e inventário usam o registro de equipamento do personagem. A lanterna mostra **SEM CAPACETE** quando ele está fora da cabeça. Com o capacete vestido, o jogo pode deixar o estado do facho indisponível. **SEM DADO** e **SEM LEITURA** identificam informações indisponíveis. **ENVIADO** confirma o envio do atalho. O jogo determina o resultado.

## Desenvolvimento

Python 3.12. Crie um ambiente virtual e execute a partir da raiz:

```sh
python -m pip install -r requirements.txt pyinstaller
python -m unittest discover -s tests -v
python scripts/manifest.py
python scripts/package.py
python scripts/smoke.py
```

O ponto de entrada de desenvolvimento é `python plugin.py`. O formato público das ações está em `go-deck-plugin.json`. O go-deck envia linhas JSON por stdin e recebe resultados e imagens PNG por stdout. O diagnóstico usa stderr. Depois de publicar o commit, envie sua tag de versão em um push separado. A CI compila no Linux e no Windows e testa o executável extraído de cada ZIP antes de publicar a release.

Este projeto comunitário utiliza comunicação local do jogo. Star Citizen e suas marcas pertencem aos respectivos titulares. O esquema de telemetria e os comandos iniciais correspondem à build 13220821 e podem mudar com as versões do jogo. Licença do código em [LICENSE](LICENSE), dos ícones Lucide em [icons/LICENSE](icons/LICENSE) e das fontes em [fonts](fonts).

Marcador de descoberta do catálogo do go-deck: `godeckpluginv1`.
