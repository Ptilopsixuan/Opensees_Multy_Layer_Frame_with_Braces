# Physical checks for the explicit series assembly and failed-step rollback.
# Run from any directory: OpenSeesChuckv2.exe path/to/bflp_network.tcl
set scriptDir [file normalize [file join [file dirname [info script]] ../TCL]]
set outputDir [file normalize [file join $scriptDir ../../output/bflp_network_test]]
file mkdir $outputDir
source [file join $scriptDir function.tcl]
source [file join $scriptDir 0.parameters.tcl]
source [file join $scriptDir 3.bflp.tcl]
set braceType bflp
set bflpFormulation explicit
set numberingFile [open [file join $outputDir numbering.csv] w]
csvRow $numberingFile {category tag owner role details}
array set usedTags {}
set braceTags {}
set braceLengths {}
set braceInfoRows {}
array unset bflpNetworks
wipe
model BasicBuilder -ndm 3 -ndf 6
set L [expr {hypot(5490,9140)-900}]
set c [expr {9140/hypot(5490,9140)}]
set s [expr {5490/hypot(5490,9140)}]
node 1 0 0 0
node 2 [expr {$c*$L}] 0 [expr {$s*$L}]
fix 1 1 1 1 1 1 1
fix 2 0 1 1 1 1 1
set tag 20112
addBraceCore $tag 1 A 1 2 $L 5490 [expr {atan2(5490,9140)}] 1000000 before_gravity
set data $bflpNetworks($tag)
timeSeries Linear 1
pattern Plain 1 1 {load 2 1 0 0 0 0 0}
constraints Plain
numberer RCM
system UmfPack
test NormDispIncr 1e-8 100 0
algorithm NewtonLineSearch
integrator DisplacementControl 2 1 0.1
analysis Static
set maxBalance 0.0
set maxCompatibility 0.0
set history [open [file join $outputDir hysteresis.csv] w]
puts $history "deformation_mm,force_N"
foreach target {10 -10 20 -20 40 -40 80 -80 140 -140 0} {
    set target [expr {$target/$c}]
    while {abs($target-[nodeDisp 2 1]) > 1e-8} {
        set increment [expr {max(-0.25,min(0.25,$target-[nodeDisp 2 1]))}]
        integrator DisplacementControl 2 1 $increment
        if {[analyze 1] != 0} {error "Explicit BFLP cyclic loading failed"}
        set e5 [dict get $data ratchet]
        set e6 [dict get $data steel]
        set e8 [dict get $data bypass]
        set F5 [lindex [eleResponse $e5 axialForce] 0]
        set F6 [lindex [eleResponse $e6 axialForce] 0]
        set F8 [lindex [eleResponse $e8 axialForce] 0]
        set F [lindex [eleResponse $tag axialForce] 0]
        set maxBalance [expr {max($maxBalance,abs($F5-$F6),abs($F6+$F8-$F))}]
        set sum 0.0
        foreach e [list $e5 $e6 $tag] {set sum [expr {$sum+[lindex [eleResponse $e deformations] 0]}]}
        set deformation [braceDeformation $tag]
        set maxCompatibility [expr {max($maxCompatibility,abs($deformation-$sum))}]
        puts $history "$deformation,$F"
    }
}
close $history
if {$maxBalance > 0.01} {error "Internal force equilibrium error: $maxBalance N"}
# This executable prints scalar eleResponse values with six decimal places.
# Three rounded branch extensions can accumulate up to 1.5e-6 mm of error.
if {$maxCompatibility > 2e-6} {error "Series extension compatibility error: $maxCompatibility mm"}
set beforeDisp [nodeDisp 2 1]
set beforeSteel [lindex [eleResponse [dict get $data steel] material stressStrain] 1]
test NormDispIncr 1e-30 1 0
integrator LoadControl 1000000.0
set code [analyze 1]
if {$code == 0} {error "Rollback test did not generate the intended failed step"}
set afterSteel [lindex [eleResponse [dict get $data steel] material stressStrain] 1]
if {abs([nodeDisp 2 1]-$beforeDisp) > 1e-10 || abs($beforeSteel-$afterSteel) > 1e-10} {
    error "Explicit BFLP did not restore its node/material state after failure"
}
close $numberingFile
puts "PASS BFLP network: force_error=$maxBalance N extension_error=$maxCompatibility mm; failed-step state restored"
wipe
exit 0
