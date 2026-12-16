`default_nettype none
// MVP: amostra o tuner a 60 MHz e envia pelo FT2232H.
module top (
    input  wire tuner_ts_clk,          // Recebe o clock do tuner no pino 63.
    input  wire [7:0] tuner_ts_data,   // Recebe os oito bits do byte RAW.
    input  wire ft_clk,                // Controla a captura, a FIFO e a saida USB a 60 MHz.
    input  wire ft_txe_n,              // Indica espaco no FT2232H quando baixo.
    output wire [7:0] ft_data,         // Entrega o byte ao FT2232H.
    output wire ft_wr_n                // Ativa a escrita em nivel baixo.
);
    wire [7:0] ram_q;                  // Le o primeiro byte disponivel na fila.
    wire empty;                        // Bloqueia o envio quando a fila esta vazia.
    wire pop;                          // Retira o byte somente depois do aceite.

    wire pending;                      // Indica que ha uma amostra selecionada.
    wire [7:0] pending_data;           // Conduz o byte selecionado ate a FIFO.

    ts_sampler captura (
        .ft_clk(ft_clk),               // Amostra o tuner a 60 MHz.
        .tuner_ts_clk(tuner_ts_clk),   // Detecta a subida sem gerar um segundo clock.
        .tuner_ts_data(tuner_ts_data), // Recebe os oito bits de dados.
        .pending(pending),             // Gera um pedido por subida detectada.
        .pending_data(pending_data)    // Seleciona a amostra de um ciclo depois.
    );

    fifo_sync filas (
        .ft_clk(ft_clk),               // Sincroniza escrita e leitura a 60 MHz.
        .pending(pending),             // Recebe o pedido de escrita.
        .pending_data(pending_data),   // Armazena o byte correspondente.
        .pop(pop),                     // Recebe a confirmacao de envio.
        .ram_q(ram_q),                 // Entrega o byte lido ao transmissor.
        .empty(empty)                  // Indica fila vazia.
    );

    ft245_tx envio (
        .ft_clk(ft_clk),               // Sincroniza a transferencia USB.
        .ft_txe_n(ft_txe_n),           // Aguarda a disponibilidade do FT2232H.
        .empty(empty),                 // Impede a leitura sem dados.
        .ram_q(ram_q),                 // Recebe o byte da memoria.
        .pop(pop),                     // Confirma o consumo do byte.
        .ft_data(ft_data),             // Mantem os dados estaveis ate o aceite.
        .ft_wr_n(ft_wr_n)              // Controla a escrita no FT2232H.
    );
endmodule
`default_nettype wire
