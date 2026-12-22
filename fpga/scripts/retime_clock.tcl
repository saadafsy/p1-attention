# Same routed design at other clocks: only the MMCM output divider changes, so
# placement and routing are identical at every frequency. Timing is reported,
# not enforced: this is for measuring the board limit (fpga/scripts/fmax.py).
#   vivado -mode batch -source fpga/scripts/retime_clock.tcl -tclargs <routed.dcp> <out_dir> <out_div> ...
if {$argc < 3} { puts "usage: retime_clock.tcl <routed.dcp> <out_dir> <out_div> ..."; exit 1 }
set out [lindex $argv 1]
file mkdir $out
open_checkpoint [lindex $argv 0]
report_power -file $out/power.rpt
set mmcm [get_cells u_mmcm]
set f [open $out/tool_timing.txt w]
foreach d [lrange $argv 2 end] {
  set_property CLKOUT0_DIVIDE_F $d $mmcm
  set wns [get_property SLACK [get_timing_paths -max_paths 1 -nworst 1 -setup]]
  puts $f "$d $wns"
  flush $f
  write_bitstream -force $out/div$d.bit
}
close $f
exit 0
