create_clock -name usb -period 16.667 [get_ports {ft_clk}]
set_input_delay -clock usb -min 0 [get_ports {ft_txe_n}]
set_input_delay -clock usb -max 8.15 [get_ports {ft_txe_n}]
set_output_delay -clock usb -max 9 [get_ports {ft_data[*] ft_wr_n}]
set_output_delay -clock usb -min -1 [get_ports {ft_data[*] ft_wr_n}]
# Restringe o percurso fisico ate a primeira amostra, como na V54.
# O deslocamento de um ciclo e definido em ts_sampler.v.
set_max_delay 8 -from [get_ports {tuner_ts_clk tuner_ts_data[*]}] -to [get_clocks {usb}]
