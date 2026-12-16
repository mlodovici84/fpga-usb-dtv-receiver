# FPGA-Based USB Digital Terrestrial Television Receiver

![FPGA](https://img.shields.io/badge/FPGA-Tang_Nano_9K-blue)
![HDL](https://img.shields.io/badge/HDL-Verilog-orange)
![Python](https://img.shields.io/badge/Python-3-blue)
![Status](https://img.shields.io/badge/Status-Experimental-yellow)

This prototype captures the parallel output of a digital TV tuner and transfers raw bytes to a PC over USB. The included Python software records the stream and checks the integrity of 204-byte transport packets (TS204). You can reproduce the sample analysis without the receiver hardware.

**Author** Marcelo Lodovici · **Advisor** Prof. Dr. Cristiano Akamine<br>
Master’s dissertation in Electrical Engineering, Mackenzie Presbyterian University, São Paulo, Brazil

[Try the sample](#try-the-sample) · [Experimental results](#experimental-results) · [System architecture](#system-architecture) · [V56 build and verification](#v56-build-and-verification) · [Live capture](#live-capture)

## Choose a starting point

| Goal | Sources | Evidence |
|---|---|---|
| Reproduce the ISDB-Tb sample analysis | [V54 FPGA](FPGA/CapturaV54_RAW/src/) and [PC analyzer](PC_Captura_USB/analise.py) | The archived capture and measurements below belong to V54. |
| Review the reduced acquisition path | [V56 R2 project](FPGA/CapturaV56_RAW_MVP_R2/) and [RTL diagram](FPGA/CapturaV56_RAW_MVP_R2/rtl-top.pdf) | This variant removes UART, LEDs, TS_VALID and TS_SYNC. It has no loss counter. |
| Verify the software without the board | [USB test](PC_Captura_USB/teste_usb.py) | Replays data with two deliberately corrupted parity bytes per 12-packet block. |

The scope is raw parallel acquisition and TS204 analysis. The sample does not establish ATSC 3.0 ALP acquisition or decoding. The electrical schematic belongs in the dissertation appendix.

## Tools and installation

| Component | Reference version and download | Use |
|---|---|---|
| GOWIN EDA, Programmer and Tcl console | [V1.9.11.03 Education, Windows x64](https://www.gowinsemi.com/en/document/main/database/1865/) | Synthesis, RTL inspection, place and route, SRAM programming |
| Python | [3.13.14](https://www.python.org/downloads/release/python-31314/) | Capture and offline analysis |
| FTDI D2XX | [Windows driver](https://ftdichip.com/drivers/d2xx-drivers/) · local ftd2xx.dll 3.2.21.1 | Live USB access. The DLL version identifies the local library, not the driver package. |
| Python packages | [ftd2xx 1.3.8](https://pypi.org/project/ftd2xx/1.3.8/), [NumPy 2.5.5](https://pypi.org/project/numpy/2.5.5/), [pySerial 3.5](https://pypi.org/project/pyserial/3.5/) | USB, packet checks and optional V54 telemetry |
| Icarus Verilog | [13.0](https://github.com/steveicarus/iverilog/releases/tag/v13_0) | Optional RTL simulation with iverilog and vvp |
| Git | [Git for Windows](https://git-scm.com/downloads/win) · local Git 2.56.0 | Clone and record the exact revision |

From PowerShell, create an isolated Python environment. Keep the same terminal open. Run each following example from the repository root unless it specifies a different folder.

```powershell
git clone https://github.com/mlodovici84/fpga-usb-dtv-receiver.git
cd fpga-usb-dtv-receiver
git rev-parse HEAD
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install numpy==2.5.5 pyserial==3.5 ftd2xx==1.3.8
python PC_Captura_USB/teste_usb.py
```

The mock USB test checks 4,896,019 bytes, compares live and offline analysis, and checks manual stop and file protection. Its 20% error rate is intentional. Only NumPy is required for the recorded analysis below.

## V56 build and verification

1. Open [CapturaV56_RAW_MVP_R2.gprj](FPGA/CapturaV56_RAW_MVP_R2/CapturaV56_RAW_MVP_R2.gprj) in GOWIN EDA. Verify device GW1NR-LV9QN88PC6/I5 and top module `top`. Check [pins.cst](FPGA/CapturaV56_RAW_MVP_R2/src/pins.cst) and [raw.sdc](FPGA/CapturaV56_RAW_MVP_R2/src/raw.sdc).
2. Run **Synthesize**. Open **Tools → Schematic Viewer → RTL Design Viewer** (GOWIN Software User Guide SUG100, Fig. 5-17). Expand `captura`, `filas` and `envio`. The [exported RTL overview](FPGA/CapturaV56_RAW_MVP_R2/rtl-top.pdf) shows the logical connections.
3. Run **Place & Route** and inspect resource and timing reports under `impl/pnr`. Alternatively run `gw_sh build.tcl` from the V56 project directory with the GOWIN bin folder on PATH. For the V54 build use `gw_sh build_raw.tcl` from `FPGA/CapturaV54_RAW`.
4. In GOWIN Programmer select the connected Tang Nano 9K, choose **SRAM Program** and load `impl/pnr/CapturaV56_RAW_MVP_R2.fs`. SRAM configuration is volatile. The FT2232HL must provide its synchronous FIFO clock during capture.

The V56 R2 build report lists 65 logic resources, 70 registers and 8 BSRAM blocks. The 60 MHz clock met the specified constraints with reported Fmax 64.623 MHz. Static timing does not establish the external data-valid window.

### Trace one byte

```mermaid
flowchart LR
    T["TS_CLK and DATA 7..0"] --> A["captura · sampler"]
    A -->|pending and pending_data| B["filas · 16 KiB FIFO"]
    B -->|ram_q and empty| C["envio · FT245"]
    C -->|pop| B
    C -->|DATA and WR#| D["FT2232HL"]
    D -->|TXE#| C
```

All three modules run on **ft_clk at 60 MHz**. TS_CLK is an asynchronous input sampled as data. The FIFO uses one clock for both ports.

* [Sampler](FPGA/CapturaV56_RAW_MVP_R2/src/ts_sampler.v) — if cycle N first observes TS_CLK high after a low, the selected byte comes from N+1. The pipeline passes it to the FIFO for writing at N+4. The 16.67 ns offset is relative to the first observation. The physical edge can occur between samples.
* [FIFO](FPGA/CapturaV56_RAW_MVP_R2/src/fifo_sync.v) — the low 14 bits address RAM. Identical pointers mean empty. Equal addresses with opposite wrap bits mean full. A write attempted while full is lost, even if a read occurs on the same edge.
* [FT245 controller](FPGA/CapturaV56_RAW_MVP_R2/src/ft245_tx.v) — LOAD waits for data, PREPARE registers the byte, ARM waits for TXE# low and SEND waits for acceptance. The four-cycle minimum gives a theoretical 15 MB/s ceiling before stalls.

### Simulate the V56 data path

Run the [self-checking testbench](FPGA/CapturaV56_RAW_MVP_R2/sim/tb_top.sv) outside the synthesis project. These commands assume Icarus is on PATH.

```powershell
Push-Location FPGA/CapturaV56_RAW_MVP_R2
iverilog -g2012 -s tb_top -o tb.vvp sim/tb_top.sv src/top.v src/ts_sampler.v src/fifo_sync.v src/ft245_tx.v
if ($LASTEXITCODE -eq 0) { vvp tb.vvp }
Pop-Location
```

Expected output is `PASS: 47 48 49 4A`. The test changes data around N+1, holds TXE# high, stalls the first transfer and checks order and final empty status. This is a test procedure, not a reported simulation result. It cannot measure metastability, analog timing margins or full-buffer behavior.

### Capture and analyze V56 data

Use a tuner already configured for parallel output. Install D2XX and use the V54 listing utility to identify FT2232HL channel A. Substitute that identifier for FT2232HLA. Use a fresh path for each acquisition.

```powershell
python PC_Captura_USB/captura.py --list
python FPGA/CapturaV56_RAW_MVP_R2/pc/captura.py --serial FT2232HLA --seconds 10 --output v56.bin
python -c "import sys; sys.path.insert(0,'PC_Captura_USB'); from analise import analisar; print(list(analisar('v56.bin'))[-1])"
```

Use the last command only for TS204 input. A nonempty file confirms receipt of bytes, not continuity. Record the commit, tuner configuration, board, clock frequency, capture time, and packet counts. Compare the same repeatable source across builds. For the 560 Ω investigation keep the tuner, probes and acquisition settings fixed and compare input levels, rise/fall times and clock-to-data timing with and without the resistors. No comparison result is claimed here.

## Try the sample

From the repository root, run the following commands with Python 3. Only NumPy is required for this example.

```powershell
cd PC_Captura_USB
python -m pip install numpy
python -c "from analise import analisar; print(list(analisar('capturas/RAW_V54_20261213_103256.bin'))[-1])"
```

The analyzer returns cumulative measurements for each block. The last record contains the totals for the file. Compare the fields below with the [recorded measurements](PC_Captura_USB/capturas/RAW_V54_20261213_103256.bin.json).

## Experimental results

The [sample capture](PC_Captura_USB/capturas/RAW_V54_20261213_103256.bin) was recorded on December 13, 2026. These measurements describe one five-second run.

| Acquisition metric | Recorded value |
| --- | ---: |
| Elapsed time | 5.0006 s |
| Bytes received over USB | 20,497,920 |
| Bytes written to disk | 20,497,920 |
| Mean throughput | 4.099 MB/s (32.79 Mbit/s) |
| Highest FIFO occupancy reported over UART | 166 bytes |
| FIFO losses reported over UART | 0 bytes |

| TS204 analysis | Python field | Reproduced value |
| --- | --- | ---: |
| Synchronized packets | `sincronizados` | 100,442 |
| Null packets (PID 0x1FFF) | `nulos` | 59,953 |
| Non-null packets checked | `total` | 40,489 |
| Packets with at least one nonzero RS syndrome | `erros` | 482 |
| Percentage of non-null packets flagged | `percentual_rs` | 1.1904% |
| Continuity counter anomalies on PID 0x0111 | `cc` | 17 |

The PC saved every byte it received, and the FIFO telemetry reported no losses. The packet checks still detected anomalies. These measurements alone cannot identify where the anomalies originated.

![Capture dashboard showing the recorded V54 run](PC_Captura_USB/capturas/RAW_V54_20261213_103256.bin.png)

## Connected receiver

![Powered receiver with the Tang Nano 9K, USB interface board and serial adapter](receiver-assembly.jpg)

The USB interface is installed on the carrier. The illuminated LEDs are on the Tang Nano 9K. 

## Test bench

![Indoor antenna above the laptop, with the receiver on the right and a USB hub on the left](test-bench.jpg)

The antenna feeds the tuner / demodulator at the right of the laptop. The PC records the transport stream over USB and can read FIFO telemetry through a separate serial connection.

## System architecture

The following diagram describes **V54**, the version that produced the archived sample. V56 R2 keeps the synchronous FIFO and removes the diagnostic branch.

```mermaid
flowchart TD
    A[Digital TV tuner] -->|8-bit parallel bus and TS clock| B[FPGA sampler]
    subgraph FPGA [Tang Nano 9K]
        B --> C[16 KiB circular FIFO]
        C --> D[FT245 write controller]
        C --> E[UART diagnostics]
    end
    D -->|Synchronous FIFO| F[FT2232HL channel A]
    F -->|USB 2.0 High-Speed| G[Python capture and analysis]
    E -->|Optional serial link| G
```

The V54 RAW design samples the tuner bus with the 60 MHz clock supplied by the FT2232HL. Each detected rising edge of the tuner clock requests one byte. The FPGA samples TSVALID and TSSYNC alongside the data but does not use them to filter the raw stream. The FIFO buffers bytes while the USB interface is busy.

On the PC, the analyzer looks for four consecutive sync bytes spaced 204 bytes apart. Each packet contains 188 transport bytes and 16 parity bytes. The software checks Reed–Solomon RS(204,188) syndromes for non-null packets without correcting the recorded data. The continuity check targets PID `0x0111`, which may differ across services.

## Live capture

These steps reproduce the **V54** configuration with optional UART diagnostics.

1. Use a Tang Nano 9K, an FT2232HL configured for FT245 synchronous FIFO operation on channel A, and a tuner with a compatible parallel output. Check the [pin assignments](FPGA/CapturaV54_RAW/src/pins.cst) against your wiring.
2. Open [CapturaRAW.gprj](FPGA/CapturaV54_RAW/CapturaRAW.gprj) in GOWIN EDA, build the project with top module `top`, and program the FPGA. The project targets the GW1NR-9C.
3. Install the FTDI D2XX driver on the Windows host. From the `PC_Captura_USB` directory, install the [Python dependencies](PC_Captura_USB/requirements.txt) and list connected interfaces.

```powershell
python -m pip install -r requirements.txt
python captura.py --list
```

For the graphical interface, run `python interface.py` or double-click `Abrir_Interface.bat`.

For a five-second command-line capture, replace `FT2232HLA` with the channel A serial number reported above. Choose a new output filename for each run.

```powershell
python captura.py --serial FT2232HLA --seconds 5 --output sample.bin --rs --cc
```

Add `--uart-port COM6` with the appropriate port to record FIFO telemetry. The flags `--rs` and `--cc` enable live packet checks. The binary file preserves the raw bytes.

## Source files

| File | Purpose |
| --- | --- |
| [top_raw.v](FPGA/CapturaV54_RAW/src/top_raw.v) | Input sampling, FIFO control and FT245 writes |
| [uart_tx.v](FPGA/CapturaV54_RAW/src/uart_tx.v) | Serial telemetry transmitter |
| [raw.sdc](FPGA/CapturaV54_RAW/src/raw.sdc) | Timing constraints for the RAW project |
| [captura.py](PC_Captura_USB/captura.py) | USB acquisition, recording and telemetry |
| [analise.py](PC_Captura_USB/analise.py) | TS204 synchronization, syndrome and continuity checks |
| [interface.py](PC_Captura_USB/interface.py) | Graphical capture and analysis interface |
