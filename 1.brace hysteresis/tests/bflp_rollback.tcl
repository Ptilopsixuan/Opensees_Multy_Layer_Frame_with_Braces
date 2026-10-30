# Run after the complete-cycle test or directly with OpenSeesChuckv2.exe.
set here [file dirname [file normalize [info script]]]
set braceType bflp
set bflpFormulation explicit
set targetYieldForce 700000.0
set outputRoot [expr {[llength $argv] ? [file normalize [lindex $argv 0]] : [file normalize [file join $here ../../output/single_bflp_rollback]]}]
source [file join $here ../TCL/3.brace.tcl]
timeSeries Linear 1
pattern Plain 1 1 {load 104 1 0 0}
constraints Transformation
numberer RCM
system BandGeneral
test NormDispIncr 1e-7 200 0
algorithm NewtonLineSearch
integrator DisplacementControl 104 1 0.1
analysis Static
if {[analyze 20] != 0} {error "Rollback test initial loading failed"}
set before {}
foreach tag {3002 3005} {
    set data $bflpNetworks($tag)
    foreach ni [list [dict get $data lower] [dict get $data upper] [dict get $data a] [dict get $data b] [dict get $data proxy]] {
        lappend before [nodeDisp $ni 1] [nodeDisp $ni 2]
    }
    lappend before [lindex [eleResponse [dict get $data steel] material stressStrain] 1]
}
test NormDispIncr 1e-30 1 0
integrator DisplacementControl 104 1 10.0
set code [analyze 1]
if {$code == 0} {error "The intended failed step unexpectedly converged"}
set after {}
foreach tag {3002 3005} {
    set data $bflpNetworks($tag)
    foreach ni [list [dict get $data lower] [dict get $data upper] [dict get $data a] [dict get $data b] [dict get $data proxy]] {
        lappend after [nodeDisp $ni 1] [nodeDisp $ni 2]
    }
    lappend after [lindex [eleResponse [dict get $data steel] material stressStrain] 1]
}
foreach a $before b $after {
    if {abs($a-$b) > 1e-10} {error "Failed-step state mismatch: before=$a after=$b"}
}
test NormDispIncr 1e-7 200 0
integrator DisplacementControl 104 1 0.1
if {[analyze 1] != 0} {error "Analysis could not resume after rollback"}
puts "PASS single-story BFLP rollback and resume"
wipe
exit 0
