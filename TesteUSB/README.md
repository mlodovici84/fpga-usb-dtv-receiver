# FPGA-to-PC USB interface test

The Tang Nano 9K generates a known sequence of 32-bit integers and sends it through FT2232HL channel A. The PC checks each received word in order. This isolates the USB transfer path from the tuner and demodulator.

## Bench results

**All three reference runs passed at the nominal rates of 4 MB/s and 15 MB/s.** The PC checked 2,067,464,192 bytes across these runs and detected no sequence mismatches.

The table reproduces the three runs selected in the original bench README for December 14, 2026. It is a selection, not a complete log of every attempt. Each start time links to the original JSON record. Rates use decimal MB/s (1 MB = 1,000,000 bytes).

| Start (UTC−03) | Target (MB/s) | Time (s) | Bytes checked | Mean (MB/s) | Deviation | Sequence mismatches |
|---|---:|---:|---:|---:|---:|---:|
| [20:04:08](resultados/USB4_20261214_200408_566243.json) | 4 | 61.003 | 243,990,528 | 3.99966 | −0.009% | 0 |
| [20:05:24](resultados/USB15_20261214_200524_746862.json) | 15 | 61.004 | 912,457,728 | 14.95724 | −0.285% | 0 |
| [20:06:41](resultados/USB15_20261214_200641_198360.json) | 15 | 61.004 | 911,015,936 | 14.93381 | −0.441% | 0 |

The [validator](validar.py) requires at least 61 seconds of measurement, at least 60 seconds’ worth of bytes at the target rate, a mean within ±1% of that rate, and an uninterrupted sequence. It stops on the first mismatch or incomplete read and rejects a run that exceeds 70 seconds. The measured time includes reading and checking the stream on the PC.

## How the test works

```text
Tang Nano 9K                  FT2232HL                PC
32-bit counter → FT245 bus → channel A → USB → D2XX → Python / NumPy
```

The [Verilog generator](src/gerador.v) sends the least significant byte first. For example, the words 255 and 256 appear as `FF 00 00 00 | 00 01 00 00`. Checking complete words allows the validator to detect a skip of 256 bytes, which would go unnoticed with a repeating 8-bit counter.

| Target | FPGA project | Divider at 60 MHz | Byte request interval |
|---|---|---:|---:|
| 4 MB/s (32 Mbit/s) | [USB4.gprj](USB4.gprj) · [top4.v](src/top4.v) | 15 | 250 ns |
| 15 MB/s (120 Mbit/s) | [USB15.gprj](USB15.gprj) · [top15.v](src/top15.v) | 4 | 66.67 ns |

The generator counts pending byte requests. If TXE# goes high, it waits for the FT2232HL and can catch up in bursts. The counter saturates at 16,383 pending requests. A prolonged stall can reduce throughput without breaking the number sequence. This is why the validator checks rate and sequence separately.

The PC discards eight 65,536-byte warm-up blocks and uses a ninth block to find the word boundary. It checks every subsequent 65,536-byte block against the expected sequence without realigning. The PC discards payload data after verification and saves a JSON summary in [resultados/](resultados/).

**Scope.** The test establishes FPGA-to-PC performance for the selected runs. It does not exercise the reverse direction, tuner sampling, the receiver's 16 KiB FIFO, transport packet decoding or continuous disk recording.

## Reproduce the measurements

Use a Tang Nano 9K (GW1NR-LV9QN88PC6/I5) and FT2232HL channel A configured for synchronous FIFO operation. Check the [pin assignments](src/pins.cst) and [timing constraints](src/usb.sdc). The FT2232HL supplies the 60 MHz clock. No tuner or serial port is required.

1. Install [GOWIN EDA V1.9.11.03 Education for Windows x64](https://www.gowinsemi.com/en/document/main/database/1865/), the [FTDI D2XX driver](https://ftdichip.com/drivers/d2xx-drivers/) and [Python 3.13](https://www.python.org/downloads/release/python-31314/). Close other applications using channel A. The bench device identifier in `validar.py` is `FT2232HLA`. If your device differs, set `SERIAL` to its channel A identifier in your local copy.
2. From the repository root, install the [pinned dependencies](requirements.txt) and run the offline verifier.

   ```powershell
   cd TesteUSB
   python -m pip install -r requirements.txt
   python testes/verificador.py
   ```

3. Open the desired project in GOWIN EDA, select `top`, run **Synthesize** and **Place & Route**, and check the timing report. To inspect the logic, select **Tools → Schematic Viewer → RTL Design Viewer**. Alternatively, build both projects from this directory with `gw_sh` on PATH.

   ```powershell
   gw_sh build4.tcl
   gw_sh build15.tcl
   ```

4. In GOWIN Programmer select **SRAM Program**. Load the image shown below before running its matching command. Each SRAM load temporarily replaces the running design. The FPGA image sets the rate. The Python argument only selects the expected rate.

   | Load into SRAM | Run in PowerShell |
   |---|---|
   | `impl/pnr/USB4.fs` | `python validar.py 4` |
   | `impl/pnr/USB15.fs` | `python validar.py 15` |

5. Check `sequencia_ok`, `taxa_ok` and `aprovado` in each new JSON file. All three must be true for a pass. Recalculate the mean as `bytes_validados / segundos / 1_000_000`. Reload the receiver image before resuming tuner acquisition.

## Optional RTL simulation

The [testbench](testes/tb.sv) inserts TXE# stalls and checks the accepted bytes and final count. Run these commands from `TesteUSB` with [Icarus Verilog 13.0](https://github.com/steveicarus/iverilog/releases/tag/v13_0) on PATH. The divider is the number of clock cycles per request.

```powershell
iverilog -g2012 -s tb -Ptb.DIV=15 -o usb4.vvp src/gerador.v testes/tb.sv
if ($LASTEXITCODE -eq 0) { vvp usb4.vvp }
iverilog -g2012 -s tb -Ptb.DIV=4 -o usb15.vvp src/gerador.v testes/tb.sv
if ($LASTEXITCODE -eq 0) { vvp usb15.vvp }
```

The [offline Python verifier](testes/verificador.py) checks word alignment, counter wraparound, a 256-byte deletion, a repeated word and a single-bit error. Neither offline check measures physical USB throughput.
