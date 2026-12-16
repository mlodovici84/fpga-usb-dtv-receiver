`timescale 1ns/1ps
`default_nettype none
// Seleciona o byte amostrado um ciclo depois da primeira observacao de TS_CLK alto.
module ts_sampler (
    input  wire ft_clk,                   // Define a referencia de 60 MHz.
    input  wire tuner_ts_clk,             // Recebe TS_CLK como entrada de dados.
    input  wire [7:0] tuner_ts_data,      // Recebe o barramento RAW do tuner.
    output reg pending=0,                 // Solicita uma escrita por subida detectada.
    output reg [7:0] pending_data=0        // Mantem o byte alinhado ao pedido.
);
    (* syn_preserve=1 *) reg [8:0] sample_a=0, sample_b=0; // Registra clock e dados em paralelo.
    (* syn_preserve=1 *) reg clock_c=0, clock_d=0;        // Atrasa somente a referencia da borda.
    wire tuner_clock_edge = clock_c && !clock_d;          // Identifica a transicao de zero para um.

    always @(posedge ft_clk) begin        // Usa exclusivamente o clock do FT245.
        sample_a <= {tuner_ts_clk, tuner_ts_data}; // Captura os nove sinais a cada ciclo.
        sample_b <= sample_a;             // Transfere a amostra ao segundo estagio.
        clock_c <= sample_b[8];           // Atrasa TS_CLK em um ciclo em relacao aos dados de B.
        clock_d <= clock_c;               // Conserva o nivel anterior para comparar as amostras.
        pending <= tuner_clock_edge;      // Registra o pulso para a FIFO.
        pending_data <= sample_b[7:0];    // Registra junto o byte colhido em N+1 para a subida vista em N.
    end
endmodule
`default_nettype wire
