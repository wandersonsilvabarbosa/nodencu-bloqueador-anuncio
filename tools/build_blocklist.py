#!/usr/bin/env python3
"""Pré-processa blocklists de hosts/domínios em um blob ordenado de hashes
FNV-1a truncados para o bloqueador de anúncios ESP32-C3. Os hashes vivem na flash
e são buscados binariamente no dispositivo, então não é preciso PSRAM.

HASH_BYTES PRECISA corresponder ao firmware (src/main.cpp). 5 bytes (40 bits)
mantêm ~0 colisões até ~500 mil domínios, cabendo meio milhão em <3 MB.

Uso: build_blocklist.py [saida.bin] [fonte ...]
  fonte = arquivo local ou URL. Sem nenhuma informada, baixa um conjunto equilibrado
  para o dia a dia (StevenBlack base + Hagezi Light) ~= 100 mil entradas: bloqueia
  anúncios/rastreadores/malware, mas deixa WhatsApp/Instagram/redes sociais/mensagens funcionando.

  Para a build agressiva "testar os limites" (~500 mil, também bloqueia redes sociais/mensagens):
    build_blocklist.py blocklist.bin \\
      https://raw.githubusercontent.com/StevenBlack/hosts/master/alternates/fakenews-gambling-porn-social/hosts \\
      https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/ultimate-onlydomains.txt
"""
import re
import sys, os, math, urllib.request

HASH_BYTES = 5                          # hashes de 40 bits -- precisa corresponder ao firmware
MASK = (1 << (HASH_BYTES * 8)) - 1
FNV_OFFSET = 0xcbf29ce484222325
FNV_PRIME  = 0x100000001b3
U64 = (1 << 64) - 1

# Conjunto padrão que CABE junto com os dois slots de OTA do firmware (~250 mil domínios):
# anúncios + rastreadores + malware, WhatsApp/redes sociais continuam funcionando. ~100 mil
# entradas / 0,5 MB (as listas wildcard do Hagezi dispensam subdomínios que o casamento de
# pais do firmware já cobre). Quer mais? troque light-onlydomains.txt -> pro-onlydomains.txt:
# são 370 mil e só cabem na tabela de partições de app único (sem OTA).
DEFAULT_SOURCES = [
    'https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts',            # base: anúncios + malware
    'https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/light-onlydomains.txt',  # Hagezi Light (wildcard = domínio + subdomínios)
]

# ||dominio^  ou  @@||dominio^  seguido opcionalmente por $modificadores
ADG = re.compile(r'^(@@)?\|\|([a-z0-9._-]+)\^?(\$.*)?$', re.I)

ALLOW_MISSING = False

def fnv(b: bytes) -> int:
    h = FNV_OFFSET
    for c in b:
        h = ((h ^ c) * FNV_PRIME) & U64
    return h & MASK                      # trunca para HASH_BYTES

def norm(d: str) -> str:
    d = d.strip().lower().lstrip('*').lstrip('.').rstrip('.')
    return d[4:] if d.startswith('www.') else d

def read_source(src: str) -> str:
    if os.path.exists(src):
        return open(src, errors='ignore').read()
    print(f'  baixando {src} ...', file=sys.stderr)
    return urllib.request.urlopen(src, timeout=180).read().decode('utf-8', 'ignore')

def main():
    global ALLOW_MISSING
    args = [a for a in sys.argv[1:] if a != '--allow-missing']
    ALLOW_MISSING = '--allow-missing' in sys.argv[1:]
    out = args[0] if args else 'blocklist.bin'
    sources = args[1:] if len(args) > 1 else DEFAULT_SOURCES

    domains, allow = set(), set()
    skipped = 0
    for src in sources:
        try:
            data = read_source(src)
        except Exception as e:
            # Falhe alto: descartar uma fonte em silêncio encolhe a lista sem ninguém notar
            # (aconteceu quando o Hagezi aposentou domains/light.txt). Use --allow-missing para continuar.
            print(f'  !! FALHA ao ler {src}: {e}', file=sys.stderr)
            if not ALLOW_MISSING: sys.exit(1)
            continue
        for line in data.splitlines():
            s = line.strip()
            if s.startswith(('||', '@@')):
                line = s                   # sintaxe AdGuard/ABP: nunca tratar como comentário de hosts
            elif not s.startswith('#') and ('##' in s or '#@#' in s or '#?#' in s or '#%#' in s):
                skipped += 1; continue    # regra cosmética (baidu.com##div.ad) — a antiga
                                          # heurística split('#') engolia '##' e adicionava o
                                          # domínio puro (baidu.com!) à blocklist
            else:
                line = s.split('#', 1)[0].strip()
            if not line or line[0] in '!/[':
                continue
            # Regras básicas AdGuard / ABP: ||exemplo.com^  e regras de permissão @@||exemplo.com^
            m = ADG.match(line)
            if m:
                if m.group(3):            # tem $modificadores (client/dnstype/etc.) -> não dá para expressar, pula
                    skipped += 1; continue
                (allow if m.group(1) else domains).add(norm(m.group(2)))
                continue
            if line.startswith(('||', '@@', '|')) or any(c in line for c in '^$*'):
                skipped += 1; continue    # outra sintaxe adblock (regex, curingas, cosmética) -> pula
            parts = line.split()
            if parts[0] in ('0.0.0.0','127.0.0.1','::1','::'):
                entries = parts[1:]
            else:
                entries = parts if len(parts) == 1 else []
            for d in entries:
                d = norm(d)
                if '.' in d and ' ' not in d:
                    domains.add(d)
    if allow:
        before = len(domains); domains -= allow
        print(f'permitidos       : {before - len(domains):,} removidos ({len(allow):,} regras @@)', file=sys.stderr)
    if skipped:
        print(f'regras ignoradas : {skipped:,} (sintaxe adblock que uma lista de hashes DNS não consegue expressar)', file=sys.stderr)

    hashes = sorted(fnv(d.encode()) for d in domains)
    collisions = len(hashes) - len(set(hashes))
    uniq = sorted(set(hashes))                       # uma entrada por hash distinto
    with open(out, 'wb') as f:
        for h in uniq:
            f.write(h.to_bytes(HASH_BYTES, 'little'))

    n, size = len(uniq), len(uniq) * HASH_BYTES
    print(f'domínios na fonte: {len(domains):,}')
    print(f'entradas de hash : {n:,}  ({HASH_BYTES} bytes / {HASH_BYTES*8} bits)')
    print(f'colisões         : {collisions}  (domínios compartilhando um hash -> bloqueio a mais)')
    print(f'blob na flash    : {size:,} bytes  ({size/1024/1024:.2f} MB)  -> {out}')
    print(f'consulta         : ~{math.ceil(math.log2(max(n,2)))} leituras por consulta')

if __name__ == '__main__':
    main()
