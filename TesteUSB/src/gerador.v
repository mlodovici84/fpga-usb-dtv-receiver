`timescale 1ns/1ps
// Em vez de ler o tuner, vamos inventar os dados aqui mesmo.
module gerador #(parameter DIV = 15) (
    input wire ft_clk, ft_txe_n,
    output reg [7:0] ft_data = 0,
    output reg ft_wr_n = 1
);
    // O FT2232HL fornece 60 MHz. A cada DIV pulsos vence um byte.
    // 60/15 = 4 MB/s e 60/4 = 15 MB/s.
    reg [3:0] tempo = 0;
    wire novo = (tempo == DIV-1);


    // Como sabemos calcular o proximo byte, basta contar quantos faltam.
    // Se o USB pausar, recuperamos o atraso quando ele voltar.
    // O limite evita acumular trabalho infinito com o PC parado.
    localparam PREPARAR=0, PEDIR=1, ESPERAR=2;
    reg [1:0] estado = PREPARAR;
    wire aceito = (estado == ESPERAR) && !ft_txe_n;
    reg [13:0] fila = 0;
    always @(posedge ft_clk) begin
        if (novo) tempo <= 0;
        else tempo <= tempo + 1'b1;
        if (novo && !aceito && fila != 16383) fila <= fila + 1'b1;
        if (!novo && aceito) fila <= fila - 1'b1;
    end

    // Mandamos cada numero em quatro partes, do byte baixo ao alto.
    // Exemplo: 0x12345678 chega ao PC como 78 56 34 12.
    reg [31:0] numero = 0;
    reg [1:0] parte = 0;
    // Adiantamos o contador ao preparar o ultimo byte, que fica registrado.
    always @(posedge ft_clk) begin
        case (estado)
            PREPARAR: if (fila != 0) begin
                case (parte)
                    0: ft_data <= numero[7:0];
                    1: ft_data <= numero[15:8];
                    2: ft_data <= numero[23:16];
                    3: ft_data <= numero[31:24];
                endcase
                if (parte == 3) numero <= numero + 1'b1;
                estado <= PEDIR;
            end
            PEDIR: if (!ft_txe_n) begin
                ft_wr_n <= 0;
                estado <= ESPERAR;
            end
            // Se TXE# subir, mantemos o dado e o pedido ate o aceite.
            ESPERAR: if (aceito) begin
                ft_wr_n <= 1;
                parte <= parte + 1'b1;

                estado <= PREPARAR;
            end
            default: begin estado <= PREPARAR; ft_wr_n <= 1; end
        endcase
    end
endmodule

