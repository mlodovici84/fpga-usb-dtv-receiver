module uart_tx_8n1 #(
    parameter integer CLK_FREQ_HZ = 27000000,
    parameter integer BAUD = 115200
)(
    input  wire       clk,
    input  wire       start,
    input  wire [7:0] data,
    output reg        tx   = 1'b1,
    output reg        busy = 1'b0
);
    localparam integer CLKS_PER_BIT = CLK_FREQ_HZ / BAUD;

    reg [15:0] clock_count = 16'd0;
    reg [3:0]  bit_index   = 4'd0;
    reg [9:0]  shift_reg   = 10'h3FF;

    always @(posedge clk) begin
        if (!busy) begin
            tx          <= 1'b1;
            clock_count <= 16'd0;
            bit_index   <= 4'd0;

            if (start) begin
                shift_reg <= {1'b1, data, 1'b0};
                busy      <= 1'b1;
                tx        <= 1'b0;
            end
        end else begin
            if (clock_count == CLKS_PER_BIT - 1) begin
                clock_count <= 16'd0;
                bit_index   <= bit_index + 4'd1;
                shift_reg   <= {1'b1, shift_reg[9:1]};

                if (bit_index == 4'd9) begin
                    busy <= 1'b0;
                    tx   <= 1'b1;
                end else begin
                    tx <= shift_reg[1];
                end
            end else begin
                clock_count <= clock_count + 16'd1;
            end
        end
    end
endmodule
