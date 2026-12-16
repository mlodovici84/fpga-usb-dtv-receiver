"""Teste de bancada. Exemplo: python validar.py 4"""
import argparse
import json
import time
from datetime import datetime
from pathlib import Path

import ftd2xx
from ftd2xx import defines as d
import numpy as np

BLOCO = 65536
SERIAL = "FT2232HLA"
# Cada numero ocupa 4 bytes. O NumPy confere milhares deles de uma vez.
INDICES = np.arange(BLOCO // 4, dtype=np.uint32)


def sincronizar(dados):
    # Podemos abrir o USB no meio de um numero. Testamos as 4 posicoes.
    for inicio in range(4):
        amostra = np.frombuffer(dados, "<u4", count=32, offset=inicio)
        if np.all(amostra[1:] == amostra[:-1] + np.uint32(1)):
            return inicio, int(amostra[0])
    raise ValueError("Sem sequencia reconhecivel. Confira a imagem na SRAM.")


def conferir(dados, primeiro, posicao):
    # <u4 significa inteiro sem sinal, 4 bytes, byte baixo primeiro.
    recebido = np.frombuffer(dados, "<u4")
    esperado = INDICES[:len(recebido)] + np.uint32(primeiro)
    if not np.array_equal(recebido, esperado):
        i = int(np.argmax(recebido != esperado))
        raise ValueError(f"Palavra {posicao+i} (base zero): esperado {esperado[i]}, recebido {recebido[i]}")
    return (primeiro + len(recebido)) % (2**32)


def ler(usb, tamanho=BLOCO):
    dados = usb.read(tamanho)
    if len(dados) != tamanho:
        raise TimeoutError(f"Leitura incompleta: {len(dados)} de {tamanho} bytes")
    return dados


def medir(usb, taxa, r):
    # Mesma configuracao de FIFO sincrona da Captura V54.
    usb.resetDevice()
    usb.setUSBParameters(BLOCO, BLOCO)
    usb.setLatencyTimer(2)
    usb.setFlowControl(d.FLOW_RTS_CTS, 0, 0)
    usb.setTimeouts(1000, 1000)
    usb.setBitMode(0, 0)
    time.sleep(0.05)
    usb.setBitMode(255, 0x40)
    time.sleep(0.02)
    usb.purge(d.PURGE_RX | d.PURGE_TX)

    # Descartamos o aquecimento e terminamos exatamente numa fronteira.
    for _ in range(8):
        ler(usb)
    inicio, valor = sincronizar(ler(usb))
    if inicio:
        ler(usb, inicio)
    proximo = (valor + BLOCO // 4) % (2**32)
    r["primeiro"] = proximo
    total = 0
    segundos = 0
    aviso = 10
    t0 = time.perf_counter()
    while segundos < 61 or total < taxa * 1_000_000 * 60:
        dados = ler(usb)
        proximo = conferir(dados, proximo, total // 4)
        total += len(dados)
        segundos = time.perf_counter() - t0
        media = total / segundos / 1_000_000
        r.update(bytes_validados=total, segundos=segundos, media_MB_s=media,
                 ultimo=(proximo-1) % (2**32))
        if segundos >= aviso:
            print(f"{segundos:.1f} s | {media:.4f} MB/s | {total} bytes conferidos", flush=True)
            aviso += 10
        if segundos > 70:
            raise TimeoutError("Volume insuficiente ou interrupcao do fluxo.")
    r["sequencia_ok"] = True
    r["taxa_ok"] = abs(media / taxa - 1) <= 0.01
    r["aprovado"] = r["taxa_ok"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("taxa", type=int, choices=[4, 15], help="MB/s da imagem carregada")
    taxa = parser.parse_args().taxa
    agora = datetime.now().astimezone()
    pasta = Path(__file__).resolve().parent / "resultados"
    pasta.mkdir(exist_ok=True)
    arquivo = pasta / f"USB{taxa}_{agora:%Y%m%d_%H%M%S_%f}.json"
    r = dict(data=agora.isoformat(), serial=SERIAL, alvo_MB_s=taxa, aprovado=False)
    try:
        usb = ftd2xx.openEx(SERIAL.encode(), d.OPEN_BY_SERIAL_NUMBER)
        try:
            medir(usb, taxa, r)
        finally:
            try:
                usb.setBitMode(0, 0)
            finally:
                usb.close()
    except Exception as erro:
        r.update(aprovado=False, erro=f"{type(erro).__name__}: {erro}")
    texto = json.dumps(r, indent=2)
    arquivo.write_text(texto, encoding="utf-8")
    print(texto)
    raise SystemExit(0 if r["aprovado"] else 1)


if __name__ == "__main__":
    main()
