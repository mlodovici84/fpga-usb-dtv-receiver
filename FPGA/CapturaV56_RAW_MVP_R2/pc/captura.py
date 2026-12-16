"""Grava os bytes recebidos do canal A do FT2232H em um arquivo RAW."""
import argparse
import time
from pathlib import Path
import ftd2xx as f
from ftd2xx import defines as d

p = argparse.ArgumentParser(description=__doc__)                  # Configura a captura
p.add_argument("--serial", default="FT2232HLA")                   # Seleciona o canal A pelo identificador USB.
p.add_argument("--seconds", type=float, default=10)               # Define a duracao em segundos.
p.add_argument("--output", type=Path)                            # Permite escolher outro nome de arquivo.
a = p.parse_args()                                               # Le os argumentos da linha de comando.
if not 0 < a.seconds < float("inf"):                             # Rejeita duracoes invalidas.
    p.error("Informe uma duracao positiva e finita.")
out = a.output or Path(time.strftime("RAW_%Y%m%d_%H%M%S.bin"))   # Identifica a captura pela data e hora.


dev = f.openEx(a.serial.encode("ascii"), d.OPEN_BY_SERIAL_NUMBER) # Abre o FT2232H pelo driver D2XX.

try:
    dev.resetDevice()                                            # Reinicia a interface USB.
    dev.setUSBParameters(65536, 65536)                           # Configura blocos de 64 KiB.
    dev.setLatencyTimer(2)                                       # Define a latencia do driver em milissegundos.
    dev.setFlowControl(d.FLOW_RTS_CTS, 0, 0)                     # Mantem a configuracao da bancada.
    dev.setTimeouts(100, 100)                                    # Limita a espera das operacoes USB.
    dev.setBitMode(0, 0)                                         # Sai do modo anterior.
    time.sleep(0.05)                                             # Aguarda a transicao do FT2232H.
    dev.setBitMode(0xff, 0x40)                                   # Ativa a FIFO sincrona FT245.
    time.sleep(0.02)                                             # Aguarda a estabilizacao da interface.
    dev.purge(d.PURGE_RX | d.PURGE_TX)                           # Limpa os dados anteriores no FTDI.

    print(f"Captura de {a.seconds:g} s em {out}")
    with out.open("xb") as dest:                                 # Cria o arquivo binario
        end = time.time() + a.seconds                       # Determina o tempo para finalizar a leitura.
        while time.time() < end:                            # Recebe blocos enquanto durar a captura.
            n = min(dev.getQueueStatus(), 65536)                 # Consulta quantos bytes estao disponiveis.
            if n > 0:
                dest.write(dev.read(n))                          # Grava os bytes sem interpretar pacotes TS.
            else:
                time.sleep(0.001)                                # Aguarda dados sem ocupar toda a CPU.
finally:
    try:
        dev.setBitMode(0, 0)                                     # Desativa o modo FIFO ao encerrar.
    finally:
        dev.close()                                              # Libera o canal USB mesmo em caso de erro.
size = out.stat().st_size                                        # Consulta o tamanho efetivamente gravado.
if not size:
    raise SystemExit("Arquivo vazio. Verificar a FPGA e o canal USB.")
print(f"{size} bytes gravados em {out.resolve()}")
