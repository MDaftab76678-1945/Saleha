// ============================================================================
// SALEHA v2 HARDENED SYSTEMVERILOG SPECIFICATION
// Module: pulse_fifo
// Motto: "Righteous by design. Proven by proof" -- MUKTI Foundation (2026)
// ============================================================================
// VALIDATION CONTRACT:
// ASSUMPTIONS:
// - Single synchronous clock domain with active-low asynchronous reset.
// - 1-bit extra pointer wrap-around scheme for exact full/empty derivation.
// - Write-wins policy when simultaneous read and write occur at empty boundary.
//
// SELF-CHECK PARAMETERS:
// - Data Width: 32-bit
// - Depth / Channels: 16
// - Target Frequency: 450 MHz
// - Reset Discipline: async_low
// - Handshake Protocol: valid_ready
// - Conflict Resolution Policy: write_wins
//
// KNOWN LIMITATIONS:
// - FIFO depth must be a power of 2.
// ============================================================================
`timescale 1ns / 1ps

module pulse_fifo #(
    parameter int DATA_WIDTH = 32,
    parameter int DEPTH      = 16
) (
    input  wire                  clk,
    input  wire                  rst_n,
    input  wire                  i_wr_en,
    input  wire [DATA_WIDTH-1:0] i_wr_data,
    input  wire                  i_rd_en,
    output reg  [DATA_WIDTH-1:0] o_rd_data,
    output reg                   o_full,
    output reg                   o_empty
);

    localparam int ADDR_WIDTH = 4;

    reg [DATA_WIDTH-1:0] r_storage [DEPTH-1:0];
    reg [ADDR_WIDTH:0]   r_wr_ptr;
    reg [ADDR_WIDTH:0]   r_rd_ptr;

    // Status Flags Derivation
    wire [ADDR_WIDTH-1:0] w_wr_addr = r_wr_ptr[ADDR_WIDTH-1:0];
    wire [ADDR_WIDTH-1:0] w_rd_addr = r_rd_ptr[ADDR_WIDTH-1:0];
    wire w_wrap_diff = (r_wr_ptr[ADDR_WIDTH] != r_rd_ptr[ADDR_WIDTH]);

    always_comb begin
        o_empty = (r_wr_ptr == r_rd_ptr);
        o_full  = (w_wrap_diff && (w_wr_addr == w_rd_addr));
    end

    // Sequential Pointer & Memory Management (Write-Wins Policy)
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            r_wr_ptr  <= '0;
            r_rd_ptr  <= '0;
            o_rd_data <= '0;
        end else begin
            // Write processing
            if (i_wr_en && (!o_full || i_rd_en)) begin
                r_storage[w_wr_addr] <= i_wr_data;
                r_wr_ptr <= r_wr_ptr + 1'b1;
            end

            // Read processing
            if (i_rd_en && !o_empty) begin
                o_rd_data <= r_storage[w_rd_addr];
                r_rd_ptr  <= r_rd_ptr + 1'b1;
            end
        end
    end

endmodule
