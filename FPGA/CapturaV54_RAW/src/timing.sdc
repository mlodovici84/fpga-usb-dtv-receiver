create_clock -name usb -period 16.667 [get_ports {ft_clk}]
create_clock -name diag -period 37.037 [get_ports {clk_27m}]
set_input_delay -clock usb -min 0 [get_ports {ft_txe_n}]
set_input_delay -clock usb -max 8.15 [get_ports {ft_txe_n}]
set_output_delay -clock usb -max 9 [get_ports {ft_data[*] ft_wr_n}]
set_output_delay -clock usb -min -1 [get_ports {ft_data[*] ft_wr_n}]
# Entradas assincronas. Limite do percurso fisico ate o primeiro registro.
set_max_delay 8 -from [get_ports {tuner_ts_clk tuner_ts_data[*] tuner_ts_valid tuner_ts_sync}] -to [get_clocks {usb}]
set_max_delay 15 -from [get_clocks {usb}] -to [get_clocks {diag}]
set_min_delay 0 -from [get_clocks {usb}] -to [get_clocks {diag}]
set_max_delay 15 -from [get_clocks {diag}] -to [get_clocks {usb}]
set_min_delay 0 -from [get_clocks {diag}] -to [get_clocks {usb}]

# Clock separado de observacao. Confirmar objeto e frequencia no Timing Report.
create_generated_clock -name la108 -source [get_ports {clk_27m}] -multiply_by 4 [get_pins {la_pll/CLKOUT}]
# Caminhos assincronos da sonda: limite fisico, nao garantia de setup/hold.
set_max_delay 8 -from [get_ports {tuner_ts_clk tuner_ts_data[*] tuner_ts_valid tuner_ts_sync}] -to [get_clocks {la108}]
set_max_delay 8 -from [get_clocks {usb}] -to [get_clocks {la108}]
set_min_delay 0 -from [get_clocks {usb}] -to [get_clocks {la108}]
