# esp32-c3-adblock

[English](README_EN.md) | [日本語](README_JP.md)

> 🇧🇷 **Fork em português (pt-BR).** Este documento é a tradução completa do README original do
> projeto [esp32-c3-adblock](https://github.com/M-Abozaid/esp32-c3-adblock), de M-Abozaid.
> Neste fork, o firmware, a interface web e o instalador também foram traduzidos para o português.

Um **bloqueador de anúncios DNS estilo Pi-hole** que roda em um **ESP32-C3 de US$ 2** — *sem necessidade de PSRAM*.
Também compila para o **ESP8266** (NodeMCU / D1 mini, 4 MB de flash) — veja as [notas sobre o ESP8266](#notas-sobre-o-esp8266).

> 📰 Destaque no [Tom's Hardware](https://www.tomshardware.com/networking/clever-hacker-fits-537-000-domains-in-a-tiny-usd5-esp32-ad-blocking-dongle-firmware-uses-only-around-50kb-of-ram-and-can-answer-blocked-lookups-in-10-milliseconds), [XDA Developers](https://www.xda-developers.com/this-tiny-esp32-powered-gadget-blocks-537000-domains-only-uses-50kb-of-ram/) e [Korben](https://korben.info/en/half-million-ad-blocking-domains-50kb-ram-esp32.html).

O truque que todo mundo esquece: você não precisa manter a blocklist na RAM. Guarde os
domínios como **hashes de 40 bits ordenados na flash** e faça busca binária. Mais de 140 mil domínios
cabem em ~0,7 MB de flash e são localizados em ~10 ms, usando **~50 KB de RAM**.

```
consulta ──▶ extrai o domínio ──▶ hash FNV-1a (+ sufixos pai)
          ──▶ busca binária na tabela de hashes da flash
               ├─ acerto ──▶ responde 0.0.0.0   (bloqueado)
               └─ erro   ──▶ encaminha ao resolver upstream, repassa a resposta
```

## Por que isso é interessante

A maioria dos DNS sinkholes para ESP32 carrega a blocklist (as *strings* dos domínios) na
RAM, então exige PSRAM. Este projeto armazena **hashes fixos de 5 bytes (40 bits) na flash**:

| | abordagem com strings na RAM | esta (hash na flash) |
|---|---|---|
| Hardware | ESP32 + PSRAM (~US$ 8) | ESP32-C3, sem PSRAM (~US$ 2) |
| 141 mil domínios | ~2,5 MB de RAM | **0,67 MB de flash** |
| RAM usada | quase toda | **~50 KB** |
| Consulta | comparação de strings | ~18 leituras de flash (~10 ms incl. RTT do WiFi) |
| Colisões | n/a | 0 com 141 mil (1 com 537 mil) |

**Por que 40 bits?** É o ponto ideal para este orçamento de flash. As colisões seguem o
limite do aniversário — com 141 mil domínios você tem ~0, com 537 mil cerca de 1 (ou seja, um
domínio azarado é bloqueado a mais). Cair para 32 bits economizaria 20% da flash, mas
custaria ~7 colisões com 250 mil; ir para 64 bits desperdiça 3 bytes por domínio para resolver
um problema que você não tem.

O mesmo truque funciona em chips maiores — não é uma gambiarra para o C3. Em um ESP32-S3
com 16 MB, esses hashes guardam **~2,7 milhões de domínios**, contra ~466 mil para strings
em 8 MB de PSRAM. Hashes na flash vencem strings na PSRAM basicamente em qualquer cenário;
o C3 só torna isso indiscutível.

## Hardware

- Qualquer placa **ESP32-C3** (testado em um C3 SuperMini), 4 MB de flash, **sem PSRAM**
- **ESP32** clássico (DevKit / WROOM, 4 MB) também compila: `pio run -e esp32dev -t upload` e `pio run -e esp32dev -t uploadfs` (confirmado em hardware real na issue #40; o C3 é o alvo principal testado). A leitura de temperatura não é calibrada, então trate-a como aproximada.
- **ESP8266** (NodeMCU / D1 mini / qualquer ESP8266EX com 4 MB de flash) também compila: `pio run -e esp8266 -t upload` — veja as [notas sobre o ESP8266](#notas-sobre-o-esp8266) para o que muda
- Alimente com uma **fonte USB estável** (carregador de celular ou porta USB do roteador).
  Adaptadores USB-C→A baratos/folgados podem causar queda de tensão no rádio durante a transmissão WiFi.
- Um **dongle USB-A → USB-C** permite plugá-lo direto na porta USB livre na traseira da
  maioria dos roteadores — sem fonte, sem caixa extra.

### Notas sobre o ESP8266

O ESP8266 também roda o bloqueador — ele nunca teve PSRAM para começar, e a blocklist
inteira vive na flash como hashes de 40 bits de qualquer forma. É o alvo mais lento e mais
apertado, mas é a placa mais barata que você pode plugar em um roteador.

```bash
pio run -e esp8266 -t upload
pio run -e esp8266 -t uploadfs
```

O que muda no ESP8266 (as builds do C3 e do ESP32 clássico não são afetadas):

| | ESP32-C3 | ESP8266 |
|---|---|---|
| Flash usada | ~1,24 MB | ~0,50 MB de um slot de app de 1.044.464 bytes |
| RAM estática | 78 KB de 320 KB | 44 KB de 80 KB |
| Índice na flash (`INDEX_ENTRIES`) | 4096 | 1024 |
| Cache de hashes (`CACHE_SIZE`) | 256 | 64 |
| Clientes rastreados / domínios personalizados | 96 / 200 | 32 / 50 |
| Identificação de clientes | IP + MAC (tabela ARP do lwIP) | somente IP (sem tabela ARP exposta) |
| Leitura de temperatura | sensor interno | 0 °C (sem sensor) |
| Sistema de arquivos | LittleFS de 1,3 MB | LittleFS de 1 MB |

O índice menor ainda resolve a lista padrão de 112.556 domínios sem erros: o maior bucket
tem 112 hashes, bem dentro da janela de varredura de 256 hashes, então todo hash armazenado
continua alcançável. Se você carregar uma lista muito maior, aumente `INDEX_ENTRIES` e mantenha
`MAX_RANGE >= ceil(domínios / INDEX_ENTRIES)` — `inFlash()` limita o bucket varrido
a `MAX_RANGE`, então um valor pequeno demais perde hashes silenciosamente.

Dois shims fazem isso funcionar: `src/prefs_shim.h` implementa a API `Preferences` (NVS do
ESP32) sobre a EEPROM do ESP8266, e `getMac()` é substituído por um stub (o ESP8266 não
expõe tabela ARP). O OTA de firmware grava a imagem no espaço livre entre o app e o
sistema de arquivos, e o download HTTPS da blocklist usa BearSSL (`setInsecure()`,
`setBufferSizes(8192, 1024)`) em vez de mbedTLS.

### Carcaça

Uma case imprimível para o C3 SuperMini: [`hardware/esp32-c3-supermini-enclosure.stl`](hardware/esp32-c3-supermini-enclosure.stl)

Notas de impressão:
- Não precisa de suportes; camadas de 0,2 mm e ~15% de preenchimento bastam.
- **Mantenha a extremidade da antena livre.** A antena de PCB do C3 é a trilha em zigue-zague na
  borda curta oposta à porta USB-C — não a enterre em plástico sólido nem coloque metal
  perto dela, ou seu RSSI vai sofrer.
- Deixe as aberturas de ventilação livres: a placa fica em repouso entre 45–55 °C.

A case do C3 **não** serve em uma placa ESP8266 (ela tem 44 × 25 mm, dimensionada para
o formato SuperMini). Para placas da classe NodeMCU / D1 mini, use a case paramétrica:
[`hardware/esp8266-enclosure.py`](hardware/esp8266-enclosure.py) gera o STL sozinho (sem
ferramenta CAD), e [`hardware/esp8266-enclosure.scad`](hardware/esp8266-enclosure.scad) é a mesma
geometria para OpenSCAD. Pré-gerada para o NodeMCU de 30 × 58 mm:
[`hardware/esp8266-nodemcu-enclosure.stl`](hardware/esp8266-nodemcu-enclosure.stl)

Meça a placa primeiro — largura entre as duas fileiras de pinos e comprimento da
extremidade USB até a extremidade da antena — depois regenere:

```
python3 hardware/esp8266-enclosure.py --board-w 30 --board-l 58 --out case.stl
```

É uma bandeja: a placa entra por cima, as nervuras laterais prendem as barras de pinos, a
parede final deixa uma abertura para o plugue USB e a extremidade da antena fica aberta.
As mesmas notas de impressão acima se aplicam.

## Compilar e gravar (PlatformIO)

Uma única gravação USB para começar — depois disso, **firmware e blocklist são atualizados por WiFi** (veja abaixo).

> ⚠️ Use um **PlatformIO atual** — o core embutido na extensão PlatformIO do VSCode, ou
> `pip install -U platformio` em um venv. O pacote `platformio` da distro/apt (ex.: 4.3.4) é
> antigo demais e falha com `AttributeError: ... 'resultcallback'` (issue #4). A versão da plataforma está
> fixada no `platformio.ini` (versões mais novas geram a imagem do C3 grande demais para o slot de OTA).

```bash
# 1. copie o modelo de secrets (ignorado pelo git, fica local) e edite-o:
#    - WIFI_SSID / WIFI_PASS são opcionais — deixe os placeholders e use o
#      portal de configuração no próprio dispositivo (abaixo).
#    - WEB_USER / WEB_PASS / OTA_PASS NÃO são opcionais: eles protegem os
#      endpoints do painel que alteram estado (/ban, /addblock, /upload, /update, /setupdate,
#      /forgetwifi) e o OTA pela rede. Escolha valores reais — eles costumavam ficar
#      abertos para qualquer um na LAN.
cp src/secrets.example.h src/secrets.h
#    depois edite src/secrets.h

# 2. compile a tabela de hashes da blocklist (padrão = StevenBlack base + Hagezi Light,
#    ~100 mil entradas, compatível com WhatsApp/redes sociais)
python3 tools/build_blocklist.py data/blocklist.bin

# 3. grave o firmware + o sistema de arquivos da blocklist (a única gravação USB)
pio run -t upload
pio run -t uploadfs          # ESP32 clássico: adicione -e esp32dev a AMBOS os comandos

# 4. observe o boot, anote o IP / abra o painel
pio device monitor          # -> http://c3adblock.local
```

### Suas próprias listas de bloqueio

`build_blocklist.py SAÍDA.bin [FONTE ...]` aceita qualquer combinação de URLs e arquivos locais, em qualquer um
destes formatos:

- **arquivos hosts** — `0.0.0.0 ads.example.com tracker.example.com` (todos os domínios da linha são incluídos)
- **listas simples de domínios** — um domínio por linha
- **regras básicas AdGuard / Adblock** — `||ads.example.com^` bloqueia, `@@||ok.example.com^`
  remove um domínio (por exemplo, para espelhar uma allowlist do AdGuard Home)

Um domínio bloqueado também bloqueia seus subdomínios. Regras que uma lista de hashes DNS não
consegue expressar (regex, curingas, modificadores `$`, regras cosméticas `##`) são ignoradas e
contabilizadas. Uma regra `@@` só desbloqueia aquela entrada exata — ela não consegue abrir
uma exceção de subdomínio dentro de um domínio pai bloqueado. Se uma fonte não puder ser
baixada, a compilação para em vez de gerar silenciosamente uma lista menor
(`--allow-missing` para ignorar).

### Configuração de WiFi (sem regravar)

Se não conseguir conectar (ou se você nunca configurou o `secrets.h`), ele inicia um ponto de acesso aberto
**`C3-AdBlock-XXXX`** com um portal cativo — conecte pelo celular, escolha sua rede,
digite a senha, pronto. Para mudá-lo de rede depois: clique em **Esquecer WiFi** no
painel, ou segure o botão **BOOT** ao ligar, e o portal de configuração
volta. (`/forgetwifi` agora exige autenticação, então não é mais uma URL aberta que você pode
simplesmente visitar — veja Segurança abaixo.)

Algumas placas C3 SuperMini têm antena mal casada e se comportam mal na potência máxima de TX
(#50). O AP de configuração sempre roda a 8,5 dBm, e se o C3 não conseguir entrar no seu WiFi em potência
máxima ele tenta mais uma vez a 8,5 dBm. Para fixar um nível de potência, compile com por exemplo
`-DWIFI_TX_POWER=WIFI_POWER_8_5dBm` em `build_flags`.

## Atualizações over-the-air (sem mais USB)

O painel em **http://c3adblock.local** faz tudo:

- **Blocklist** — arraste um `blocklist.bin` recém-compilado para *Blocklist → Enviar*, ou defina uma
  URL em *Atualização automática remota* e o dispositivo baixa um `blocklist.bin` pré-compilado
  periodicamente. Uma lista padrão nova é recompilada **toda segunda-feira** pelo GitHub Actions e
  publicada em uma URL estável, então colar isto uma vez mantém o dispositivo atualizado sozinho:
  `https://github.com/M-Abozaid/esp32-c3-adblock/releases/download/blocklist/blocklist.bin`
- **Firmware** — envie `.pio/build/c3/firmware.bin` em *Firmware → Atualização OTA*; o
  dispositivo verifica e reinicia na nova imagem. Ou envie por WiFi pela CLI:
  ```bash
  pio run -t upload --upload-port c3adblock.local --upload-protocol espota
  ```

**Tradeoff dos 4 MB de flash:** o OTA de firmware precisa de *dois* slots de app, o que deixa ~1,3 MB para a
blocklist (**máximo de ~250 mil domínios**). A lista agressiva de 537 mil "ultimate" só cabe na
tabela de partições de app único (sem OTA de firmware). Escolha seu tradeoff em `partitions.csv`.

## Segurança

A visualização somente leitura do painel (`/`, `/stats.json`) continua aberta, mas todo
endpoint que altera estado exige **HTTP Basic Auth** (`WEB_USER`/`WEB_PASS` do
`secrets.h`):

- `/ban`, `/addblock`, `/unblock`, `/forgetwifi`
- `/upload`, `/update` (OTA de blocklist e firmware)
- `/setupdate`, `/fetchnow`

O OTA de rede (`ArduinoOTA`, ex.: `pio run -t upload --upload-port c3adblock.local
--upload-protocol espota`) exige o `OTA_PASS` do mesmo arquivo.

Sem isso, qualquer pessoa que alcançasse o dispositivo na LAN poderia regravá-lo
com firmware arbitrário ou reescrever a blocklist sem nenhuma credencial — vale
saber, considerando que o dispositivo fica no caminho de toda consulta DNS da sua rede.
Nomes de domínios bloqueados personalizados também passam por escape HTML antes de serem
renderizados no painel, fechando um caminho de XSS armazenado em que uma string de domínio
contendo marcação (adicionada via `/addblock`) seria executada no navegador de quem visualiza.

**O Basic Auth aqui é um controle de limite de confiança da LAN, não criptografia.** Tudo
é HTTP puro na porta 80 — este chip não tem orçamento realista para rodar um servidor TLS.
As credenciais do Basic Auth são base64 (não criptografadas) e enviadas em toda
requisição autenticada; qualquer um que já consiga farejar o tráfego da sua LAN (WiFi aberto/de
visitantes, ARP spoofing) pode lê-las na rede. Isso protege contra o caso comum —
outro dispositivo na sua rede chamando a API sem credenciais, ou uma aba do navegador
fazendo CSRF — mas não contra um atacante na rede.

**CSRF via Basic Auth em cache:** navegadores anexam automaticamente credenciais Basic Auth
em cache a *qualquer* requisição subsequente a uma origem já autenticada —
incluindo uma disparada por uma página totalmente não relacionada que o mesmo navegador visite
depois (ex.: `<img src="http://c3adblock.local/forgetwifi">`, sem precisar de JS).
Isso permitiria que qualquer página web acionasse silenciosamente esta API depois que você
entrasse no painel uma vez, independentemente de quem esteja na sua LAN. Todo endpoint mutante
acima agora também exige um cabeçalho customizado `X-Requested-With: c3-adblock`, que um CSRF
com `<img>`/`<form>` simples não consegue anexar (só `fetch()` da mesma origem consegue,
que é o que o JS do próprio painel faz) — é por isso que `/forgetwifi` não é mais uma URL
aberta que você visita diretamente; use o botão do painel.

**Credenciais padrão:** se o `secrets.h` ainda tem os valores de exemplo
`CHANGE_ME_WEB_PASSWORD` / `CHANGE_ME_OTA_PASSWORD` do `secrets.example.h`, o dispositivo
inicia com uma "senha" que é pública (está no arquivo de exemplo deste repositório). O firmware
registra um aviso na serial e mostra um banner no painel quando esse é o caso — mas ele ainda
inicia e funciona, então não pule a configuração de valores reais no `secrets.h` antes de confiar
nele em uma rede que você não controla totalmente.

Fora do escopo por enquanto: o ponto de acesso do portal de configuração de WiFi (`C3-AdBlock-XXXX`)
continua aberto (sem criptografia) por design — ele precisa poder ser acessado sem saber
uma senha primeiro. A senha real do WiFi que você digita no portal é tão segura quanto esse
enlace de rádio local durante a breve janela de configuração.

## Como usar

Aponte o DNS de um dispositivo para o IP do C3, ou adicione-o como **resolver secundário** atrás
do seu DNS principal.

**Resolver upstream:** consultas permitidas vão para o Quad9 por padrão. Você pode mudar em
**DNS UPSTREAM** no painel (presets, qualquer IPv4, ou "usar o DNS do roteador"). Mantenha um
resolver público se esta caixa for o *backup* de um Pi-hole/AdGuard distribuído pelo seu roteador, porque
encaminhar para ele falharia exatamente quando o backup é necessário. (Da China, o AliDNS
`223.5.5.5` é muito mais rápido que o Quad9; veja #47.)

**IPv6:** este resolver responde via IPv4. Se o seu roteador também anuncia um servidor DNS IPv6
(RDNSS/DHCPv6), os dispositivos podem usá-lo e contornar o bloqueador, então desative-o ou aponte-o
para outro lugar no roteador.

Teste:

```bash
dig @<ip-do-c3> doubleclick.net   # -> 0.0.0.0  (bloqueado)
dig @<ip-do-c3> github.com        # -> IP real  (encaminhado)
```

## Desempenho do DNS (cache e limites)

O firmware mantém um cache de respostas com TTL (32 entradas) e encaminha as
consultas sem bloquear. Números medidos neste ESP8266 (4 MB, upstream Quad9):

| Cenário | Antes | Agora |
|---|---|---|
| Consulta repetida (em cache) | ~34 ms | ~2–4 ms |
| 5 consultas simultâneas | ~167 ms (uma de cada vez) | ~5 ms em cache / ~150 ms inéditas (uma ida ao upstream) |
| Rajada de 16 domínios (uma página) | 5 de 16 respondidas | 11–12 de 16 |
| 20 consultas/s por 2 s | 31 de 40 (78%) | 40 de 40 (100%) |

Limites que vêm do core do ESP8266, não do firmware:

- A pilha entrega os datagramas em uma cadeia de **5 pacotes** (cada um gasta dois
  pbufs de um pool de 10). O que chega além disso é descartado; o cliente repete a
  consulta e, com o cache, a repetição custa ~2 ms.
- Acima de ~40 consultas/s sustentadas, o roteador/upstream passa a descartar o
  tráfego do dispositivo por alguns segundos. O firmware detecta o silêncio,
  recria o socket (porta nova) e volta sozinho em ~5 s — sem reiniciar.
  Para muitos clientes de uma vez, o ideal ainda é um Raspberry Pi com Pi-hole.

## Armadilhas (aprendidas na prática)

- **ModemManager** (padrão no Fedora/Ubuntu) captura `/dev/ttyACM0` e alterna
  DTR/RTS, o que **reinicia o C3** e bloqueia a serial. Correção:
  ```bash
  sudo systemctl stop ModemManager
  echo 'ATTRS{idVendor}=="303a", ENV{ID_MM_DEVICE_IGNORE}="1"' | sudo tee /etc/udev/rules.d/99-esp-no-modemmanager.rules
  sudo udevadm control --reload-rules && sudo udevadm trigger
  ```
- O console USB-Serial-JTAG do C3 pode engolir a saída de boot inicial até o host
  conectar (`while(!Serial)` ajuda).
- Clientes DNS adicionam um registro **EDNS OPT**; uma resposta bloqueada deve conter apenas a
  pergunta + resposta (ANCOUNT=1, NSCOUNT=ARCOUNT=0), senão é malformada.

## Pronto / como pode evoluir

- ✅ Painel web — contadores de bloqueio/permissão por cliente, banir um cliente, adicionar domínios personalizados
- ✅ mDNS (`c3adblock.local`) para descoberta
- ✅ OTA — atualização de firmware + blocklist por WiFi, além de buscas remotas agendadas da blocklist
- ✅ Configuração de WiFi via portal cativo (sem credenciais hardcoded)
- ✅ Release semanal da blocklist + atualizações validadas (um download ruim nunca substitui uma lista funcional)
- ✅ Resolver upstream configurável
- ⬜ Instalador web no navegador com um clique (construído em `docs/`, precisa de hospedagem novamente)
- ✅ Cache de respostas DNS + encaminhamento não bloqueante (#40, #47)
- ⬜ Formato menor na flash (#3/#21): sufixos de 3 bytes, ~40% mais domínios por MB
- ⬜ Atuar como servidor DHCP (distribuindo a si mesmo como DNS) para plug-and-play de verdade

## Créditos

Inspirado em [s60sc/ESP32_AdBlocker](https://github.com/s60sc/ESP32_AdBlocker) — a
ideia de "responder 0.0.0.0 para domínios da blocklist". Esta é uma implementação
independente, feita do zero, focada na otimização de hashes na flash para chips sem PSRAM.

Este fork em português mantém o crédito integral ao projeto original:
[github.com/M-Abozaid/esp32-c3-adblock](https://github.com/M-Abozaid/esp32-c3-adblock).

## Licença

MIT — veja [LICENSE](LICENSE).
