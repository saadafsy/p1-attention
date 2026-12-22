#!/usr/bin/env python3
"""Measure how fast one routed design runs on the board.

Takes the bitstreams of fpga/scripts/retime_clock.tcl (same placement and
routing, only the MMCM divider differs), loads each one, slowest first, and runs
attn_host.py on random inputs. The UART divider is fixed in the design, so the
baud rate scales with the clock. Stops after two failing clocks in a row.
Usage (repo root, Vivado on PATH):
  python3 fpga/scripts/fmax.py --port /dev/ttyUSB1 --bits build/fpga/fmax --base-div 16 --base-hz 62500000
Writes <bits>/fmax.csv. Results hold for this board at room temperature; the
clock to quote as signed off is the one that meets timing in Vivado.
"""
import argparse
import csv
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
RUNS = [(4, 1), (4, 2), (16, 1), (16, 2), (16, 3), (64, 7), (64, 11), (64, 12), (64, 13)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", required=True)
    ap.add_argument("--bits", type=pathlib.Path, required=True)
    ap.add_argument("--base-div", type=float, default=16.0, help="MMCM divider the design was built with")
    ap.add_argument("--base-hz", type=int, default=62_500_000, help="CLK_HZ the design was built with")
    ap.add_argument("--vivado", default="vivado")
    a = ap.parse_args()
    clks_per_bit = a.base_hz // 115200
    rows, bad_in_a_row = [], 0
    for line in (a.bits / "tool_timing.txt").read_text().splitlines():
        div, wns = line.split()
        hz = a.base_hz * a.base_div / float(div)
        prog = subprocess.run([a.vivado, "-mode", "batch", "-nojournal", "-nolog", "-source",
                               str(ROOT / "fpga/scripts/program.tcl"), "-tclargs", (a.bits / f"div{div}.bit").as_posix()],
                              capture_output=True, text=True, timeout=300)
        if prog.returncode:
            sys.exit(f"programming div{div}.bit failed:\n{prog.stdout[-1500:]}")
        ok, first = 0, ""
        for n, seed in RUNS:
            try:
                r = subprocess.run([sys.executable, str(ROOT / "fpga/host/attn_host.py"), "--port", a.port,
                                    "--baud", str(round(hz / clks_per_bit)), "--n", str(n), "--seed", str(seed)],
                                   capture_output=True, text=True, timeout=60)
                good, why = r.returncode == 0, (r.stderr.strip().splitlines() or [""])[-1]
            except subprocess.TimeoutExpired:
                good, why = False, "timeout"
            ok += good
            if not good and not first:
                first = f"n={n} seed={seed}: {why[:80]}"
        rows.append({"mhz": round(hz / 1e6, 2), "tool_wns_ns": wns, "runs_passed": ok, "runs": len(RUNS), "first_failure": first})
        print(f"{hz / 1e6:7.2f} MHz  tool WNS {wns:>7} ns  {ok}/{len(RUNS)} runs pass  {first}", flush=True)
        bad_in_a_row = 0 if ok == len(RUNS) else bad_in_a_row + 1
        if bad_in_a_row == 2:
            break
    with open(a.bits / "fmax.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    best = 0
    for r in rows:
        if r["runs_passed"] != r["runs"]:
            break
        best = r["mhz"]
    print(f"fastest clock with every run passing at it and at every slower step: {best} MHz")


if __name__ == "__main__":
    main()
