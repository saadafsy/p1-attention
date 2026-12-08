# Phase 6: FPGA prototype on the Nexys A7-100T (complete beginner guide)

STATUS: NOTHING IN THIS DOCUMENT HAS BEEN EXECUTED ON HARDWARE. The bring-up
kit in fpga/ exists, lints, elaborates latch-free in yosys, and is verified in
cocotb simulation against the golden model (section 6.3.6, EVIDENCE rows
fpga-kit-sim and the two audit-fpga-kit rows); nothing has been synthesized
in Vivado, programmed, or measured on a board. Every on-board result
described here is PENDING-HARDWARE until you run it on the physical board
and record bench evidence (photo/video, ILA captures, the timing report) in
EVIDENCE.md. Until then the only supported claim remains: verified in
simulation and formal; synthesized to a latch-free netlist; not implemented
on FPGA. (Wording tightened 2026-09-18, review finding F008/L3: the earlier
banner said nothing at all had been executed, which contradicted 6.3.6.)

Audience: you have used Quartus but never Vivado. Differences are called out
explicitly. Time budget: one weekend for tool install + first bitstream, one
weekend for real bring-up.

## 0. Bring-up log (Nexys A7-100T), to be filled by the run

Board: the Nexys A7-100T (XC7A100T-1CSG324C: 240 DSP48, 135 BRAM36, 63.4k
LUT). The design needs 84 DSP48 (yosys count) and a handful of BRAMs, so it
fits with room to spare. The scripted flow reads fpga/nexys_a7_100t.xdc and
builds for part xc7a100tcsg324-1; the Vivado results in EVIDENCE.md so far
are from an earlier build on a smaller XC7A35T (row
`vivado-xc7a35t-20261109`), and Nexys A7 results are new rows. Everything
below is scripted:

| Step | Command (repo root) | Gate | Result (fill in) |
|------|---------------------|------|------------------|
| 1 heartbeat | `make -C fpga bitstream F_MHZ=100` then `make -C fpga program` | LED0 blinks ~1 Hz, LED1 (MMCM locked) on | |
| 2 UART loopback | `python3 -c "..."` PING over `fpga/host/attn_host.py` (`link.ping()` == 0xA5) | 0xA5 returned | |
| 3 protocol | `make -C fpga hw-test PORT=/dev/ttyUSB1` | every LOAD/RUN/READ_OUT byte matches model/attn.py at n=16 and n=64 | |
| 4 clock sweep | `make -C fpga sweep FREQS=50,75,100,110,125,140` | build/fpga/sweep.csv; last PASS row = measured max | |
| 5 evidence | `make -C fpga hw-gate` (1+3+4 in one) then append the EVIDENCE row | row cites Vivado version, util report, sweep.csv, measured max | |

Fields the EVIDENCE row must carry (nothing else is claimable):

- Board and part: Nexys A7-100T xc7a100tcsg324-1: ____; Vivado version: ____
- Constraints: fpga/nexys_a7_100t.xdc; top: fpga/nexys_a7_top.sv (MMCM
  parameters per build, VCO 1000 MHz, design clock = 1000 / CLKOUT0_DIVIDE)
- Utilization at 100 MHz (util_impl.rpt): LUT ____ FF ____ BRAM ____ DSP ____;
  exp ROMs implemented as ____ block-RAM primitives (build.tcl gate: >= 4)
- Timing at 100 MHz (timing.rpt): setup WNS ____ ns, hold WHS ____ ns
- Correctness on hardware: attn_host.py n=16 seed 1 ____, n=64 seed 7 ____
  (READ_OUT bytes vs model/attn.py attn_fixed, READ_CYCLES vs the closed form)
- Sweep table (sweep.csv): freq / WNS / built / programmed / hw_test per row;
  MEASURED maximum passing frequency: ____ MHz (last PASS on the board;
  the WNS column is a tool number and is not the measurement)
- Photo or short video of the board running the host test: docs/bench/____

Until every field is filled, everything in fpga/ is verified in simulation
only (EVIDENCE rows fpga-kit-sim and audit-fpga-kit-*), the board files
(both XDCs, MMCM top, build/program/sweep scripts, XPM exp ROM) have never been
run through Vivado, and every hardware claim stays PENDING-HARDWARE.

Prerequisite already in the tree (change list item "fix the exp LUT"): with
`XILINX_FPGA` defined (build.tcl does), each online_softmax lane reads its
one exp lookup per element from an XPM block ROM (fpga/exp_lut_1p_xilinx.sv,
initialized from fpga/exp_lut.mem, the same bytes as model/exp_lut.hex, both
verified by `make model-check`); attn_uart_top instantiates attention_top
with PIPE_ROM = 1, the registered-read configuration that block ROM
requires. build.tcl fails the build if fewer than four block-RAM
primitives implement those ROMs.

## 1. What you need

| Item | Detail |
|------|--------|
| Board | Digilent Nexys A7-100T (Artix-7 XC7A100T-1CSG324C) |
| Cable | Micro-USB (programs AND powers the board, JTAG over USB) |
| Tool | AMD Vivado ML Standard Edition (free, no license file needed for Artix-7) |
| Disk | 60 to 100 GB free during install (the installer is huge; final ~40 GB) |
| OS | Linux or Windows both fine; this guide assumes Linux paths |

Install: download the "Vivado ML Standard" web installer from amd.com
(account required, free). In the installer select only Vivado (not Vitis) and
only the 7 Series device family to keep the size down. The Nexys A7 does not
need Digilent board files to work (we pin every pin in the XDC ourselves),
but installing them makes the project wizard friendlier: clone
https://github.com/Digilent/vivado-boards and copy board_files/ into
<Vivado>/data/boards/.

## 2. Quartus-to-Vivado translation table

| Quartus concept | Vivado equivalent |
|-----------------|-------------------|
| .qsf assignments | XDC file (Tcl-like constraint language) |
| Pin Planner | XDC set_property PACKAGE_PIN lines (or Layout > I/O Planning) |
| .sof/.pof | .bit bitstream (.bin/.mcs for flash) |
| Programmer | Hardware Manager |
| SignalTap II | ILA (Integrated Logic Analyzer) IP |
| In-System Sources and Probes | VIO (Virtual Input/Output) IP |
| PLL megafunction | Clocking Wizard IP (MMCM/PLL) |
| TimeQuest | report_timing_summary (same SDC-style constraints) |
| Analysis and Synthesis | Run Synthesis |
| Fitter | Run Implementation (place + route) |

The mental model is the same: constrain the clock, pin the I/O, synthesize,
place and route, read the timing report, program. Vivado's constraint syntax
IS SDC (like TimeQuest), so create_clock will look familiar.

## 3. What to put on the board, and will it fit

Start with matmul_tile plus a small wrapper. It is the verified, self-contained
compute block and it fits with enormous headroom:

| Resource | XC7A100T has | matmul_tile needs (estimate) |
|----------|--------------|------------------------------|
| LUT6 | ~63,400 | a few hundred (plus wrapper) |
| FF | ~126,800 | 384 (16 x 24-bit SACC) + wrapper |
| DSP48E1 | 240 | up to 16 (one per 8x8 multiply; synth may LUT them) |
| BRAM36 | 135 | 0 |

attention_top (verified, EVIDENCE.md) also fits as attn_uart_top: the exp
ROM is 2 KB (one BRAM18 or distributed LUTROM), the softmax multiplier maps
to 1 or 2 DSPs, the PV array to ~32 DSPs. Do the tile first anyway: fewer
moving parts on first bring-up.

These are paper estimates, not tool reports. Record actual utilization from
Vivado's post-implementation report when you run it (PENDING-HARDWARE).

## 4. Project setup, click by click

1. Vivado > Create Project > RTL Project, do NOT specify sources yet.
2. Part selection: search xc7a100tcsg324-1 (or pick Nexys A7-100T under
   Boards if you installed board files).
3. Add Sources > Add or create design sources > add:
   - rtl/mac_unit.sv
   - rtl/matmul_tile.sv
   - your wrapper (section 6)
   - (only if building the softmax/top) rtl/online_softmax.sv and
     rtl/exp_lut.svh
4. exp_lut.svh handling: select it in the Sources window, right-click >
   Source File Properties > set Type to "Verilog Header". Vivado must not
   compile it standalone. Because the RTL includes it as
   `include "rtl/exp_lut.svh"` (repo-root-relative), add the REPO ROOT as an
   include directory: Settings > General > Verilog options > Verilog Include
   Files Search Paths > add /path/to/p1-attention. (Quartus analogy: the
   .qsf SEARCH_PATH assignment.)
5. Add Sources > Add or create constraints > create nexys_a7_100t.xdc (section 5).
6. Set the wrapper as top (right-click > Set as Top; Vivado usually guesses).

## 5. The XDC file

Nexys A7-100T pin facts used below (checked against Digilent's
Nexys-A7-100T-Master.xdc, part xc7a100tcsg324-1; the scripted flow reads
fpga/nexys_a7_100t.xdc instead of the file you create here): 100 MHz
oscillator on E3, center button BTNC on N17 (reset), LED0 on H17, LED1 on
K15, USB-UART bridge UART_TXD_IN=C4 (host to FPGA, our `uart_rx`) and
UART_RXD_OUT=D4 (FPGA to host, our `uart_tx`). The board has one micro-USB
port for both JTAG and the UART, and Vivado programs it over that cable.
Switches 8 and 9 sit in a 1.8 V bank (LVCMOS18); this kit does not use
switches. Full reference: Digilent's Nexys-A7-100T-Master.xdc on GitHub
(Digilent/digilent-xdc).

```tcl
## 100 MHz system clock
set_property PACKAGE_PIN E3 [get_ports clk]
set_property IOSTANDARD LVCMOS33 [get_ports clk]
create_clock -name sys_clk -period 10.000 [get_ports clk]

## reset: center button (active high when pressed)
set_property PACKAGE_PIN N17 [get_ports rst_btn]
set_property IOSTANDARD LVCMOS33 [get_ports rst_btn]

## USB-UART (only if you build the UART wrapper)
set_property PACKAGE_PIN C4 [get_ports uart_rx]
set_property IOSTANDARD LVCMOS33 [get_ports uart_rx]
set_property PACKAGE_PIN D4 [get_ports uart_tx]
set_property IOSTANDARD LVCMOS33 [get_ports uart_tx]

## a heartbeat LED so you can see the design is alive
set_property PACKAGE_PIN H17 [get_ports led0]
set_property IOSTANDARD LVCMOS33 [get_ports led0]

## configuration voltage (Vivado warns without these)
set_property CFGBVS VCCO [current_design]
set_property CONFIG_VOLTAGE 3.3 [current_design]

## async inputs: both are 2-FF synchronized inside fpga/attn_uart_top.sv
## (sync2ff), so exempt them from timing analysis or the report carries
## meaningless input-path noise
set_false_path -from [get_ports rst_btn]
set_false_path -from [get_ports uart_rx]
```

Two Quartus-user traps:
- Every I/O needs an IOSTANDARD or bitstream generation FAILS (Quartus
  defaults these; Vivado refuses).
- The button is mechanical: synchronize it into the clock domain (two FFs)
  and treat the synchronized signal as your rst. Our RTL uses synchronous
  active-high reset, so a pressed button = rst high is the right polarity.
  Note the 2-FF synchronizer (fpga/sync2ff.sv) resolves metastability only,
  not contact bounce; a bouncing reset just resets repeatedly, which is
  idempotent and harmless here, so no debouncer is shipped. If you ever
  reuse the button as a COMMAND input (single-step, trigger), add a
  debouncer first or one press will fire many times.

## 6. Getting Q/K/V in and results out

The tile consumes 64 bits/cycle of operands and exposes 384 bits of
accumulator. The board has 16 switches and 16 LEDs. Do not try to map buses
to pins. Two workable paths, in recommended order:

### 6.1 First bring-up: VIO + ILA (no new RTL, SignalTap-style)

- VIO (like In-System Sources and Probes): IP Catalog > VIO > one output
  port per DUT input (en, clr, q_flat[31:0], k_flat[31:0]). You poke values
  from the Vivado GUI over JTAG.
- ILA (like SignalTap): IP Catalog > ILA > probe acc_flat[383:0] plus your
  controls, sample depth 1024, trigger on clr rising.
- Wire wrapper: VIO outputs -> DUT inputs, DUT outputs -> ILA probes.
- Flow on hardware: set a known Q/K vector pattern in VIO, pulse clr+en for
  16 cycles (add a tiny FSM that plays 16 elements from a constant array so
  timing is exact), capture acc_flat in ILA, compare against
  model/attn.py's dot products by hand.
- This proves: clocking, reset, the datapath computing on real silicon
  (FPGA fabric), and your ability to observe it. That is the whole point of
  Phase 6.
- The "tiny FSM that plays 16 elements from a constant array" is shipped as
  fpga/tile_runner.sv (section 6.3.5): VIO only needs to drive go and clr,
  ILA only needs to probe done and acc_flat.

### 6.2 Real demo: UART loader (the portable story)

Write a uart_wrapper.sv around the tile (or later attention_top's load
ports): 115200 baud 8N1.
- RX path: a standard UART receiver (16x oversample of the 100 MHz clock,
  divider 100e6/115200 ~= 868), byte protocol: [cmd][payload...]. Commands:
  load Q row, load K row, run N cycles, read result.
- TX path: stream acc_flat back as 48 bytes (16 x 24-bit, low byte first).
- Host side: a 30-line Python script with pyserial that loads vectors,
  triggers, reads back, and asserts equality against model/attn.py. That
  script IS your self-checking hardware test.
- attention_top's memory-load write port (sel/addr/data/we) was designed for
  exactly this kind of byte-serial front end.

This sketch is now implemented as fpga/attn_uart_top.sv (around attention_top,
not just the tile). Section 6.3.4 is the byte protocol; the host
script must follow it exactly.

### 6.3 The shipped bring-up RTL (fpga/)

STATUS: the files below exist in the repo, pass verilator -Wall lint and
yosys generic elaboration (latch-free), and are verified in cocotb
simulation as a full system testbench (6.3.6). Nothing in fpga/ has been
synthesized in Vivado or run on a board. Every on-hardware behavior
described here stays PENDING-HARDWARE per section 10. The core verify flow (Makefile
SRC := rtl/*.sv) never sees fpga/: these files live outside the
independently re-checked rtl/ tree and instantiate it unmodified.

Vendor neutrality: no Xilinx primitives and no IP instantiations. VIO, ILA
and any MMCM remain Vivado-side steps (sections 6.1 and 7). Everything in
fpga/ is plain synthesizable SystemVerilog under the project RTL standard:
synchronous active-high reset, no inferred latches (every always_comb has
defaults or full assignment), no initial blocks. One documented exemption to
"reset every sequential element": the 2-FF synchronizer instance that
produces rst itself cannot be reset by its own output; that one instance
ties rst to 1'b0 and settles to the true button value within 2 clk cycles
of configuration. The sync2ff flops carry an (* ASYNC_REG = "TRUE" *)
attribute (an attribute, not a primitive: generic tools ignore it, Vivado
uses it to keep the two flops adjacent).

#### 6.3.1 Files and module hierarchy

| File | Module | Purpose |
|------|--------|---------|
| fpga/sync2ff.sv | sync2ff | parameterized 2-FF synchronizer (button, RX line) |
| fpga/heartbeat.sv | heartbeat | LED divider, ~1 Hz blink at 100 MHz |
| fpga/uart_rx.sv | uart_rx | 8N1 receiver, majority-of-3 mid-bit vote |
| fpga/uart_tx.sv | uart_tx | 8N1 transmitter, valid/ready interface |
| fpga/attn_uart_top.sv | attn_uart_top | section 6.2 demo top: UART protocol FSM around attention_top |
| fpga/tile_runner.sv | tile_runner | section 6.1 first-bring-up top: constant playback into matmul_tile |

Two alternative tops (set exactly one as top in Vivado):

```
attn_uart_top   (ports match the section 5 XDC: clk, rst_btn, uart_rx, uart_tx, led0)
+-- sync2ff        u_sync_rst   (rst_btn -> rst; its own rst tied 0, see above)
+-- sync2ff        u_sync_rx    (uart_rx pin -> rx_line_s; reset value 1 = line idle)
+-- heartbeat      u_heartbeat  (led0)
+-- uart_rx        u_rx
+-- uart_tx        u_tx
+-- attention_top  u_attn       (rtl/attention_top.sv, UNMODIFIED, PIPE_ROM = 1)

tile_runner     (VIO drives go/clr, ILA probes done/acc_flat; add your own
                 sync2ff for rst_btn in the tiny Vivado wrapper, or probe/drive
                 rst from VIO too)
+-- matmul_tile    u_tile       (rtl/matmul_tile.sv, UNMODIFIED; 16 x mac_unit)
```

Reminder from section 4: attention_top pulls in rtl/online_softmax.sv, which
includes rtl/exp_lut.svh repo-root-relative; add the repo root as a Verilog
include search path in Vivado.

#### 6.3.2 Port tables

sync2ff (parameters: WIDTH, default 1; RST_VAL, default '0):

| Port | Dir | Width | Meaning |
|------|-----|-------|---------|
| clk | in | 1 | clock |
| rst | in | 1 | synchronous, active-high (tied 0 only in the reset-button instance) |
| d | in | WIDTH | asynchronous input |
| q | out | WIDTH | synchronized output, 2-cycle latency |

heartbeat (parameter: CLK_HZ, default 100_000_000):

| Port | Dir | Width | Meaning |
|------|-----|-------|---------|
| clk | in | 1 | clock |
| rst | in | 1 | synchronous, active-high |
| led | out | 1 | toggles every CLK_HZ/2 cycles: ~1 Hz blink |

uart_rx (parameters: CLK_HZ, default 100_000_000; BAUD, default 115_200):

| Port | Dir | Width | Meaning |
|------|-----|-------|---------|
| clk | in | 1 | clock |
| rst | in | 1 | synchronous, active-high |
| rx | in | 1 | serial line, MUST already be synchronized (sync2ff upstream) |
| data | out | 8 | last good byte, LSB received first; holds until the next |
| valid | out | 1 | 1-cycle pulse: data is a new good frame |

uart_tx (parameters: CLK_HZ, BAUD, same defaults):

| Port | Dir | Width | Meaning |
|------|-----|-------|---------|
| clk | in | 1 | clock |
| rst | in | 1 | synchronous, active-high |
| data | in | 8 | byte to send |
| valid | in | 1 | request; byte accepted on valid AND ready |
| ready | out | 1 | high when idle (~86.8 us per byte at 115200) |
| tx | out | 1 | serial line, idles high |

attn_uart_top (parameters: CLK_HZ, BAUD, same defaults; port names
deliberately match the section 5 XDC get_ports names):

| Port | Dir | Width | Meaning |
|------|-----|-------|---------|
| clk | in | 1 | 100 MHz oscillator (W5) |
| rst_btn | in | 1 | center button, active high when pressed (U18) |
| uart_rx | in | 1 | from USB-UART bridge, host transmits here (B18) |
| uart_tx | out | 1 | to USB-UART bridge, host receives here (A18) |
| led0 | out | 1 | heartbeat (U16) |

tile_runner (no parameters):

| Port | Dir | Width | Meaning |
|------|-----|-------|---------|
| clk | in | 1 | clock |
| rst | in | 1 | synchronous, active-high |
| go | in | 1 | VIO level; internally rising-edge detected; starts one playback |
| clr | in | 1 | VIO level; in idle/done clears accumulators and done |
| done | out | 1 | high when the 16-cycle playback has finished; acc_flat stable |
| acc_flat | out | 384 | 16 SACC Q11.12 accumulators (packing per docs/uarch.md 8.1) |

#### 6.3.3 UART physical layer (both uart modules)

8N1: one start bit (low), 8 data bits LSB first, one stop bit (high), no
parity, line idles high. Baud is set by localparam
ClksPerBit = CLK_HZ / BAUD (integer division): 868 at the defaults, giving
an actual baud of 115207, +0.006 percent error, negligible.

Receiver: a full-rate counter paces each bit cell; the bit value is a
majority-of-3 vote of samples taken at Mid - Step, Mid, and Mid + Step,
where Mid = ClksPerBit/2 (= 434) and Step = ClksPerBit/16 (= 54). The
start bit is qualified by the same vote: a false start (vote reads 1)
returns to idle and emits nothing. The stop bit is voted too: a failed stop
vote is a framing error and the byte is dropped silently (no valid pulse);
the protocol layer never sees it. The receiver returns to idle right after
the stop vote (count Mid + Step + 1), not at the end of the stop cell, so
back-to-back frames tolerate small baud mismatch. Elaboration-time check:
both uart modules raise $error at elaboration if CLK_HZ/BAUD < 16 (the vote
spacing would collapse to zero); counter widths are derived with $clog2 from
ClksPerBit, so no width is hand-sized.

Transmitter: 10-bit shift register {stop, data, start}, tx wired to its low
bit (registered, glitch-free, idles high). valid/ready handshake as in the
port table.

#### 6.3.4 The byte protocol

Transport: the 8N1 stream above. All multi-byte quantities are
LITTLE-ENDIAN: least significant byte first. Q/K/V/output data bytes are ACT
Q1.6 two's-complement codes (docs/uarch.md 3.1): value = code/64. Row
indexes are 0..63 (only the low 6 bits are used); row payloads are always 16
bytes, column 0 first, ascending. The FPGA sends a response for EVERY
command; the host must read each response before assuming device state, and
never needs to guess timing: run completion is observed by polling STATUS.

| Cmd byte | Name | Host sends after cmd | FPGA responds | Effect |
|----------|------|----------------------|---------------|--------|
| 0x50 'P' | PING | nothing | 0xA5 | link test, no state change |
| 0x51 'Q' | LOAD_Q | [row][16 data bytes] | 0x51 (after byte 16); 0x3F immediately if busy | writes Q row, cols 0..15; if busy at the command byte, NAK and NO further bytes are consumed (FSM stays in command state) |
| 0x4B 'K' | LOAD_K | [row][16 data bytes] | 0x4B (after byte 16); 0x3F immediately if busy | writes K row, cols 0..15; if busy at the command byte, NAK and NO further bytes are consumed (FSM stays in command state) |
| 0x56 'V' | LOAD_V | [row][16 data bytes] | 0x56 (after byte 16); 0x3F immediately if busy | writes V row, cols 0..15; if busy at the command byte, NAK and NO further bytes are consumed (FSM stays in command state) |
| 0x4E 'N' | SET_NLEN | [n_len byte] | 0x4E if valid; 0x3F otherwise | stores the byte only if it is a multiple of 4 in [4, 64] (bit 7 clear, bits 1:0 zero, bits 6:2 in 1..16); anything else is NAKed and the stored value is unchanged (2026-09-18) |
| 0x52 'R' | RUN | nothing | 0x52 if started, 0x3F if busy | pulses attention_top start; clears the done latch |
| 0x53 'S' | STATUS | nothing | 1 status byte | see status table below |
| 0x4F 'O' | READ_OUT | [row] | 16 data bytes, col 0 first; 0x3F immediately if busy | reads output row (ACT Q1.6); while busy, NAK at the command byte and the row byte is NOT consumed (2026-09-18) |
| 0x43 'C' | READ_CYCLES | nothing | 4 bytes, little-endian; 0x3F if busy | cycle_count snapshot taken at the command byte, only when idle (2026-09-18) |
| other | unknown | n/a | 0x3F NAK | ignored; FSM stays in command state |

Status byte:

| Bit | Meaning |
|-----|---------|
| 0 | busy: attention_top is computing |
| 1 | done latch: set by attention_top's done pulse, cleared when a RUN is accepted |
| 7:2 | 0 |

Error behavior, all of it:
- Unknown command byte: NAK 0x3F, no state change. 0x3F is itself not a
  command, so it can never be mistaken for an echo.
- RUN while busy: NAK 0x3F and the start pulse is NOT issued (attention_top
  only accepts start when idle; the FSM checks busy first).
- LOAD_Q/K/V while busy: NAK 0x3F at the command byte and the FSM stays in
  the command state, consuming no row byte and no payload. This closes the
  hazard where a mid-run load would strobe straight into the Q/K/V RAM and
  silently corrupt the in-flight computation (uarch.md 8.3's load-before-use
  protocol assumes loads happen only when idle). The host must STILL poll
  STATUS and confirm busy=0 before issuing any LOAD_Q/K/V: a host that
  ignores the NAK and sends the 17 payload bytes anyway will have each of
  those bytes interpreted as a new command, a self-inflicted desync that the
  resync procedure (below) recovers from. fpga/host/attn_host.py never loads
  while a run is outstanding, for exactly this reason.
- SET_NLEN deliberately remains accepted while busy: it is harmless, because
  attention_top latched nblk_reg from n_len at the start pulse, so changing
  the stored value mid-run cannot affect the run in flight.
- SET_NLEN validates (2026-09-18, review finding L13; before that an
  out-of-contract byte launched a ~6600-cycle run over unwritten RAM): a
  byte that is not a multiple of 4 in [4, 64] is NAKed and the stored value
  is unchanged. The stored value feeds attention_top's n_len input directly
  and is sampled by the core only at the start pulse. After reset the
  stored default is 16; well-behaved hosts always SET_NLEN explicitly.
- READ_OUT and READ_CYCLES while busy: NAK at the command byte, no row byte
  consumed (2026-09-18, review finding L14). A mid-run READ_OUT would return
  a mix of old and new rows and a mid-run READ_CYCLES a running counter;
  poll STATUS until done first. fpga/host/attn_host.py raises on the NAK
  rather than mis-parsing it as data. Verified in simulation:
  tb/fpga_uart/test_fpga_uart.py's test_set_nlen_invalid_nak and
  test_read_while_busy_nak (added 2026-09-18, not yet run).
- UART framing error: the byte is dropped before the protocol FSM sees it,
  which desynchronizes any in-flight multi-byte command. A framing error
  does not always mean silence, though: if the offending low period
  outlasts one full failed-attempt window (section 6.3.3's start + 8 data
  cells + stop-vote cycles), uart_rx can start a SECOND attempt while the
  line is still low and this time read a legitimate (framing-valid) byte
  once the line returns to idle mid-attempt -- typically all-1s (0xFF), an
  unknown command, so the device transmits an UNSOLICITED NAK (0x3F) the
  host never asked for. This is a real bench symptom: some USB-UART bridges
  assert a BREAK condition on port open/close that looks exactly like this
  to uart_rx. Hosts must be prepared to see and discard a stray 0x3F that
  does not correspond to anything they sent; fpga/host/attn_host.py's
  SerialLink drains the RX buffer on connect for this reason (see below).
  Verified in simulation: tb/fpga_uart/test_fpga_uart.py's
  test_framing_error_resilience.
- Resync procedure (host side, CORRECTED -- the original wording here
  under-specified the drain and was proven buggy by direct trace analysis):
  if responses stop making sense, send 18 PING bytes (0x50) -- 18 covers the
  longest possible in-flight payload (row + 16 data bytes + one command) --
  then DRAIN every response byte, with a read timeout, until the line goes
  quiet. Do NOT stop at the first 0xA5: an in-flight multi-byte command can
  still be mid-flight when the pings start, so the drained bytes can include
  an echo of that abandoned command followed by several more 0xA5 echoes
  from pings that landed as fresh commands afterward (up to roughly 11 of
  them for an 18-ping burst against a maximally-desynced LOAD_Q/K/V), and
  parse_status also reads 0xA5 as busy=1, so treating the first 0xA5 as the
  current status spins forever. Resync succeeds only if the LAST byte
  drained (after the line has gone quiet) is 0xA5. Warning, unconditional:
  the resync pings may be consumed as payload (0x50 is a legal row byte and
  a legal ACT data code) and corrupt loaded rows; reload ALL inputs after a
  resync, whether or not it "succeeded" quickly -- resync only recovers the
  command stream, never data that was mid-load when the desync happened.
  fpga/host/attn_host.py implements this as SerialLink.resync(); verified
  in simulation: tb/fpga_uart/test_fpga_uart.py's test_resync_after_desync.

Host flow for one inference: LOAD_Q/K/V for all n_len rows, SET_NLEN, RUN
(expect 0x52), poll STATUS until bit1 is set (bit0 back to 0), READ_OUT per
row, optionally READ_CYCLES, then compare bytes against model/attn.py
attn_fixed. That comparison script IS the hardware test (section 6.2).

Protocol FSM states (comments in fpga/attn_uart_top.sv name them
identically): P_CMD (await command), P_LROW/P_LDATA (load row index, then 16
write strobes into the sel/addr/wdata/we port), P_NLEN, P_OROW/P_OPIPE/
P_OSEND (readout; P_OPIPE is the one dead cycle that matches rd_data's
registered 1-cycle latency), P_CSEND (4 cycle_count bytes), P_SEND (single
response byte). All responses go through uart_tx's valid/ready handshake, so
the FSM stalls, never drops, when the line is slower than the state machine.

#### 6.3.5 tile_runner stimulus and expected accumulators

tile_runner plays exactly one 16-cycle Q/K stream into matmul_tile with clr
asserted on the first cycle (the 8.1 contract: clr=1,en=1 starts a new tile
with no dead cycle), then parks in a done state with the accumulators
readable in place (output-stationary, nothing to drain).

Constants (ACT codes, chosen so the dot products are hand-checkable and one
row exercises sign):
- Q row i is constant over d: codes +1, +2, +3, -4 for rows 0..3
  (q_flat = 0xFC030201 every cycle).
- K row j at element d: code (j+1)*(d+1), d = 0..15 (a 16-entry case ROM).

mac semantics (docs/uarch.md 8.1/3.2): acc(i,j) accumulates the exact code
product, so acc_code(i,j) = sum_d q_i * (j+1)*(d+1) = q_i * (j+1) * 136,
since sum(1..16) = 136. SACC is Q11.12: real value = code / 4096. Expected
acc_flat, element (i,j) at acc_flat[24*(4*i+j) +: 24]:

| Q row i (code) | j=0 | j=1 | j=2 | j=3 |
|----------------|-----|-----|-----|-----|
| 0 (+1) | 136 = 0x000088 | 272 = 0x000110 | 408 = 0x000198 | 544 = 0x000220 |
| 1 (+2) | 272 = 0x000110 | 544 = 0x000220 | 816 = 0x000330 | 1088 = 0x000440 |
| 2 (+3) | 408 = 0x000198 | 816 = 0x000330 | 1224 = 0x0004C8 | 1632 = 0x000660 |
| 3 (-4) | -544 = 0xFFFDE0 | -1088 = 0xFFFBC0 | -1632 = 0xFFF9A0 | -2176 = 0xFFF780 |

On the ILA, trigger on done rising and read acc_flat against this table.
go is rising-edge detected inside tile_runner, so a VIO level toggle runs
the playback exactly once; clr (in idle/done) zeroes the accumulators via
the tile's own clr=1,en=0 contract and drops done.

#### 6.3.6 What has been checked, and what has not

Checked in the sandbox (commands and exit codes recorded with the change):
verilator --lint-only -Wall with each fpga top elaborating against rtl/;
yosys generic elaboration (hierarchy/proc/opt/check -assert) on both tops
with a $_DLATCH_ grep; verible-verilog-lint on fpga/.

Also checked now, in simulation (fixed seed, COCOTB_RANDOM_SEED=1 and 7,
exit 0 both): cocotb testbenches exist for BOTH fpga/ tops.
tb/fpga_uart (attn_uart_top around the full, unmodified attention_top; 9
tests at the last run, 11 after the 2026-09-18 additions which are not yet
run; ClksPerBit=16 sim-speed override, see that Makefile) covers PING,
LOAD_Q/K/V, SET_NLEN, RUN, STATUS, READ_OUT, and READ_CYCLES bit-exactly
against model/attn.py attn_fixed; NAK-on-unknown-command; NAK-on-RUN-while-
busy; NAK-on-LOAD-while-busy (rejected at the command byte, FSM proven
still in the command state, in-flight run proven uncorrupted); UART
framing-error resilience including the spurious-NAK-on-break case (6.3.4);
resync after a deliberately abandoned frame (6.3.4); and reset recovery
both mid-run and literally mid-UART-byte. A set-based check over 13 command
classes fails the run if any protocol command class was never exercised.
tb/fpga_tile (tile_runner) has 1 directed test: acc_flat checked against
both the documented 6.3.5 table and an independent dot-product computation.
fpga/host/attn_host.py's own encode/decode logic (including the resync and
RX-drain helpers) is covered offline by
`python3 fpga/host/attn_host.py --selftest` (exit 0, no hardware, no
pyserial needed) -- the same frame-builder/parser functions the cocotb
tests import and drive bit-banged over simulated uart_rx/uart_tx.

NOT done: no Vivado synthesis, no board, and none of the above ran against
a real pyserial link or the board's real UART timing (the cocotb TBs
bit-bang the wire in simulation with a reduced ClksPerBit purely for sim
speed, not the board's 868 at the 115200/100MHz defaults). All hardware
claims remain PENDING-HARDWARE; section 10 governs what may be recorded
where.

## 7. Synthesis, implementation, bitstream

GUI path: Run Synthesis > Run Implementation > Generate Bitstream (each
prompts the next). Tcl console equivalent:

```tcl
launch_runs synth_1 -jobs 8; wait_on_runs synth_1
launch_runs impl_1 -jobs 8;  wait_on_runs impl_1
launch_runs impl_1 -to_step write_bitstream -jobs 8; wait_on_runs impl_1
```

Check AFTER synthesis, before going further:
- Messages window: zero critical warnings you cannot explain. Especially
  hunt "inferred latch" (should be impossible; our lint gate bans them) and
  "multi-driven net".
- Utilization report: sanity-check against the section 3 estimates.

## 8. Reading timing (Fmax)

Open Implemented Design > Report Timing Summary. The one number that
matters: WNS (worst negative slack) under Setup.
- WNS >= 0: you met 100 MHz. The achievable Fmax estimate is
  1 / (10 ns - WNS). Quote it as "met 100 MHz with X ns setup slack on
  XC7A35T-1 (Vivado report_timing_summary)".
- WNS < 0: you failed 100 MHz. Two designed-in fixes, in order:
  1. For the softmax path: the registered-ROM pipelining is already
     IMPLEMENTED as the PIPE_ROM parameter (docs/uarch.md 8.2.1, verified in
     Phase 4). Rebuild with PIPE_ROM=1 on the online_softmax instance
     (out_valid latency 2; on sky130 tt it roughly halved the critical path,
     38.5 to 76.9 MHz; Artix-7 numbers will differ but the cut is the same).
     Note attention_top instantiates the default 0, so this means editing
     the instantiation for the FPGA build only, not the verified core.
  2. Slow the clock with a Clocking Wizard MMCM: IP Catalog > Clocking
     Wizard > clk_in1 100 MHz, one output clk_out1 at the target (50 or 25
     MHz), Reset type Active High. Instantiate it in the wrapper between
     the pin and the design clock, move create_clock onto the pin only
     (the wizard's output clocks are auto-derived: use
     get_clocks -of_objects after implementation to confirm), and hold the
     design in reset until the wizard's locked output is high. Divide
     first, optimize later: a slow correct board beats a fast dead one.
- Also glance at hold (WHS >= 0; router fixes hold automatically almost
  always) and the unconstrained-paths section (should list nothing you care
  about).

Claim discipline: an FPGA timing report is still a TOOL result. "Runs at 100
MHz on the board" additionally requires the design to actually function on
hardware at that clock (section 9). Both go in the same EVIDENCE row.

## 9. Programming and bring-up

Program: open Hardware Manager > Open Target > Auto Connect (board plugged
in, power switch ON, driver installed automatically by Vivado) > Program
Device > select the .bit. The DONE LED lights when configuration succeeds.

### Debugging by symptom

| Symptom | Likely cause, in order |
|---------|------------------------|
| Hardware Manager sees no target | Board off, cable is power-only micro-USB, or Linux udev permissions (install Digilent cable drivers / add udev rules) |
| Programming succeeds, DONE dark | Wrong part selected; CFGBVS/CONFIG_VOLTAGE lines missing |
| Design totally dead, heartbeat LED off | Clock not toggling (wrong pin, W5 typo), or reset stuck: check the button polarity and your synchronizer |
| ILA never triggers | Trigger condition wrong, or clr/en never asserted: probe the FSM state too, trigger on state changes |
| ILA shows garbage/X-like values | Reset never released, ROM include misconfigured (softmax builds), or you probed pre-synth names that got renamed: use (* mark_debug = "true" *) on nets you must keep |
| UART prints garbage | Baud divisor arithmetic (868, not 867), missing 2-FF synchronizer on uart_rx, little-endian byte order on the 4-byte cycle count |
| Works in sim, wrong numbers on board | Uninitialized RAM/regs (Verilator is 2-state and forgiving; hardware is not: check every FF has reset), a real CDC (button/UART inputs not synchronized), or timing failure you ignored |
| Random wrong answers, temperature/touch dependent | You ignored WNS < 0. Fix timing; never ship a failing-timing bitstream as "working" |

### First-silicon checklist (order matters)
1. Heartbeat LED blinks (clock + reset alive).
2. VIO writes reach the DUT (read them back on ILA).
3. One hand-computed 16-cycle dot product matches model/attn.py.
4. 100 random vectors from the host script match (UART path).
5. Save: ILA waveform screenshot, timing summary, utilization report, a
   photo/video of the board running the host script.

## 10. What counts as evidence (the wall stays up)

When and only when step 9 passes on the physical board, append to
EVIDENCE.md something like:

| fpga-bringup-matmul_tile | tile computes correct dot products on the Nexys A7-100T at 100 MHz | PASS | host script vs model/attn.py, N vectors; Vivado timing summary WNS=+X ns; photos/ILA captures in docs/bench/ | 0 |

Until that row exists, everything in this file is a plan and no FPGA claim
may appear in docs/guide.md or a resume bullet. `make audit-guide` enforces
this for the claim documents.
