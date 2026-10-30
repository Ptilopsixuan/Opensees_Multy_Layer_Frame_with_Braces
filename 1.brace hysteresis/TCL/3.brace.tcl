# Parameters
if {![info exists braceType]} {
    set braceType "brb"
}
if {![info exists targetYieldForce]} {
    set targetYieldForce 1000000.0
}
source [file join [file dirname [file normalize [info script]]] "2.${braceType}.tcl"]

set scriptDir [file dirname [file normalize [info script]]]
set workDir [file dirname $scriptDir]
if {![info exists outputRoot] || $outputRoot eq ""} {set outputRoot [file join $workDir output]}
set outputDir [file join $outputRoot $braceType]
# puts "outputDir: $outputDir"
file mkdir $outputDir

addElasticBeamColumn 3001 101 301 $rigidBraceArea $frameElasticModulus $rigidBraceInertia 3 $rigidSegmentStiffnessFactor
array unset bflpNetworks
if {$braceType eq "bflp" && $bflpFormulation eq "explicit"} {
    addBflpNetwork2D 3002 301 302 $area
} else {element Truss 3002 301 302 $area 30010}
addElasticBeamColumn 3003 302 108 $rigidBraceArea $frameElasticModulus $rigidBraceInertia 3 $rigidSegmentStiffnessFactor

recorder Node -file [file join $outputDir control_node_disp.out] -time -node $controlNode -dof $controlDof disp
recorder Node -file [file join $outputDir support_reactions.out] -time -node 101 105 -dof 1 reaction
set braceTags {3002}

if { $braceType eq "bflp" } {
    node 303 [expr {$p * cos($braceAngle)}] [expr {$h - $p * sin($braceAngle)}]
    node 304 [expr {$w - $p * cos($braceAngle)}] [expr {$p * sin($braceAngle)}]
    addElasticBeamColumn 3004 105 304 $rigidBraceArea $frameElasticModulus $rigidBraceInertia 3 $rigidSegmentStiffnessFactor
    if {$bflpFormulation eq "explicit"} {
        addBflpNetwork2D 3005 304 303 $area
        writeBflpNetworkInfo [file join $outputDir bflp_network.csv]
    } else {element Truss 3005 304 303 $area 30010}
    addElasticBeamColumn 3006 303 104 $rigidBraceArea $frameElasticModulus $rigidBraceInertia 3 $rigidSegmentStiffnessFactor
    lappend braceTags 3005
}
# One recorder owns each file; both diagonals occupy separate columns.
recorder Element -file [file join $outputDir brace_axial_force.out] -precision 12 -time -ele {*}$braceTags axialForce
recorder Element -file [file join $outputDir brace_local_force.out] -precision 12 -time -ele {*}$braceTags localForce

puts "brace.tcl loaded"
