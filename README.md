# FPGA-Based USB Digital Terrestrial Television Receiver

![FPGA](https://img.shields.io/badge/FPGA-Tang_Nano_9K-blue)
![HDL](https://img.shields.io/badge/HDL-Verilog-orange)
![Python](https://img.shields.io/badge/Python-3-blue)
![Status](https://img.shields.io/badge/Status-Experimental-yellow)

This prototype captures the parallel output of a digital TV tuner and transfers raw bytes to a PC over USB. The included Python software records the stream and checks the integrity of 204-byte transport packets (TS204). You can reproduce the sample analysis without the receiver hardware.

**Author** Marcelo Lodovici · **Advisor** Prof. Dr. Cristiano Akamine<br>
Master’s dissertation in Electrical Engineering, Mackenzie Presbyterian University, São Paulo, Brazil

[Try the sample](#try-the-sample) · [Experimental results](#experimental-results) · [System architecture](#system-architecture) · [Receiver schematic](#receiver-schematic) · [Live capture](#live-capture)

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

## Receiver schematic

![Schematic](Scheme/SCH_Receiver_FPGA-USB_2026-12-13.png)

The tuner feeds eight data lines, clock, valid and sync into the Tang Nano 9K. Each input has a 560 Ω pull-down resistor (RB1–RB11). On channel A, each data and control line passes through a 33 Ω series resistor (RA1–RA11). The FT2232HL drives CLKOUT and TXE#. The FPGA drives D0–D7 and WR#.

[A4 landscape PDF](Scheme/SCH_Receiver_FPGA-USB_2026-12-13.pdf) · [EasyEDA Pro sources](Scheme/)

Open the .eprj3 file in the folder with EasyEDA Pro 4.1. 

## Live capture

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
