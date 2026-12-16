module top(input wire ft_clk, ft_txe_n, output wire [7:0] ft_data, output wire ft_wr_n);
    gerador #(.DIV(15)) teste(ft_clk, ft_txe_n, ft_data, ft_wr_n);
endmodule
