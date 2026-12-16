# CapturaV56_RAW_MVP_R2

Abra CapturaV56_RAW_MVP_R2.gprj no Gowin. O módulo principal é top. Para recompilar, use gw_sh build.tcl na pasta do projeto. Após a compilação, use o bitstream em `impl/pnr/CapturaV56_RAW_MVP_R2.fs` para o teste em SRAM. Consulte o [guia de reprodução](../../README.md#v56-build-and-verification) e o [diagrama RTL](rtl-top.pdf). A pinagem e o software do PC permanecem os do MVP.

## Qual byte é gravado?

Todos os processos usam ft_clk a 60 MHz. TS_CLK entra como dado assíncrono. O circuito seleciona a mesma posição de amostragem da V54, sem VALID, SYNC, LEDs ou telemetria.

| Borda de ft_clk | Efeito da borda |
|---|---|
| N | sample_a observa TS_CLK alto depois de uma amostra baixa. |
| N+1 | sample_a recebe o byte escolhido. sample_b recebe o TS_CLK alto observado em N. |
| N+2 | sample_b recebe o byte de N+1. clock_c sobe, clock_d ainda está baixo e tuner_clock_edge fica ativo. |
| N+3 | pending e pending_data registram o pedido e o byte de N+1. |
| N+4 | A FIFO grava esse mesmo byte se houver espaço. |

A seleção ocorre um período de 16,67 ns após a primeira observação alta. A fase entre os clocks varia. Em condições ideais, a distância da subida física até a amostra fica entre aproximadamente 16,67 e 33,33 ns. Um pulso curto pode não ser detectado. Confirme na bancada se os oito bits permanecem estáveis nessa janela.

## Temporização e limites

O arquivo src/raw.sdc mantém as restrições do FT245. set_output_delay descreve a temporização de ft_data e ft_wr_n na saída. set_max_delay de 8 ns limita o percurso das entradas do tuner até os primeiros registradores, como na V54. A escolha de N+1 está em ts_sampler.v.

A FIFO síncrona usa 16.384 bytes. Se estiver cheia no começo do ciclo, descarta o novo byte mesmo quando há leitura simultânea. O transmissor aceita no máximo um byte a cada quatro ciclos, ou 15 MB/s sem pausas. Não há contador de perdas.

A compilação Gowin V1.9.11.03 Education usou 65 elementos de lógica, 70 registradores e 8 BSRAM. O relatório indica Fmax de 64,623 MHz e zero violações de setup e hold nas restrições analisadas. Isso não verifica a fase dos dados externos. Não houve simulação ou teste em placa nesta revisão.

## Teste de bancada

Após carregar o .fs em SRAM, execute pc/Capturar.bat para dez segundos de captura. Para escolher a duração, execute python captura.py --seconds 30 --serial FT2232HLA na pasta pc com ftd2xx e o driver D2XX instalados. O resultado é um arquivo .bin. Compare com a V54 usando o mesmo sinal de entrada. Com uma sequência conhecida, procure bytes pulados ou repetidos após alinhar o começo das capturas.
