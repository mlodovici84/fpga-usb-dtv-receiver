`timescale 1ns/1ps
`default_nettype none
// FIFO de 16 KiB. A escrita e a leitura usam o mesmo clock de 60 MHz.
module fifo_sync #(parameter AW = 14) (
    input  wire ft_clk,                   // Controla a RAM e os dois ponteiros.
    input  wire pending,                  // Indica um byte pronto para escrita.
    input  wire [7:0] pending_data,       // Recebe o byte selecionado pelo amostrador.
    input  wire pop,                      // Confirma que o FT2232H aceitou o byte.
    output reg [7:0] ram_q,               // Registra o resultado da leitura sincrona.
    output wire empty                     // Bloqueia o envio quando a FIFO esta vazia.
);
    (* syn_ramstyle="block_ram" *) reg [7:0] mem [0:(1<<AW)-1]; // Reserva 16.384 bytes com AW=14.
    reg [AW:0] wbin=0, rbin=0;            // Usa o bit superior para contar a volta na RAM.
    wire full;                            // Impede que a escrita sobrescreva bytes pendentes.
    assign full = wbin == {~rbin[AW],rbin[AW-1:0]}; // Detecta enderecos iguais com bits de volta opostos.
    assign empty = wbin == rbin;          // Detecta ponteiros identicos, incluindo o bit de volta.

    always @(posedge ft_clk) begin        // Executa a escrita e a leitura no mesmo clock.
        if (pending && !full) begin       // Descarta o novo byte se a fila ja estiver cheia.
            mem[wbin[AW-1:0]] <= pending_data; // Grava o byte no endereco atual.
            wbin <= wbin + 1'b1;          // Avanca a escrita e contabiliza a volta na RAM.
        end
        ram_q <= mem[rbin[AW-1:0]];       // Le a posicao atual para o transmissor.
        if (pop) rbin <= rbin + 1'b1;     // Avanca a leitura somente no aceite.
    end
endmodule
`default_nettype wire
