# p1-attention

[![CI](https://github.com/saadafsy/p1-attention/actions/workflows/ci.yml/badge.svg)](https://github.com/saadafsy/p1-attention/actions/workflows/ci.yml)

A transformer attention head in SystemVerilog. It takes int8 Q, K and V
(16 wide, up to 64 tokens) and streams out the softmax-weighted result without
ever storing the N x N score matrix, using the running-max trick from
FlashAttention.

It runs on a Nexys A7-100T FPGA and has been through place and route on sky130.

<p align="center"><img src="docs/img/nexys_a7_board.jpg" width="480" alt="Nexys A7-100T running the design, with the Vivado layout on the laptop behind it"></p>

## How it works

![block diagram](docs/img/attention_top_block.svg)

A 4x4 MAC tile computes the scores one block at a time. Four softmax lanes keep
a running max and denominator for each query. When a new max shows up, the old
sum is scaled down instead of starting over, so each score is used once and
thrown away. The weighted V rows build up in 16 accumulators, and a set of
dividers normalizes them at the end.

One inference at N = 64 takes 6593 cycles. The number formats and pipeline are
written up in [docs/uarch.md](docs/uarch.md).

## Results

| | |
|---|---|
| Throughput | 19.9 MAC/cycle at N = 64 |
| Accuracy | within 1 LSB of float64 |
| FPGA clock | 62.5 MHz in Vivado, works up to 143 MHz on my board |
| FPGA area | 10.2k LUTs, 5.1k FFs, 52 DSPs, 7 BRAMs |
| sky130, full engine | 79.4 MHz, 143k cells + 4 SRAM macros, 2.5 x 2.3 mm |
| sky130, softmax alone | 117.9 MHz |
| sky130, MAC tile alone | 142.2 MHz |

Hooked up to [my RISC-V SoC](https://github.com/saadafsy/p2-riscv-soc) on the
same board, it is 22x faster than optimized C running on the core. Most of the
remaining time goes to moving data over AXI4-Lite.

| Full engine | Softmax | MAC tile |
|:---:|:---:|:---:|
| ![full engine layout](docs/img/layout_attention_top_sram.png) | ![softmax layout](docs/img/layout_online_softmax.png) | ![MAC tile layout](docs/img/layout_matmul_tile.png) |

These are routed layouts from OpenROAD with no DRC errors, not taped out. The
full engine is held back by the SRAM macros, which only give half
a cycle to read ([pd/README.md](pd/README.md)).

More numbers, including a comparison with a laptop CPU, are in
[docs/benchmark.md](docs/benchmark.md).

## Verification

Each module is tested in cocotb against a Python model that has to match bit for
bit. There are also SymbiYosys proofs, gate-level simulation of the sky130
netlists, and a small UVM environment for the MAC tile. On the FPGA, a host
script sends random inputs over UART and compares every output byte with the
same model.

## Running it

You need Verilator, Verible, cocotb 2.x, Yosys and SymbiYosys. The
[OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build) covers most of
that.

```
make model-check                    # check the Python and C++ models agree
make verify MODULE=attention_top    # lint, simulation, coverage, synthesis, formal
make sta-top LIB=<sky130 .lib>      # sky130 timing
bash pd/run_orfs.sh online_softmax  # place and route, needs Docker
```

For the board, with Vivado on your PATH:

```
make -C fpga bitstream
make -C fpga program
make -C fpga hw-test PORT=/dev/ttyUSB1
```

## Layout

```
rtl/      the design
model/    Python and C++ models, exp lookup table
tb/       cocotb, UVM and gate-level tests
formal/   SymbiYosys
pd/       OpenROAD
fpga/     Nexys A7 top level, host script, Vivado scripts
docs/     design spec and benchmarks
```

[EVIDENCE.md](EVIDENCE.md) lists the command behind each result.
