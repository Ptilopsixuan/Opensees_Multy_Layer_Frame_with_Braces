# Nine actual story parameter sets: activation, recentering and PT fracture.
set modelDir [file normalize [file join [file dirname [info script]] ..]]
source [file join $modelDir TCL function.tcl]
source [file join $modelDir TCL 0.parameters.tcl]
source [file join $modelDir TCL 3.tsc.tcl]
set outputDir [file join $modelDir output tests tsc_flag]
file mkdir $outputDir
set numberingFile [open [file join $outputDir numbering.csv] w]
csvRow $numberingFile {category tag owner role details}
array set usedTags {}
array unset tscMaterials
wipe
model BasicBuilder -ndm 1 -ndf 1

# An unloaded elastic fixture supplies one free equation. All brace actuators
# have prescribed displacement, including after their tangent becomes zero.
node 1 0
node 2 1
fix 1 1
uniaxialMaterial Elastic 99991 1
element truss 99991 1 2 1 99991
set fixtures {}
set fractureTarget 0.0
for {set i 0} {$i < $layer} {incr i} {
    set h [lindex $storyHeights $i]
    set L [expr {hypot($h,$Width)-2*[lindex $rigidBrace $i]}]
    set tag [expr {20112+100*$i}]
    set lower [expr {100*$i+101}]
    set upper [expr {$lower+1}]
    node $lower 0
    node $upper $L
    fix $lower 1
    lassign [make_tsc [lindex $braceYieldForces $i] $tag $L $h [expr {atan2($h,$Width)}]] area material
    element truss $tag $lower $upper $area $material
    lappend fixtures [list $tag $upper $L]
    set fractureTarget [expr {max($fractureTarget,1.05*[dict get $tscMaterials($tag) fracture])}]
}
writeTscMaterialInfo [file join $outputDir tsc_material_info.csv]
timeSeries Linear 99992
pattern Plain 99992 99992 {
    foreach fixture $fixtures {
        lassign $fixture tag upper L
        sp $upper 1 $L
    }
}
constraints Transformation
numberer RCM
system BandGeneral
test NormDispIncr 1e-10 50 0
algorithm Newton
integrator LoadControl 0.000025
analysis Static
set imposedStrain 0.0
set response [open [file join $outputDir component_checks.csv] w]
csvRow $response {stage element strain force_N expected_force_N}

proc advance {strain stage {centered 1}} {
    global imposedStrain fixtures tscMaterials response
    while {abs($strain-$imposedStrain) > 1e-12} {
        set increment [expr {max(-0.000025,min(0.000025,$strain-$imposedStrain))}]
        integrator LoadControl $increment
        if {[analyze 1] != 0} {error "TSC fixture failed at $stage"}
        set imposedStrain [expr {$imposedStrain+$increment}]
        if {$centered} {
            foreach fixture $fixtures {
                lassign $fixture tag upper L
                set deformation [expr {[nodeDisp $upper 1]/$L}]
                set force [lindex [eleResponse $tag axialForce] 0]
                if {$force*$deformation < -1e-6} {error "TSC $tag has force opposite to strain before fracture"}
            }
        }
    }
    foreach fixture $fixtures {
        lassign $fixture tag upper L
        set data $tscMaterials($tag)
        set force [lindex [eleResponse $tag axialForce] 0]
        set sign [expr {$strain < 0 ? -1.0 : 1.0}]
        switch $stage {
            elastic {set expected [expr {[dict get $data k1]*$strain}]}
            positive_peak - negative_peak {set expected [expr {$sign*([dict get $data Fy]+[dict get $data k2]*(abs($strain)-[dict get $data ey]))}]}
            positive_unload - negative_unload {set expected [expr {$sign*([dict get $data Fy]+[dict get $data k2]*(abs($strain)-[dict get $data ey])-[dict get $data actualSpacing])}]}
            first_origin - second_origin {set expected 0.0}
            fracture - reload_after_fracture {set expected [dict get $data Ffri]}
            reverse_after_fracture {set expected [expr {-[dict get $data Ffri]}]}
            default {error "Unknown stage $stage"}
        }
        csvRow $response [list $stage $tag [expr {[nodeDisp $upper 1]/$L}] $force $expected]
        if {abs($force-$expected) > 0.01} {error "TSC $tag at $stage: $force != $expected N"}
    }
}
set ey [dict get $tscMaterials(20112) ey]
advance [expr {0.5*$ey}] elastic
advance 0.01 positive_peak
advance 0.005 positive_unload
advance 0 first_origin
advance -0.01 negative_peak
advance -0.005 negative_unload
advance 0 second_origin
advance $fractureTarget fracture 0
advance 0.005 reverse_after_fracture 0
advance 0.01 reload_after_fracture 0
close $response
close $numberingFile
puts "PASS TSC nine-story parameters: activation, branch spacing, origin and surviving friction after fracture"
wipe
exit 0
