///////////////////////////////////////////////////////////////////////
// fifo
//
// Purpose: Synchronous first-in, first-out buffer with first-word
//          fall-through: Dout is the oldest entry whenever Empty is 0,
//          so no read cycle is needed before the data can be used.
//          Push stores Din, Pop removes the oldest entry, both in the
//          same clock edge if both are requested.
//          Corner cases (checked by the tests):
//            - Push while Full is ignored, even if Pop is high.
//            - Pop while Empty is ignored.
//            - Push and Pop together when the FIFO is neither empty
//              nor full leave Level unchanged.
//            - Push and Pop together on an empty FIFO store the entry
//              and ignore the pop.
//            - After reset the FIFO is empty.
//          DEPTH is a power of two.
//
//          The interface is fixed: do not change the ports or the
//          parameters.
// Author:
// Date:
///////////////////////////////////////////////////////////////////////

// Done ... HW2 Task 1: write the FIFO. Remove the lint waiver and the tie-offs
// below when you do.
module fifo #(parameter WIDTH = 8, parameter DEPTH = 16) (
  input  logic                     clk, reset,
  input  logic                     Push,
  input  logic [WIDTH-1:0]         Din,
  input  logic                     Pop,
  output logic [WIDTH-1:0]         Dout,
  output logic                     Empty, Full,
  output logic [$clog2(DEPTH):0]   Level);

  localparam DEPTH_LEN = $clog2(DEPTH);

  // Push and Pop indexes
  logic [DEPTH_LEN-1:0] PushIx, PopIx, NextPopIx, NextPushIx;
  assign NextPopIx = 32'(PopIx) == DEPTH - 1 ? 0 : PopIx + 1;
  assign NextPushIx = 32'(PushIx) == DEPTH - 1 ? 0 : PushIx + 1;

  logic [WIDTH-1:0] Memory [DEPTH-1:0];

  // Full and empty are dependant only on level
  assign Dout  = Memory[PopIx];
  assign Empty = 32'(Level) == 0;
  assign Full  = 32'(Level) == DEPTH;

  always_ff @(posedge clk) begin
    if (reset) begin
      Level <= 0;
      PushIx <= 0;
      PopIx <= 0;
    end
    else if (Push && Pop) begin
      if (~Full && ~Empty) begin
        // Level doesn't change on normal push && pop
        PushIx <= NextPushIx;
        Memory[PushIx] <= Din;
        PopIx <= NextPopIx;
      end
      else if (Empty) begin
        // Push and Pop in the same cycle when the FIFO is empty =>
        //    store the new entry and ignore the pop.
        Memory[PushIx] <= Din;
        PushIx <= NextPushIx;
        Level <= Level + 1;
      end
      else if (Full) begin
        // Push while Full is ignored, even if Pop is high in the same cycle.
        Level <= Level - 1;
        PopIx <= NextPopIx;
      end
    end
    else if (Push && ~Full) begin
      Memory[PushIx] <= Din;
      PushIx <= NextPushIx;
      Level <= Level + 1;
    end
    else if (Pop && ~Empty) begin
      PopIx <= NextPopIx;
      Level <= Level - 1;
    end
  end

endmodule
