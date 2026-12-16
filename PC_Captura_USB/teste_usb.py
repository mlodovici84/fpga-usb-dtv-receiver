"""Teste local com uma FTDI simulada. Não abre a placa nem usa a porta COM real."""
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock, patch, call

from captura import argumentos, capturar
from analise import analisar


def testar():
    # Seleciona oito pacotes com paridade válida e dois nulos da amostra publicada.
    amostra = Path(__file__).parent / 'capturas' / 'RAW_V54_20261213_103256.bin'
    with amostra.open('rb') as arquivo:
        arquivo.seek(173)  # Localiza o primeiro sincronismo desta captura específica.
        pacotes = [arquivo.read(204) for _ in range(10)]
    # Altera um bit de paridade em duas cópias para obter 2 erros em 10 não nulos.
    corrompidos = [p[:-1] + bytes([p[-1] ^ 1]) for p in pacotes[:2]]
    exemplo = b''.join(pacotes + corrompidos)
    original = bytes(16) + exemplo * 2000 + b'fim'
    placa = MagicMock()
    driver = MagicMock()
    driver.openEx.return_value = placa
    porta = MagicMock()
    serial = MagicMock()
    serial.Serial.return_value = porta
    pos = 0

    def ler(n):
        nonlocal pos
        # Valores irregulares para cortar os pacotes em posições diferentes.
        tamanho = min(n, 32117)
        trecho = original[pos:pos + tamanho]
        pos += len(trecho)
        return trecho

    def uart():
        time.sleep(0.02)
        return b'F=000400200000000A\n'

    porta.readline.side_effect = uart
    placa.getQueueStatus.side_effect = lambda: len(original) - pos
    placa.read.side_effect = ler
    with tempfile.TemporaryDirectory() as pasta, patch.dict(sys.modules,
            {'ftd2xx': driver, 'serial': serial}):
        caminho = Path(pasta) / 'teste.bin'
        a = argumentos(['--seconds', '0.65', '--output', str(caminho),
                        '--uart-port', 'COM5', '--rs', '--cc'])
        r = capturar(a, threading.Event(), lambda tipo, dados: None)
        assert r['completed'] and not r['warnings'], r['errors'] + r['warnings']
        assert caminho.read_bytes() == original
        assert r['saved_bytes'] == r['usb_bytes'] == len(original)
        assert r['uart'][0]['peak'] == 32
        assert placa.setBitMode.call_args_list == [call(0, 0), call(255, 64), call(0, 0)]
        placa.close.assert_called_once()
        driver.openEx.assert_called_once_with(b'FT2232HLA', driver.defines.OPEN_BY_SERIAL_NUMBER)
        ao_vivo = r['ts204_windows'][-1]
        releitura = list(analisar(caminho))[-1]
        for chave in ['total', 'nulos', 'erros', 'cc', 'percentual_rs']:
            assert ao_vivo[chave] == releitura[chave]
        assert ao_vivo['total'] == 20000 and ao_vivo['nulos'] == 4000
        assert ao_vivo['erros'] == 4000 and ao_vivo['percentual_rs'] == 20
        print('OK -', len(original), 'bytes idênticos. RS de 20% ao vivo e na releitura.')

        # Uma segunda execução não pode apagar o arquivo anterior.
        try:
            capturar(a, threading.Event(), print)
        except FileExistsError:
            pass
        else:
            raise AssertionError('Aceitou repetir o nome da captura.')

        # Paro durante a leitura e verifico se o último bloco foi salvo.
        pedido = threading.Event()
        pos = 0
        a = argumentos(['--output', str(Path(pasta) / 'parada.bin')])
        placa.read.side_effect = lambda n: pedido.set() or ler(n)
        r = capturar(a, pedido, lambda tipo, dados: None)
        assert r['stopped_by_user'] and not r['completed']
        assert Path(a.output).read_bytes() == original[:32117]
        print('OK - parada manual e proteção contra sobrescrita.')


if __name__ == '__main__':
    testar()
