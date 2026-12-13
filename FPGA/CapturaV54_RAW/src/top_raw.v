`timescale 1ns/1ps  
`default_nettype none
// V54 RAW: um byte por borda detectada de TS_CLK, sem filtro de protocolo.

module top #(
parameter AW = 14               //AW=14 Quantidade de bits para endereçar a memória FIFO (2^14 = 16.384) essa FIFO possui 16 KiB.
) (
    input wire clk_27m,         // Clock de 27 MHz do oscilador da Tang Nano 9K.
    input wire tuner_ts_clk,    // Clock de transmissão dos dados do tuner.
    input wire tuner_ts_valid,  // Indicação de dado do TS válido do tuner.
    input wire tuner_ts_sync,   // Indicação de início de pacote do tuner no TS204 (ISDB-T).

    input wire [7:0] tuner_ts_data, // Barramento paralelo de 8 bits do tuner.

    input wire ft_clk,              // Clock de 60 MHz fornecido pelo FT2232HL no modo FT245 Synchronous FIFO.
    input wire ft_txe_n,            // TXE# = 0 indica que o FT2232HL está disponível para receber dados, (ativo em zero) se for =0 FPGA pode realizar a escrita.

    output reg [7:0] ft_data = 0,   // Barramento de dados de 8buts para enviar dados ao FT2232HL 
    output reg ft_wr_n = 1,         // Quando a FPGA define WR# = 0 solicita ao FT2232HL a escrita de byte em ft_data. 

    output wire uart_tx,            // Saída serial para transmissão da telemetria.
    output wire [5:0] led           // Controle dos seis LEDs da Tang Nano 9K.
);
    // Amostrador a 60 MHz. A e B registram todo o barramento em paralelo.
    // Quando a subida chega ao terceiro registro, B contem a amostra coletada
    // um tick de 16,67 ns depois da primeira observacao do clock alto.

    (* syn_preserve=1 *) reg [10:0] sample_a=0, sample_b=0;             // Cria dois registradores de 11 bits para amostrar os sinais do tuner.
    (* syn_preserve=1 *) reg clock_tuner_c=0, clock_tuner_d=0;          // Cria dois registradores de 1 bit para detectar a borda de subida do TS_CLK.

    always @(posedge ft_clk) begin                          // Executa  a cada borda de subida do clock de 60 MHz. posedge = Positive Edge
        sample_a <= {tuner_ts_sync,tuner_ts_clk,tuner_ts_valid,tuner_ts_data};  // Amostra simultaneamente os 11 sinais do tuner.
        sample_b <= sample_a;                                                   // Transfere a amostra anterior de A para B, com o atraso de 1 clock (Flip-Flop) em relação a sample_a
        clock_tuner_c <= sample_b[9];                                           // sample_b[9] é o tuner_ts_clk amostrado, com o atraso de 2 clocks (Flip-Flop) em relação a sample_a, pegando do sample_b.
        clock_tuner_d <= clock_tuner_c;                                         // Armazena o estado anterior de clock_tuner_c, atraso de 3 clocks (Flip-Flop) em relação a sample_a, pegando do sample_c.
    end


    wire byte_tick = clock_tuner_c && !clock_tuner_d;     // Detecta a transição de 0 para 1 do clock do tuner (borda de subida do clock do tuner), atraso de 2 clocks da sample_a.
    wire sampled_sync = sample_b[10];                     // TS_SYNC: apenas para o LED de diagnostico. (tem o atraso de 1 clock do FTDI, 60MHz)
    wire [7:0] sampled_data = sample_b[7:0];              // Oito bits de dados amostrados do tuner, com o atraso de 1 clock do FTDI.

    reg previous_sync=0;                                // Estado anterior de SYNC, apenas para diagnostico.
    wire packet_start = sampled_sync && !previous_sync; // Detecta a transição de 0 para 1 de TS_SYNC para diagnóstico.
    reg pending=0;              // Pedido de escrita registrado para a FIFO iniciando em 0.
    reg [7:0] pending_data=0;   // Byte do pedido de escrita na FIFO.

    always @(posedge ft_clk) begin      // Captura TODAS as bordas de subida do clock da FTDI (60 MHz)
        pending <= byte_tick;           // pending recebe o byte_tick, indicando que houve borda de subida no clock do tuner 
        pending_data <= sampled_data;   // A cada Clock da FTDI armazena o TS byte do tuner com atraso de 1 clocks do FTDI (60MHz)
        if (byte_tick) previous_sync <= sampled_sync; // Atualiza o histórico de TS_SYNC  quando uma borda do tuner é detectada.
    end

    // FIFO sincrona: o primeiro bit do ponteiro conta a volta da RAM.
    (* syn_ramstyle="block_ram" *) reg [7:0] mem [0:(1<<AW)-1];     //Registra a RAM de 16KiB
    reg [AW:0] wbin=0, rbin=0;                                      //Cria ponteiros de Write e Read com AW+1 bits ([AW:0])
    wire full = wbin == {~rbin[AW],rbin[AW-1:0]};                   //Se rbin for igual a wbin com o primeiro bit invertido, estourou a FIFO, full = 1
    wire empty = wbin == rbin;                                      //Se rbin for igual a wbin a FIFO está vazia e nenhum byte aguarda leitura.
    reg [31:0] lost=0;                                              //Registrador de 32 bits para contar vazamentos na FIFO (Até 4.294.967.295 vazamentos, com uma taxa de 4MHz demoraria 1.074 segundos, 17m54s para reiniciar) 
    reg overflow_seen=0;                                            //Flag de vazamento, permanece em nivel alto 
    reg [15:0] sync_count=0;                                        //16 bits para a contagem de sync, utilizado para diagnóstico e visual no LED 5.
    always @(posedge ft_clk) begin              //Executa a borda de subida do FTDI (60MHz)
        if (pending && !full) begin
            mem[wbin[AW-1:0]] <= pending_data;  //Armazena na FIFO no endereço wbin sem o primeiro bit (indicador de reversão)
            wbin <= wbin + 1'b1;                //Adiciona 1 posição ao ponteiro da escrita wbin
        end
        if (pending && full) begin              //Se tiver dados e a FIFO estiver cheia
            lost <= lost + 1'b1;                //Somador de bytes perdidos
            overflow_seen <= 1;                 //Registra o overflow
        end
        if (byte_tick && packet_start) sync_count <= sync_count + 1'b1;  //Adiciona um ao contato de sincronismo, não utilizado nessa implementação
    end

    // Leitura sincrona da RAM. Em SEND, DATA e WR# ficam estaveis ate aceite.
    localparam LOAD=0, PREPARE=1, ARM=2, SEND=3;        //LOAD consulta a fila, PREPARE registra o byte, ARM ativa o estrobo quando permitido e SEND conclui a transferência
    reg [1:0] state=LOAD;                               //Define a variavel state com 2 bits (4 parametros) e inicialmente como 0 = LOAD
    reg [7:0] ram_q;                                    //Define a variavel ram_q com 8 bits (1 byte)
    
    always @(posedge ft_clk) begin      //Executa a borda de subida do FTDI (60MHz)
        ram_q <= mem[rbin[AW-1:0]];     //ram_q recebe o endereço da memória rbin (sem o primeiro bit do rbin que é usado só para indicar o ciclo)
        case (state)                    //Com o controle de estados temos um limite de transferencias de 60MHz/4 ou seja 15MB/s
            LOAD: if (!empty) state <= PREPARE;     //Se a FIFO não estiver vazia prepara a leitura 
            PREPARE: begin
                ft_data <= ram_q;                   //Seta os pinos da FPGA conectados na FTDI (ft_data) com os bits da ram_q
                state <= ARM;                       //Altera o estado para ARM
            end
            ARM: if (!ft_txe_n) begin               //Se estiver em ARM e não houver restrição na escrita da FTDI inicia o processo
                ft_wr_n <= 0;                       //Informa a FTDI (WR#=0) que tem dados para serem lidos
                state <= SEND;                      //Altera o estado para SEND
            end
            SEND: if (!ft_txe_n) begin              //Se o TXE# estiver em baixo, significa que a FTDI aceitou o byte enviado
                rbin <= rbin + 1'b1;                //Avança o ponteiro de leitura
                ft_wr_n <= 1;                       //Desativa a escrita na FTDI (WR#=1)
                state <= LOAD;                      //Altera o estado para LOAD
            end
            default: begin state <= LOAD; ft_wr_n <= 1; end //Se não identificar o CASE, define como LOAD e desativa a escrita na FTDI (WR#=1)
        endcase
    end

    // Relatorio a cada 0,5 s. O pedido e a resposta cruzam por sincronizadores.
    // A copia de lost permanece estavel ate o pedido seguinte.
    reg request=0, ack=0;                                // request solicita um novo relatório e ack confirma que os indicadores foram registrados.
    (* syn_preserve=1 *) reg req1=0, req2=0, ack1=0, ack2=0;    // Sincronizadores de dois estágios para reduzir o risco metaestabilidade.
    reg [63:0] snapshot=0;                                      // Registrador de 64 bits que mantém uma cópia estável dos indicadores até a próxima solicitação.
    reg [AW:0] used=0, peak=0;                                  // used armazena a ocupação da FIFO e peak armazena a maior ocupação observada no intervalo.
    wire [AW:0] maximum = used > peak ? used : peak;    //Se used > peak então sai used, se não peak
    wire [15:0] used16 = used, maximum16 = maximum;     //Converte used e maximum em 16 bits para a transmissão serial


// ============================================================================
// AQUISIÇÃO DOS INDICADORES NO DOMÍNIO DE 60 MHz (FT2232HL)
// ============================================================================
    always @(posedge ft_clk) begin
        used <= wbin - rbin;            // Calcula a quantidade de bytes armazenados na FIFO pela diferença entre os ponteiros de escrita e leitura.
        peak <= maximum;                // Atualiza o registro da maior ocupação observada durante o intervalo de medição.
        req1 <= request;                // Primeiro estágio da sincronização do pedido do domínio de 27 MHz.
        req2 <= req1;                   // Segundo estágio de sincronização do pedido no domínio de 60 MHz.
        if (req2 != ack) begin          // Detecta uma nova solicitação de relatório ainda não atendida
            snapshot <= {used16, maximum16, lost};      // Agrupa used16 (16 bits), maximum16 (16 bits) e perdas acumuladas lost (32 bits).
            peak <= 0;                                  // Reinicia o registro de pico para a próxima janela de medição.
            ack <= req2;                                // Confirma que os indicadores foram armazenados e estão disponíveis para leitura.
        end
    end



// ============================================================================
// TEMPORIZAÇÃO E FORMATAÇÃO DO RELATÓRIO NO DOMÍNIO DE 27 MHz (FPGA CLK interno)
// ============================================================================

    reg [24:0] tick=0;      // Contador dos ciclos de 27 MHz utilizado para gerar intervalos de 500 ms.
    reg seen=0;             // Armazena o último estado de confirmação já processado pelo circuito da UART.
    reg [63:0] digits=0;    // Cópia local dos indicadores utilizada para os 16 dígitos hexadecimais.
    reg [4:0] pos=20;       // Índice do caractere a transmitir. As posições de 0 a 19 formam o relatório e 20 indica repouso.
    reg start=0;            // Pulso de um ciclo que solicita à UART o início da transmissão de um caractere.
    reg [7:0] ch=0;         // Armazena o código ASCII do caractere que será transmitido pela UART.
    wire busy;              // Sinal da UART que indica transmissão em andamento quando estiver em nível alto

    always @(posedge clk_27m) begin
        ack1 <= ack;        // Primeiro estágio de sincronização da confirmação proveniente do domínio de 60 MHz.
        ack2 <= ack1;       // Segundo estágio de sincronização da confirmação no domínio de 27 MHz.
        start <= 0;         // Desativa por padrão o pedido de transmissão para limitar start a um ciclo de clock.
        if (tick == 13499999) begin     // Detecta o término de 13.500.000 ciclos, equivalentes a 500 ms em 27 MHz
            tick <= 0;                  // Reinicia a contagem do próximo intervalo de 500 ms
            if (request == ack2) request <= ~request;       // Inverte request para solicitar um novo relatório quando o pedido anterior já foi atendido.
        end else tick <= tick + 1'b1;                       // Incrementa o contador a cada ciclo do clock de 27 MHz.
        if (ack2 != seen) begin         // Detecta a chegada de uma nova confirmação de relatório.
            seen <= ack2;               // Memoriza a confirmação para evitar o processamento repetido do mesmo relatório.
            digits <= snapshot;         // Copia os 64 bits dos indicadores estabilizados no domínio de 60 MHz.
            pos <= 0;                   // Posiciona o transmissor no primeiro caractere do relatório.
        end else if (pos < 20 && !busy && !start) begin     // Verifica se existem caracteres pendentes e se a UART pode iniciar uma transmissão.
            case (pos)          // Seleciona o caractere de acordo com sua posição no relatório.
                0: ch <= "F";   // Primeiro caractere do identificador do relatório da FIFO.
                1: ch <= "=";   // Separador entre o identificador e os indicadores hexadecimais.
                18: ch <= 13;   // Código ASCII 13, Carriage Return (CR), retorno do cursor ao início da linha.
                19: ch <= 10;   // Código ASCII 10, Line Feed (LF), avanço para a próxima linha.
                default: begin  // Posições de 2 a 17 reservadas aos 16 dígitos hexadecimais.
                    ch <= digits[63:60] < 10 ? 8'd48 + digits[63:60] : 8'd55 + digits[63:60]; // Converte os 4 bits mais significativos para o caractere ASCII hexadecimal correspondente.
                    digits <= digits << 4; // Desloca o conteúdo 4 bits à esquerda para posicionar o próximo dígito hexadecimal.
                end
            endcase
            pos <= pos + 1'b1;  // Avança para a próxima posição do relatório.
            start <= 1;         // Solicita à UART a transmissão do caractere armazenado em ch.
        end
    end
    uart_tx_8n1 uart(
        .clk(clk_27m),  // Clock de referência de 27 MHz.
        .start(start),  // Pulso de solicitação de transmissão.
        .data(ch),      // Caractere ASCII de 8 bits a ser transmitido.
        .tx(uart_tx),   // Saída serial conectada ao pino físico da FPGA.
        .busy(busy)     // Indicação de transmissão em andamento.
    );

// Formato do relatório UART em ASCII hexadecimal com 20 caracteres.
//
// F=UUUUPPPPLLLLLLLL<CR><LF>
//
// UUUU     Ocupação registrada da FIFO em bytes (16 bits).
// PPPP     Pico de ocupação da FIFO no intervalo de medição (16 bits).
// LLLLLLLL Total acumulado de bytes descartados por overflow (32 bits).
// CR       Carriage Return (ASCII 13).
// LF       Line Feed (ASCII 10).
//
// Exemplo: F=001000FF00000003
//
// Ocupação registrada = 16 bytes.
// Pico de ocupação    = 255 bytes.
// Bytes descartados   = 3 bytes.






// LEDs de diagnóstico da Tang Nano 9K, ativos em nível lógico baixo.
// O operador ~ inverte os seis sinais para adequação à polaridade dos LEDs.

    assign led = ~{
        sync_count[12], // LED 5 - Alterna a cada 4.096 inícios de pacote detectados.
        wbin[AW-1],     // LED 4 - Alterna a cada 8.192 bytes gravados na FIFO.
        overflow_seen,  // LED 3 - Indica a ocorrência de pelo menos um overflow.
        full,           // LED 2 - Indica que a FIFO está cheia.
        !empty,         // LED 1 - Indica que existem dados aguardando leitura na FIFO.
        rbin[AW-1]      // LED 0 - Alterna a cada 8.192 bytes retirados da FIFO.
    };



endmodule
`default_nettype wire
