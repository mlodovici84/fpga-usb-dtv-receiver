"""Captura RAW da V54 pelo canal A do FT2232HL, usando o driver D2XX."""
import argparse
import json
import queue
import re
import threading
import time
from pathlib import Path

BLOCO_USB = 65536  # Limite de uma leitura do driver. Não é o tamanho do TS.


def dispositivos():
    # A importação fica aqui para o leitor de arquivos funcionar sem a placa.
    import ftd2xx as ftdi
    return [ftdi.getDeviceInfoDetail(i) for i in range(ftdi.createDeviceInfoList())]


def abrir_ftdi(a):
    import ftd2xx as ftdi
    from ftd2xx import defines as d

    # Prefiro o número de série. O índice pode mudar ao conectar outra placa.
    if a.index is not None:
        return ftdi.open(a.index)
    if a.loc_id is not None:
        return ftdi.openEx(a.loc_id, d.OPEN_BY_LOCATION)
    serie = a.serial or 'FT2232HLA'
    return ftdi.openEx(serie.encode('ascii'), d.OPEN_BY_SERIAL_NUMBER)


def configurar(dev):
    from ftd2xx import defines as d

    # Mantive os ajustes usados na captura original da V54.
    dev.resetDevice()                             # Reinicia a interface selecionada.
    dev.setUSBParameters(BLOCO_USB, BLOCO_USB)   # Tamanhos de transferência do driver.
    dev.setLatencyTimer(2)                        # Temporizador de latência em ms.
    dev.setFlowControl(d.FLOW_RTS_CTS, 0, 0)     # Controle de fluxo usado na V54.
    dev.setTimeouts(100, 100)                     # Limites de leitura e escrita em ms.
    dev.setBitMode(0, 0)                         # Sai do modo anterior.
    time.sleep(0.05)
    dev.setBitMode(0xFF, 0x40)                   # 0x40 seleciona o FT245 FIFO síncrono.
    time.sleep(0.02)
    dev.purge(d.PURGE_RX | d.PURGE_TX)           # Descarta dados antigos antes de iniciar.


def ler_uart(porta, inicio, parar, registros, avisos, enviar):
    # A UART traz apenas os contadores da FPGA. O vídeo vem pelo canal A.
    try:
        while not parar.is_set():
            linha = porta.readline().decode('ascii', errors='replace').strip()
            if not re.fullmatch(r'F=[0-9A-Fa-f]{16}', linha):
                continue
            # A mensagem tem 4 dígitos de ocupação, 4 de pico e 8 de perdas.
            r = dict(t_s=round(time.monotonic() - inicio, 3),
                     used=int(linha[2:6], 16), peak=int(linha[6:10], 16),
                     lost=int(linha[10:18], 16))
            registros.append(r)
            r['delta'] = (r['lost'] - registros[0]['lost']) & 0xFFFFFFFF
            enviar('fifo', r)
    except Exception as erro:
        avisos.append(f'UART interrompida: {erro}')


def capturar(a, parar, enviar):
    # Uma fila separa a leitura USB da escrita. Assim o disco pode variar de velocidade.
    fila = queue.Queue(maxsize=512)
    limites = queue.Queue()       # Aqui passam só as posições já gravadas no arquivo.
    erros, avisos, uart, taxas, medidas = [], [], [], [], []
    recebidos = gravados = 0
    destino = Path(a.output)
    relatorio = Path(str(destino) + '.json')
    if destino.exists() or relatorio.exists():
        raise FileExistsError('Escolha outro nome para preservar a captura anterior.')

    def gravar():
        nonlocal gravados
        try:
            while True:
                dados = fila.get()
                if dados is None:             # O aviso de fim vem depois do último bloco.
                    break
                if arquivo.write(dados) != len(dados):
                    raise OSError('O disco gravou apenas parte do bloco.')
                gravados += len(dados)
        except Exception as erro:
            erros.append(f'Disco: {erro}')
            parar.set()

    def acompanhar():
        # Faz a releitura só o que já está no disco. O cálculo RS pode ficar atrás da USB.
        try:
            from analise import Monitor
            monitor = Monitor(a.rs, a.cc)
            with destino.open('rb') as leitura:
                while True:
                    limite = limites.get()
                    if limite is None:
                        break
                    while leitura.tell() < limite:
                        trecho = leitura.read(min(2040000, limite - leitura.tell()))
                        if not trecho:
                            raise OSError('Fim inesperado ao reler a captura.')
                        resultado = monitor.medir(trecho)
                        medidas.append(resultado)
                        enviar('ts', resultado)
        except Exception as erro:
            avisos.append(f'Monitor TS interrompido: {erro}')

    dev = abrir_ftdi(a)
    porta = arquivo = escritor = telemetria = analise = None
    inicio = None
    interrompida = False
    try:
        if a.uart_port:
            import serial
            porta = serial.Serial(a.uart_port, 115200, timeout=0.2)
        configurar(dev)
        # O modo xb impede sobrescrita. Sem buffer, o monitor vê os blocos escritos.
        arquivo = destino.open('xb', buffering=0)
        escritor = threading.Thread(target=gravar)
        escritor.start()
        if a.rs or a.cc:
            analise = threading.Thread(target=acompanhar)
            analise.start()
        inicio = ultimo = time.monotonic()
        anteriores = 0
        if porta:
            telemetria = threading.Thread(target=ler_uart,
                args=(porta, inicio, parar, uart, avisos, enviar))
            telemetria.start()

        # Este é o laço principal da aquisição USB.
        while time.monotonic() - inicio < a.seconds:
            if parar.is_set() or (a.stop_file and Path(a.stop_file).exists()):
                interrompida = True
                break
            disponiveis = dev.getQueueStatus()  # Bytes que o driver já recebeu.
            if disponiveis:
                quantidade = min(disponiveis, BLOCO_USB)
                dados = dev.read(quantidade)    # Lê bytes brutos, mesmo no meio de um TS.
                recebidos += len(dados)         # Uso o tamanho realmente devolvido.
                if dados:
                    try:
                        fila.put_nowait(dados)  # O escritor mantém a ordem de chegada.
                    except queue.Full:
                        # Ainda tento salvar o bloco atual antes de encerrar com erro.
                        erros.append('Fila do PC cheia. Captura interrompida.')
                        fila.put(dados, timeout=1)
                        break
            else:
                time.sleep(0.001)               # Evita consultar uma fila vazia sem pausa.

            agora = time.monotonic()
            if agora - ultimo >= 0.5:
                taxa = (recebidos - anteriores) / (agora - ultimo) / 1e6
                ponto = dict(seconds=agora-inicio, received=recebidos, MB_s=taxa)
                taxas.append(ponto)
                enviar('usb', ponto)
                if analise:
                    limites.put(gravados)
                ultimo, anteriores = agora, recebidos
    except KeyboardInterrupt:
        interrompida = True
    except Exception as erro:
        if arquivo is None:
            raise
        erros.append(f'Aquisição: {erro}')
    finally:
        fim = time.monotonic()
        parar.set()
        # Libero a placa antes de esperar o restante dos cálculos.
        try:
            dev.setBitMode(0, 0)
        except Exception as erro:
            avisos.append(f'Reset FTDI: {erro}')
        try:
            dev.close()
        except Exception as erro:
            avisos.append(f'Fechamento FTDI: {erro}')
        if telemetria and telemetria.ident is not None:
            telemetria.join()
        if porta:
            try:
                porta.close()
            except Exception as erro:
                avisos.append(f'Fechamento UART: {erro}')
        if escritor:
            while escritor.is_alive():
                try:
                    fila.put(None, timeout=0.1)
                    break
                except queue.Full:
                    continue
            if escritor.ident is not None:
                escritor.join()
        if arquivo:
            arquivo.close()
        if analise and analise.ident is not None:
            limites.put(gravados)
            limites.put(None)
            analise.join()

    duracao = fim - inicio if inicio is not None else 0
    if not recebidos:
        erros.append('Nenhum byte recebido. Confira o canal A, a FPGA e o TSCLK.')
    if recebidos != gravados:
        erros.append('O total gravado difere do total recebido.')
    # Registra também a fração final, inclusive em capturas com menos de 0,5 s.
    if inicio is not None and fim > ultimo:
        taxas.append(dict(seconds=duracao, received=recebidos,
                          MB_s=(recebidos-anteriores)/(fim-ultimo)/1e6))
        enviar('usb', taxas[-1])
    if a.uart_port and not uart:
        avisos.append('Nenhuma mensagem de FIFO recebida.')
    if (a.rs or a.cc) and (not medidas or not medidas[-1]['sincronizados']):
        avisos.append('Sem sincronismo TS204. Confira o formato do sinal.')
    resumo = dict(file=str(destino), elapsed_s=duracao, usb_bytes=recebidos,
                  saved_bytes=gravados, mean_MB_s=recebidos/duracao/1e6 if duracao else 0,
                  stopped_by_user=interrompida and not erros, completed=not erros and not interrompida,
                  errors=erros, warnings=avisos, uart=uart, usb_samples=taxas,
                  uart_lost_delta=uart[-1]['delta'] if len(uart)>1 else None,
                  ts204_windows=medidas, rs_enabled=a.rs, cc_enabled=a.cc)
    with relatorio.open('x', encoding='utf-8') as saida:
        json.dump(resumo, saida, indent=2, ensure_ascii=False)
    return resumo


def argumentos(args=None):
    # Os mesmos parâmetros servem para o terminal e para os botões da janela.
    p = argparse.ArgumentParser(description=__doc__)
    grupo = p.add_mutually_exclusive_group()
    grupo.add_argument('--serial')
    grupo.add_argument('--index', type=int)
    grupo.add_argument('--loc-id', type=lambda x: int(x, 0))
    p.add_argument('--list', action='store_true')
    p.add_argument('--seconds', type=float, default=60)
    p.add_argument('--output', default=time.strftime('RAW_V54_%Y%m%d_%H%M%S.bin'))
    p.add_argument('--uart-port')
    p.add_argument('--stop-file')
    p.add_argument('--rs', action='store_true', help='Verificar as síndromes RS')
    p.add_argument('--cc', action='store_true', help='Acompanhar o PID 0x0111')
    a = p.parse_args(args)
    if not 0 < a.seconds < float('inf'):
        p.error('Duração inválida')
    return a


if __name__ == '__main__':
    opcoes = argumentos()
    if opcoes.list:
        for i, info in enumerate(dispositivos()):
            print(i, info)
    else:
        def mostrar(tipo, dados):
            print(tipo, dados, flush=True)

        resultado = capturar(opcoes, threading.Event(), mostrar)
        print('Arquivo:', resultado['file'], 'Bytes gravados:', resultado['saved_bytes'])
        for mensagem in resultado['errors'] + resultado['warnings']:
            print(mensagem)
        if resultado['errors']:
            raise SystemExit(1)
