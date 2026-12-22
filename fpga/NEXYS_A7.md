# Nexys A7-100T bring-up checklist

Board: Digilent Nexys A7-100T (XC7A100T-1CSG324C, 240 DSP48, 135 BRAM36).
Run on the board on 2026-12-22 at 62.5 MHz: 28 of 28 runs match the golden
model (EVIDENCE row `hw-nexys_a7-20261222`). It passes up to
142.9 MHz and fails at 153.8 MHz on this board (row `hw-fmax-nexys_a7-20261222`).

## Before the board arrives on the bench

1. Constraints: `fpga/nexys_a7_100t.xdc`. Pins were checked against Digilent's
   Nexys-A7-100T-Master.xdc (E3 clock, N17 reset, C4 UART in, D4 UART out,
   H17 and K15 LEDs). Part: `xc7a100tcsg324-1`.
2. Build without hardware: `make -C fpga bitstream F_MHZ=62.5` (Vivado) or
   `bash fpga/openxc7/build.sh` (open source).
   The Vivado build refuses a bitstream with negative slack and checks that
   the four exp ROMs map to block RAM.
3. The openXC7 bitstream has not been loaded on the board, only the Vivado one.

## At the bench

1. USB cable (micro-USB) to the PROG/UART port. It powers the board too (JP3 on
   USB). JTAG loads work with JP1 in any position.
2. Program: Vivado `make -C fpga program`, or open source
   `make -C fpga program-oxc7` (openFPGALoader board `nexys_a7_100`). From WSL
   the USB device must be attached with usbipd-win, or run openFPGALoader
   from Windows.
3. Serial port: the board shows two FTDI interfaces; JTAG is the first, the
   UART the second (Linux `/dev/ttyUSB1`, Windows the higher COM port).
   Pass it as `PORT=...`.
4. Heartbeat: LED0 blinks about 1 Hz, LED1 (MMCM locked) is on.
5. `make -C fpga hw-test PORT=...` compares every byte against model/attn.py.
6. Clock limit: `make -C fpga sweep` rebuilds at each frequency and stops where
   Vivado misses timing. To go past that on one routed design, make the
   bitstreams with `fpga/scripts/retime_clock.tcl` and run
   `fpga/scripts/fmax.py`; the last PASS row of fmax.csv is the measured limit.

## Board facts

| | Nexys A7-100T |
|---|---|
| Part | xc7a100tcsg324-1 |
| DSP48 / BRAM36 / LUT | 240 / 135 / 63,400 |
| UART pins (FPGA in / out) | C4 / D4 |
| Reset button | N17 (BTNC) |
| Switches 8, 9 | LVCMOS18 (not used by P1) |
| openFPGALoader board | nexys_a7_100 |

Speed grade is -1. Vivado meets timing at 62.5 MHz (+0.274 ns) and misses at
80 MHz, so 62.5 MHz is the default build clock.
