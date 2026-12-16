# CapturaV56_RAW_MVP_R2

Open `CapturaV56_RAW_MVP_R2.gprj` in GOWIN EDA. The top-level module is `top`. To rebuild the project, run `gw_sh build.tcl` from the project directory. After compilation, use the bitstream located at `impl/pnr/CapturaV56_RAW_MVP_R2.fs` to program the FPGA SRAM. Refer to the [reproduction guide](../../README.md#v56-build-and-verification) and the [RTL diagram](rtl-top.pdf).

## When is the byte written?

All sequential processes operate at 60 MHz using `ft_clk`. The tuner clock (`TS_CLK`) is treated as an asynchronous data input. The circuit maintains the same sampling point as V54, while omitting the VALID and SYNC signals, LEDs, and telemetry.

| Rising edge of ft_clk | Operation |
|---|---|
| N | `sample_a` samples the tuner clock (`TS_CLK`) at a high logic level following a previous low-level sample. |
| N+1 | `sample_a` captures the selected data byte. `sample_b` receives the high level of `TS_CLK` observed at N. |
| N+2 | `sample_b` receives the byte sampled at N+1. `clock_c` transitions to high, `clock_d` remains low, and `tuner_clock_edge` is asserted. |
| N+3 | `pending` and `pending_data` register the write request and the byte sampled at N+1, respectively. |
| N+4 | The FIFO stores the corresponding byte if sufficient space is available. |

The selected data byte is sampled one clock period (16.67 ns) after the first observation of a low-to-high transition of `TS_CLK`. Since the two clocks are asynchronous, their relative phase varies. Under ideal conditions, the time interval between the physical rising edge of `TS_CLK` and the selected data sample ranges from approximately 16.67 ns to 33.33 ns.

## Timing Constraints and Limitations

The `src/raw.sdc` file retains the timing constraints for the FT245 interface. The `set_output_delay` constraint specifies the output timing requirements for `ft_data` and `ft_wr_n`. The `set_max_delay` constraint of 8 ns limits the propagation delay from the tuner inputs to the first-stage registers, as implemented in V54. The selection of the sampling point at N+1 is implemented in `ts_sampler.v`.

The synchronous FIFO has a storage capacity of 16,384 bytes (16 KiB). If the FIFO is full at the beginning of a clock cycle, the incoming byte is discarded, even when a simultaneous read operation occurs. The transmitter supports a maximum throughput of one byte every four clock cycles, corresponding to 15 MB/s under uninterrupted operation. No overflow counter is implemented.

The project was compiled using GOWIN EDA V1.9.11.03 Education, resulting in a resource utilization of 65 logic elements, 70 registers, and 8 BSRAM blocks. The GOWIN timing analysis report indicates a maximum operating frequency (Fmax) of 64.623 MHz, with no setup or hold violations under the specified timing constraints.

## Experimental Setup and Testing

After programming the FPGA SRAM with the `.fs` bitstream, run `pc/Capturar.bat` to perform a ten-second acquisition.

To specify a different acquisition duration, execute the following command from the `pc` directory, ensuring that the `ftd2xx` Python package and the FTDI D2XX driver are installed.

## Bench test

After loading the .fs file into SRAM, run pc/Capturar.bat for a ten-second capture. To specify a different duration, run `python captura.py --seconds 30 --serial FT2232HLA` from the `pc` folder (ensuring that `ftd2xx` and the D2XX driver are installed). The output will be a .bin file.
