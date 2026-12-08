# FPGA build/program/test: make -C fpga <target>.
# Needs Vivado on PATH and, from `program` on, the board on USB.
#   bitstream  build at F_MHZ (fails on negative slack or non-BRAM exp ROMs)
#   program    load the F_MHZ bitstream over JTAG (Vivado)
#   program-oxc7  load the openXC7 bitstream over JTAG (openFPGALoader, no Vivado)
#   hw-test    host test against model/attn.py on PORT
#   sweep      rebuild/program/test at each FREQS -> build/fpga/sweep.csv
#   hw-gate    all of the above
SHELL := /bin/bash
.SHELLFLAGS := -o pipefail -c
ROOT := $(abspath ..)
F_MHZ ?= 100
PORT ?= /dev/ttyUSB1
FREQS ?= 50,75,100,110,125
N ?= 16
OUT := $(ROOT)/build/fpga/f$(F_MHZ)
# VCO fixed at 1000 MHz: out_div = 1000 / F_MHZ, clk_hz = F_MHZ * 1e6
OUT_DIV := $(shell python3 -c "print(1000/$(F_MHZ))")
CLK_HZ := $(shell python3 -c "print(int($(F_MHZ)*1000000))")

.PHONY: bitstream program program-oxc7 hw-test sweep hw-gate clean

bitstream:
	cd $(ROOT) && vivado -mode batch -source fpga/scripts/build.tcl -tclargs $(OUT) 10 1 $(OUT_DIV) $(CLK_HZ)

program:
	cd $(ROOT) && vivado -mode batch -source fpga/scripts/program.tcl -tclargs $(OUT)/nexys_a7_top.bit

# Open-source route: program the openXC7 bitstream (build it first with
# bash fpga/openxc7/build.sh) with openFPGALoader. SRAM only, lost on power-off.
OXC7_BIT ?= $(ROOT)/build/openxc7/nexys_a7_top.bit
program-oxc7:
	openFPGALoader -b nexys_a7_100 $(OXC7_BIT)

hw-test:
	cd $(ROOT) && python3 fpga/host/attn_host.py --port $(PORT) --n $(N) --seed 1
	cd $(ROOT) && python3 fpga/host/attn_host.py --port $(PORT) --n 64 --seed 7

sweep:
	cd $(ROOT) && python3 fpga/scripts/sweep.py --port $(PORT) --freqs $(FREQS) --n $(N)

hw-gate: bitstream program hw-test sweep
	@echo "FPGA HW GATE: bitstream built, board programmed, golden compare passed on hardware, sweep table at $(ROOT)/build/fpga/sweep.csv"
	@echo "Now: fill docs/phase6_fpga_guide.md section 0 and append the EVIDENCE.md row (Vivado version, utilization, sweep table, measured max)"

clean:
	rm -rf $(ROOT)/build/fpga
