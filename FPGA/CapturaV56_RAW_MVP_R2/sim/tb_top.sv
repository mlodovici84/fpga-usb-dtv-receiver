`timescale 1ns/1ps
// Verifica a escolha de N+1 e a ordem dos bytes sob bloqueio do FT245.
module tb_top;
    reg ft_clk=0, ts_clk=0, txe_n=1; // Inicia com o receptor USB ocupado.
    reg [7:0] data=0;                // Aplica dados com valores diferentes em N e N+1.
    wire [7:0] usb;                  // Observa o byte na interface FT245.
    wire wr_n;                       // Identifica o pedido de escrita ativo em zero.
    integer received=0;              // Conta apenas transferencias aceitas.

    top dut(.ft_clk(ft_clk), .tuner_ts_clk(ts_clk), .tuner_ts_data(data),
            .ft_txe_n(txe_n), .ft_data(usb), .ft_wr_n(wr_n));
    always #8.333 ft_clk = ~ft_clk;  // Aproxima o clock de 60 MHz.

    task send_byte(input [7:0] value);
        begin
            @(negedge ft_clk); ts_clk=1; data=~value; // Oferece um valor diferente em N.
            @(negedge ft_clk); data=value;            // Coloca o byte esperado em N+1.
            @(negedge ft_clk); data=8'hee;            // Troca os dados depois da amostra.
            @(negedge ft_clk); ts_clk=0;              // Prepara a proxima subida.
            repeat(3) @(negedge ft_clk);              // Permite observar o nivel baixo.
        end
    endtask

    always @(posedge ft_clk) begin
        if (!wr_n && !txe_n) begin                    // Verifica cada aceite no barramento.
            if (received >= 4 || usb !== (8'h47 + received))
                $fatal(1, "Byte %0d invalido: %h", received, usb);
            received = received + 1;                  // Avanca a sequencia esperada.
        end
    end

    initial begin
        repeat(5) @(negedge ft_clk);                  // Estabiliza a entrada.
        send_byte(8'h47); send_byte(8'h48);           // Enfileira quatro bytes com TXE# alto.
        send_byte(8'h49); send_byte(8'h4a);
        repeat(5) @(negedge ft_clk);
        if (wr_n !== 1'b1) $fatal(1, "Escrita prematura");
        txe_n=0;                                      // Libera o primeiro pedido.
        wait(wr_n === 1'b0);
        @(negedge ft_clk); txe_n=1;                   // Suspende o aceite durante SEND.
        repeat(3) begin
            @(negedge ft_clk);
            if (wr_n !== 0 || usb !== 8'h47) $fatal(1, "Dados instaveis");
        end
        txe_n=0;                                      // Libera a transmissao dos quatro bytes.
        repeat(40) @(negedge ft_clk);
        if (received != 4 || wr_n !== 1 || dut.empty !== 1)
            $fatal(1, "Falha ao esvaziar a FIFO");
        $display("PASS: 47 48 49 4A");                // Confirma o resultado esperado.
        $finish;
    end
    initial #5000 $fatal(1, "Tempo esgotado");        // Impede espera indefinida.
endmodule
