# 3.* files only define procedures; they never source nodes or wipe the domain.
source [file join $scriptDir "3.${braceType}.tcl"]
set braceTags {}
set braceLengths {}
set braceInfo [open [file join $outputDir brace_info.csv] w]
csvRow $braceInfo {element story direction node_i node_j length_mm area_mm2 material yield_force_N}
for {set story 1} {$story <= $layer} {incr story} {
    set i [expr {$story-1}]
    set n [expr {10000+100*$story}]
    set e [expr {20000+100*$story}]
    set h [lindex $storyHeights $i]
    set theta [expr {atan2($h,$Width)}]
    set L [expr {hypot($h,$Width)-2*[lindex $rigidBrace $i]}]
    set Fy [lindex $braceYieldForces $i]
    set props [tubeProps [lindex $rigidBraceShapes $i]]
    set connections [list [list 10 [expr {$n+1}] [expr {$n+9}] [expr {$n+10}] [lindex $floorRightNodes $i] A]]
    if {$braceType in {bflp bflp2}} {
        # Both trusses run from bottom to top, keeping tensile force positive.
        lappend connections [list 13 [expr {$n+4}] [expr {$n+12}] [expr {$n+11}] [lindex $floorLeftNodes $i] B]
    }
    foreach connection $connections {
        lassign $connection first bottom lower upper top direction
        set tag [expr {$e+$first+1}]
        lassign [make_${braceType} $Fy $tag $L $h $theta] area materialTag
        addElasticMember [expr {$tag-1}] $story brace-$direction-bottom-rigid $bottom $lower $props 403 $rigidStiffnessFactor
        element truss $tag $lower $upper $area $materialTag -doRayleigh 1
        logTag element $tag $story brace-$direction "nodes=$lower $upper material=$materialTag area=$area length=$L"
        addElasticMember [expr {$tag+1}] $story brace-$direction-top-rigid $upper $top $props 403 $rigidStiffnessFactor
        lappend braceTags $tag
        lappend braceLengths $L
        csvRow $braceInfo [list $tag $story $direction $lower $upper $L $area $materialTag $Fy]
    }
}
close $braceInfo
