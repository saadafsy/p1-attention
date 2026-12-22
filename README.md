# p1-attention: a fixed-point streaming attention engine in SystemVerilog

[![CI](https://github.com/saadafsy/p1-attention/actions/workflows/ci.yml/badge.svg)](https://github.com/saadafsy/p1-attention/actions/workflows/ci.yml)

One attention head (D = 16, N up to 64) in integer hardware. A 4x4 tile
computes Q.K^T, four online-softmax lanes keep a running max and
denominator per query row (the FlashAttention recurrence, so the N x N
score matrix is never stored), a 16-column datapath accumulates the
weighted V rows, and a divider bank produces the int8 (Q1.6) output.
Every result is bit-exact against a golden model.

<p align="center"><img src="docs/img/nexys_a7_board.jpg" width="520" alt="Nexys A7-100T running the attention engine, with its Vivado layout on the laptop behind it"></p>
<p align="center"><sub>The engine running on a Nexys A7-100T. On the screen: the same design placed by Vivado, coloured by block.</sub></p>

| Whole engine with four SRAM macros | Online softmax | 4x4 MAC tile |
|:---:|:---:|:---:|
| ![attention_top layout](docs/img/layout_attention_top_sram.png) | ![online_softmax layout](docs/img/layout_online_softmax.png) | ![matmul_tile layout](docs/img/layout_matmul_tile.png) |
| 143k cells, 2.5 x 2.3 mm, 79.4 MHz | 117.9 MHz | 142.2 MHz |

<sub>sky130 layouts from OpenROAD after routing, 0 DRC. Placed and routed only; not taped out.</sub>

![attention_top block diagram](docs/img/attention_top_block.svg)

## Results

| | |
|---|---|
| Accuracy | every output within 1 LSB of float64 attention; 93 to 98% exactly equal to the rounded float answer (scripts/accuracy.py) |
| Throughput | 19.9 MAC/cycle at N = 64 (62% of the 32 MAC units), 6593 cycles per inference |
| Timing, sky130 (pre-layout STA, 10 ns target) | whole engine about 94 MHz (-0.62 ns); online_softmax 100 MHz (+0.51 ns); MAC tile +3.4 ns |
| Place and route, sky130 (OpenROAD) | online_softmax 117.9 MHz and matmul_tile 142.2 MHz signoff (10 ns), 0 DRC, 0 antenna, 0 slew/cap; whole engine with 4 OpenRAM SRAM macros (143k cells, 2.5 x 2.3 mm) closes at 12.6 ns (79.4 MHz) with 0 DRC and a clean power grid, limited by the macros' half-cycle read, see [pd/README.md](pd/README.md) |
| SRAM macros | macro-backed memory proven equivalent to the flop RAM in simulation (unit compare and the full engine suite, 11/11) |
| FPGA (Nexys A7-100T) | Vivado 2026.1: timing met at 62.5 MHz (+0.27 ns), 0 DRC errors, bitstream written; 10.2k LUTs (16%), 5.1k FFs, 52 of 240 DSP48, 7 BRAM tiles. Checked on the board at 62.5 MHz (`hw-nexys_a7-20261222`); the same placement still gives correct results at 142.9 MHz on this board at room temperature (`hw-fmax-nexys_a7-20261222`). Vivado estimates 0.29 W on-chip (not measured). Misses at 80 MHz (-1.01 ns) and 100 MHz (-3.41 ns). Open-source openXC7 route: 90.75 MHz by nextpnr's timing model ([fpga/openxc7/README.md](fpga/openxc7/README.md)) |
| Speedup in a SoC | 22.3x faster end to end than optimized C on an RV32IM core at N = 64 (10.6x at N = 16), same outputs, timed on the Nexys A7 in [the RISC-V SoC](https://github.com/saadafsy/p2-riscv-soc) that hosts this engine; 88% of the accelerator time is moving data over AXI4-Lite |
| Against a laptop CPU | one head (N = 64) in 83 us at the 79.4 MHz sky130 clock, the same time as float32 code on one Ryzen AI 9 core (76 to 88 us), at about 1/50 of the clock ([docs/benchmark.md](docs/benchmark.md)) |
| Verification | cocotb vs the golden model for every module, line + functional coverage gates, SymbiYosys proofs, gate-level simulation of the sky130 netlists, a UVM environment for the tile |

Details and caveats (what the STA does and does not model, I/O cost, how
each number is regenerated): [docs/benchmark.md](docs/benchmark.md).

| Accuracy against float64 | Throughput |
|:---:|:---:|
| ![error histogram against float64](docs/img/accuracy_hist.png) | ![MAC per cycle against N](docs/img/throughput.png) |
| every output within 0.72 LSB at N = 64 (the bit-exact model the RTL matches) | 19.9 MAC/cycle at N = 64 from the cycle formula |

| Placed on the Nexys A7-100T by Vivado | Drain overlaps compute |
|:---:|:---:|
| ![FPGA floorplan coloured by block](docs/img/fpga_floorplan_nexys_a7.png) | ![timing diagram of the drain window](docs/img/drain_overlap.png) |
| slices, DSPs and block RAMs coloured by the block that uses them (scripts/fpga_floorplan.tcl/.py) | block kb-1 drains while block kb computes; no dead cycle at the block edge |

The engine runs on a Nexys A7-100T at 62.5 MHz: 28 runs with random inputs
(N = 4 to 64), 6,912 output bytes, all equal to the golden model, with the
cycle counts the formula predicts (row `hw-nexys_a7-20261222`).

To find the real limit, `fpga/scripts/fmax.py` steps the clock of that same
routed design. All runs pass up to 142.9 MHz, including a longer run of 57
inputs (33,728 bytes), and it fails at 153.8 MHz (row `hw-fmax-nexys_a7-20261222`).
That is one board at room temperature, so 62.5 MHz stays the signed-off clock.
Vivado's worst path at 62.5 MHz is the reset net (4,164 pins, 14.6 ns of
routing); the worst path in the datapath is 13.9 ns, from the K memory through
the MAC tile. Power is a Vivado estimate only.

## Design points worth reading

- Numerics: six rounding sites and four saturation sites, every width
  derived ([docs/uarch.md](docs/uarch.md) sections 2 to 7).
- One exp lookup per element: m_new is either m or s, so one of the two
  LUT arguments is always 0 and a single subtractor gives the new max, the
  index and which output gets it (uarch 8.4, proven equivalent in formal).
- Timing work: what limited the clock at each step and what fixed it
  (uarch 8.4, docs/benchmark.md "History").

## Run it

Needs verilator, verible, cocotb 2.x, yosys and sby (OSS CAD Suite), plus
the sky130 liberty for the timing targets (`LIB=...`).

```
make model-check                       # golden models agree, LUT pinned
make verify MODULE=online_softmax      # lint, sim vs golden, coverage, synth check, formal
make verify MODULE=attention_top
make sta-top                           # whole-engine sky130 timing summary
bash pd/run_orfs.sh online_softmax     # place and route (Docker, openroad/orfs)
python3 scripts/accuracy.py            # accuracy vs float64 + throughput table
python3 scripts/plots.py               # the accuracy and throughput charts in docs/img
bash scripts/fpga_resources.sh         # Artix-7 resource count
```

## Repo map

```
rtl/       design: mac_unit, matmul_tile, online_softmax, exp_lut_1p, sync_ram, attention_top
model/     bit-exact golden model (Python and C++) and the exp LUT
tb/        cocotb testbenches per module, gate-level sim, UVM env, VHDL cross-check
formal/    SymbiYosys setups
pd/        OpenROAD place-and-route configs (blocks and the SRAM-macro engine)
fpga/      Nexys A7-100T top, UART protocol wrapper, host script, Vivado scripts
scripts/   gates (coverage, claim audit), STA flow, accuracy, resource count
docs/      uarch.md (spec), benchmark.md, guide.md (long walkthrough), design_rules.md
EVIDENCE.md  every result and the command that produced it
```
