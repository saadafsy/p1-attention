# Nexys A7-100T bring-up checklist

Board: Digilent Nexys A7-100T (XC7A100T-1CSG324C, 240 DSP48, 135 BRAM36).
Nothing here has been run on the board yet; every step below is a gate to
fill in and then record in EVIDENCE.md (see docs/phase6_fpga_guide.md section 0).

## Before the board arrives on the bench

1. Constraints: `fpga/nexys_a7_100t.xdc`. Pins were checked against Digilent's
   Nexys-A7-100T-Master.xdc (E3 clock, N17 reset, C4 UART in, D4 UART out,
   H17 and K15 LEDs). Part: `xc7a100tcsg324-1`.
2. Build without hardware: `make -C fpga bitstream F_MHZ=62.5` (Vivado) or
   `bash fpga/openxc7/build.sh` (open source).
   The Vivado build refuses a bitstream with negative slack and checks that
   the four exp ROMs map to block RAM.
3. Both builds are tool results only: "implemented in Vivado / openXC7, not
   run on a board".

## At the bench

1. USB cable (micro-USB) to the PROG/UART port; the JP1 mode jumper per Digilent's reference
   manual (JTAG position for SRAM loads; confirm on the board).
2. Program: Vivado `make -C fpga program`, or open source
   `make -C fpga program-oxc7` (openFPGALoader board `nexys_a7_100`). From WSL
   the USB device must be attached with usbipd-win, or run openFPGALoader
   from Windows.
3. Serial port: the board shows two FTDI interfaces; JTAG is the first, the
   UART the second (Linux `/dev/ttyUSB1`, Windows the higher COM port).
   Pass it as `PORT=...`.
4. Heartbeat: LED0 blinks about 1 Hz, LED1 (MMCM locked) is on.
5. `make -C fpga hw-test PORT=...` compares every byte against model/attn.py.
6. `make -C fpga sweep` for the clock sweep; the last PASS row is the measured
   maximum, to be recorded as a new EVIDENCE row (board, part, Vivado version,
   utilization, sweep.csv).

## Board facts

| | Nexys A7-100T |
|---|---|
| Part | xc7a100tcsg324-1 |
| DSP48 / BRAM36 / LUT | 240 / 135 / 63,400 |
| UART pins (FPGA in / out) | C4 / D4 |
| Reset button | N17 (BTNC) |
| Switches 8, 9 | LVCMOS18 (not used by P1) |
| openFPGALoader board | nexys_a7_100 |

Speed grade is -1. The XC7A35T result in EVIDENCE.md (62.5 MHz in Vivado) is
a first guess for this part, not a result; the 100T has more routing room.
