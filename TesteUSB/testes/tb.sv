`timescale 1ns/1ps
module tb;
    reg clk=0, ocupado=0;
    always #8.333 clk = ~clk;
    wire [7:0] dado;
    wire wr;
    parameter DIV=4;
    gerador #(.DIV(DIV)) dut(clk,ocupado,dado,wr);
    integer ciclos=0, bytes_ok=0;
    reg [7:0] esperado;
    always @(posedge clk) begin
        ciclos = ciclos + 1;
        if (!wr && !ocupado) begin
            esperado = (bytes_ok / 4) >> (8*(bytes_ok % 4));
            if (dado !== esperado) $fatal(1,"Erro no byte %0d",bytes_ok);
            bytes_ok = bytes_ok + 1;
        end
    end
    initial begin
        repeat(120000) begin
            @(negedge clk);
            // Simula pequenas pausas e depois deixa a fila esvaziar.
            ocupado = ciclos < 110000 && ciclos % 137 < 17;
        end
        if (bytes_ok != (ciclos-3)/DIV) $fatal(1,"Taxa incorreta");
        $display("DIV=%0d OK: %0d bytes", DIV,bytes_ok);
        $finish;
    end
endmodule
