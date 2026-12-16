`timescale 1ns/1ps
`default_nettype none
// Mantem DATA e WR# durante espera. Avanca a FIFO somente no aceite.
module ft245_tx (
    input wire ft_clk,                     // Controla o envio ao FT2232H a 60 MHz.
    input wire ft_txe_n,                   // Indica em nivel baixo que o FT2232H pode receber dados.
    input wire empty,                      // Indica que a FIFO nao tem bytes disponiveis.
    input wire [7:0] ram_q,                // Fornece o resultado da leitura sincrona da RAM.
    output wire pop,                       // Autoriza o avanco da leitura quando o FT2232H aceita o byte.
    output reg [7:0] ft_data=0,            // Apresenta o byte ao FT2232H.
    output reg ft_wr_n=1                   // Solicita a escrita no FT2232H em nivel baixo.
);
    localparam LOAD=0, PREPARE=1, ARM=2, SEND=3; // Define as quatro etapas de envio de um byte.
    reg [1:0] state=LOAD;                  // Inicia a maquina aguardando dados.
    assign pop = (state == SEND) && !ft_txe_n; // Retira o byte apenas na borda de aceite em SEND.
    always @(posedge ft_clk) begin         // Atualiza o controle na borda de subida do clock FT245.
        case (state)                       // Seleciona a acao de acordo com o estado atual.
            LOAD: if (!empty) state <= PREPARE; // Aguarda um byte e a leitura sincrona da RAM.
            PREPARE: begin                 // Prepara o barramento antes de ativar WR#.
                ft_data <= ram_q;          // Copia o resultado da leitura para os pinos de dados.
                state <= ARM;              // Passa a aguardar espaco no FT2232H.
            end
            ARM: if (!ft_txe_n) begin      // Verifica a disponibilidade indicada por TXE# baixo.
                ft_wr_n <= 0;              // Ativa a escrita apos estabilizar os dados.
                state <= SEND;             // Mantem a escrita ativa ate o aceite.
            end
            SEND: if (!ft_txe_n) begin     // Conserva DATA e WR# se TXE# voltar ao nivel alto.
                ft_wr_n <= 1;              // Desativa a escrita depois da transferencia.
                state <= LOAD;             // Retorna a espera do proximo byte.
            end
            default: begin state <= LOAD; ft_wr_n <= 1; end // Recupera o estado inicial com a escrita desativada.
        endcase
    end
endmodule
`default_nettype wire
