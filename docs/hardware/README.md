# Receiver hardware

These connections document the V54 prototype. The 560 Ω resistors are an experimental configuration under review. V56 R2 uses only the tuner clock, eight tuner data lines and the FT245 interface. See the [V56 pin constraints](../../FPGA/CapturaV56_RAW_MVP_R2/src/pins.cst).

[Project overview](../../README.md) · [Pinout diagram](tang-nano-9k.svg)

## Connected receiver

![Powered receiver with the Tang Nano 9K, USB interface board and serial adapter](receiver-assembly.jpg)

The USB interface is installed on the carrier. The illuminated LEDs are on the Tang Nano 9K. 

## Test bench

![Indoor antenna above the laptop, with the receiver on the right and a USB hub on the left](test-bench.jpg)

The antenna feeds the tuner / demodulator at the right of the laptop. The PC records the transport stream over USB and can read FIFO telemetry through a separate serial connection.

## Wiring table

Pin numbers refer to the GW1NR-9C package. Directions are relative to the FPGA. The # suffix marks active-low signals. All modules share ground.

| Signal | FPGA pin | Direction | Other endpoint | Resistor |
| --- | ---: | --- | --- | --- |
| `tuner_ts_data[0]` | 70 | In | Tuner / Demodulator TS0 | RB1 · 560 Ω to ground |
| `tuner_ts_data[1]` | 71 | In | Tuner / Demodulator TS1 | RB2 · 560 Ω to ground |
| `tuner_ts_data[2]` | 72 | In | Tuner / Demodulator TS2 | RB3 · 560 Ω to ground |
| `tuner_ts_data[3]` | 73 | In | Tuner / Demodulator TS3 | RB4 · 560 Ω to ground |
| `tuner_ts_data[4]` | 74 | In | Tuner / Demodulator TS4 | RB5 · 560 Ω to ground |
| `tuner_ts_data[5]` | 75 | In | Tuner / Demodulator TS5 | RB6 · 560 Ω to ground |
| `tuner_ts_data[6]` | 76 | In | Tuner / Demodulator TS6 | RB7 · 560 Ω to ground |
| `tuner_ts_data[7]` | 77 | In | Tuner / Demodulator TS7 | RB8 · 560 Ω to ground |
| `tuner_ts_clk` | 63 | In | Tuner / Demodulator CLK | RB9 · 560 Ω to ground |
| `tuner_ts_valid` | 48 | In | Tuner / Demodulator VAL | RB10 · 560 Ω to ground |
| `tuner_ts_sync` | 49 | In | Tuner / Demodulator SYN | RB11 · 560 Ω to ground |
| `ft_data[0]` | 38 | Out | FT2232HL ADBUS0 | RA1 · 33 Ω in series |
| `ft_data[1]` | 37 | Out | FT2232HL ADBUS1 | RA2 · 33 Ω in series |
| `ft_data[2]` | 36 | Out | FT2232HL ADBUS2 | RA3 · 33 Ω in series |
| `ft_data[3]` | 39 | Out | FT2232HL ADBUS3 | RA4 · 33 Ω in series |
| `ft_data[4]` | 25 | Out | FT2232HL ADBUS4 | RA5 · 33 Ω in series |
| `ft_data[5]` | 26 | Out | FT2232HL ADBUS5 | RA6 · 33 Ω in series |
| `ft_data[6]` | 27 | Out | FT2232HL ADBUS6 | RA7 · 33 Ω in series |
| `ft_data[7]` | 28 | Out | FT2232HL ADBUS7 | RA8 · 33 Ω in series |
| `ft_clk` | 35 | In | FT2232HL ACBUS5 / CLKOUT | RA9 · 33 Ω in series |
| `ft_txe_n` | 29 | In | FT2232HL ACBUS1 / TXE# | RA10 · 33 Ω in series |
| `ft_wr_n` | 40 | Out | FT2232HL ACBUS3 / WR# | RA11 · 33 Ω in series |
| `uart_tx` | 41 | Out | FT232 RXD, 115200 baud, 8N1 | Direct |

The on-board 27 MHz oscillator connects to pin 52. LEDs 0–5 connect to pins 10, 11, 13, 14, 15 and 16 respectively. They use LVCMOS18 and are active low.

The [project pinout](tang-nano-9k.svg) follows the [Sipeed header layout](https://wiki.sipeed.com/hardware/zh/tang/Tang-Nano-9K/assets/clip_image010.webp) and the [V54 pin constraints](../../FPGA/CapturaV54_RAW/src/pins.cst).
