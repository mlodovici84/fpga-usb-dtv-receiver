"""Leitura das capturas RAW da V54. O arquivo só é aberto para leitura."""
from pathlib import Path

import numpy as np

TAMANHO = 204       # 188 bytes de TS + 16 de paridade
BLOCO = 10_000      # Cada ponto do gráfico resume até 10 mil pacotes.
NULO = 0x1FFF
VIDEO = 0x0111      # PID que acompanhei na captura da Globo.


def dobro(x):
    # No GF(256), multiplicar por alfa = 2 é deslocar um bit à esquerda.
    # Se apareceu o nono bit, reduzo pelo polinômio 0x11D.
    y = x.astype(np.uint16) << 1
    y[y >= 256] ^= 0x11D
    return y.astype(np.uint8)


def criar_tabela():
    # A síndrome j é o polinômio recebido avaliado em alfa elevado a j.
    # O byte na posição p contribui com byte * alfa ** (j * (203 - p)).
    # Como as posições se repetem, faço essa conta uma vez para cada byte possível.
    tabela = np.empty((204, 256, 16), dtype=np.uint8)
    for j in range(16):
        # O último byte tem expoente zero, então entra com o próprio valor.
        valores = np.arange(256, dtype=np.uint8)
        for p in range(203, -1, -1):
            tabela[p, :, j] = valores
            # Andar uma posição para a esquerda multiplica por alfa elevado a j.
            for _ in range(j):
                valores = dobro(valores)
    return tabela


def sindromes(pacotes, tabela):
    # Uma linha por pacote, uma coluna por síndrome (S0 até S15).
    s = np.zeros((len(pacotes), 16), dtype=np.uint8)
    for p in range(TAMANHO):
        # A soma no GF(256) é um XOR. Somo a contribuição desta posição.
        s ^= tabela[p, pacotes[:, p]]
    return s


def sincronizar(dados, inicio):
    # Um 0x47 também pode estar dentro do vídeo. Confiro mais três posições.
    pos = dados.find(b'\x47', inicio)
    while pos >= 0 and pos + 4 * TAMANHO <= len(dados):
        if all(dados[pos + i * TAMANHO] == 0x47 for i in (1, 2, 3)):
            return pos
        pos = dados.find(b'\x47', pos + 1)
    return None


def continuidade(video, anterior):
    erros = 0
    for linha in video:
        ts = linha[:188].tobytes()
        cc = ts[3] & 15                 # O contador ocupa os quatro bits finais.
        modo = (ts[3] >> 4) & 3         # 2 indica adaptação sem carga útil.
        if ts[1] & 0x80 or modo == 0:   # TEI ou cabeçalho reservado
            anterior = None
            continue
        if modo >= 2 and 0 < ts[4] <= 183 and ts[5] & 0x80:
            anterior = None             # A emissora sinalizou descontinuidade.
        if anterior is not None:
            ultimo = anterior[3] & 15
            esperado = ultimo if modo == 2 else (ultimo + 1) % 16
            if cc != esperado and ts != anterior:
                erros += 1
        anterior = ts
    return erros, anterior


class Monitor:
    """Guardo aqui o que preciso lembrar entre uma leitura e a próxima."""

    def __init__(self, rs=True, cc=True):
        self.tabela = criar_tabela() if rs else None
        self.cc_ativo = cc
        self.sobra = b''
        self.alinhado = False
        self.anterior = None
        self.total = self.nulos = self.erros = self.cc = self.pos = 0

    def medir(self, trecho):
        # Uma leitura USB pode cortar o pacote em qualquer posição.
        dados = self.sobra + trecho
        self.pos += len(trecho)
        inicio = 0
        validos_bloco = erros_bloco = 0
        while inicio + TAMANHO <= len(dados):
            if not self.alinhado:
                encontrado = sincronizar(dados, inicio)
                if encontrado is None:
                    # Uma sequência de quatro pacotes ainda pode estar incompleta.
                    inicio = max(inicio, len(dados) - 4 * TAMANHO + 1)
                    break
                inicio = encontrado
                self.alinhado = True

            quantidade = (len(dados) - inicio) // TAMANHO
            linhas = np.frombuffer(dados, np.uint8, quantidade * TAMANHO, inicio)
            linhas = linhas.reshape(-1, TAMANHO)
            # Paro no primeiro sync inválido. Depois vou procurar a nova fase.
            ruins = np.flatnonzero(linhas[:, 0] != 0x47)
            if len(ruins):
                linhas = linhas[:int(ruins[0])]
            if len(linhas):
                # O PID tem 13 bits. Passo para 16 bits antes de deslocar.
                pid = ((linhas[:, 1].astype(np.uint16) & 31) << 8) | linhas[:, 2]
                validos = linhas[pid != NULO]
                self.nulos += len(linhas) - len(validos)
                validos_bloco += len(validos)
                if self.tabela is not None and len(validos):
                    s = sindromes(validos, self.tabela)
                    # Mesmo se várias síndromes falharem, conto o pacote só uma vez.
                    erros_bloco += int(np.count_nonzero(np.any(s != 0, axis=1)))
                if self.cc_ativo:
                    falhas, self.anterior = continuidade(linhas[pid == VIDEO], self.anterior)
                    self.cc += falhas
                inicio += len(linhas) * TAMANHO
            if len(ruins):
                self.alinhado = False
                self.anterior = None  # Não comparo CC através de uma perda de sync.
                inicio += 1

        self.sobra = dados[inicio:]
        self.total += validos_bloco
        self.erros += erros_bloco
        # A porcentagem acumulada usa os totais, sem tirar média dos percentuais.
        taxa = None
        if self.total and self.tabela is not None:
            taxa = 100 * self.erros / self.total
        return dict(pos=self.pos, end=self.pos, total=self.total, nulos=self.nulos,
                    sincronizados=self.total + self.nulos, percentual_rs=taxa,
                    erros=self.erros if self.tabela is not None else None,
                    cc=self.cc if self.cc_ativo else None, bloco=validos_bloco,
                    falhas=erros_bloco if self.tabela is not None else None)


def analisar(arquivo):
    # Uso o mesmo monitor para arquivos antigos e para a captura ao vivo.
    tamanho = Path(arquivo).stat().st_size
    monitor = Monitor()
    with open(arquivo, 'rb') as f:
        while True:
            trecho = f.read(BLOCO * TAMANHO)
            if not trecho:
                break
            resultado = monitor.medir(trecho)
            resultado['tamanho'] = tamanho
            yield resultado
    if not monitor.total + monitor.nulos:
        raise ValueError('Não encontrei quatro pacotes TS204 consecutivos.')
