"""Provas simples do verificador, sem placa conectada."""
import sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validar import conferir, sincronizar

dados = np.arange(1000, 2000, dtype="<u4").tobytes()
for n in range(4):
    assert sincronizar(bytes(n) + dados) == (n, 1000)
assert conferir(dados, 1000, 0) == 2000
assert conferir(bytes.fromhex("ffffffff 00000000"), 0xffffffff, 0) == 1

# Removemos 256 bytes, repetimos uma palavra ou alteramos um bit.
for erro in (dados[:400]+dados[656:], dados[:400]+dados[396:],
             dados[:400]+bytes([dados[400]^1])+dados[401:]):
    try:
        conferir(erro, 1000, 0)
    except ValueError as e:
        assert "Palavra 100 " in str(e)
    else:
        raise AssertionError("Erro passou despercebido")
print("OK: alinhamento, volta do contador, perda, repeticao e bit alterado")
