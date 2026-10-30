# 3.* files only define procedures; they never source nodes or wipe the domain.
source [file join $scriptDir "3.${braceType}.tcl"]
set braceTags {}
set braceLengths {}
set braceInfoRows {}
array unset bflpNetworks
array unset tscMaterials
set deferredBraces {}
set deferBraceInstallation [expr {$braceType eq "bflp" && $bflpInstallAfterGravity}]
for {set story 1} {$story <= $layer} {incr story} {
    set i [expr {$story-1}]
    set n [expr {10000+100*$story}]
    set e [expr {20000+100*$story}]
    set h [lindex $storyHeights $i]
    set theta [expr {atan2($h,$Width)}]
    set L [expr {hypot($h,$Width)-2*[lindex $rigidBrace $i]}]
    set Fy [lindex $braceYieldForces $i]
    set props [tubeProps [lindex $rigidBraceShapes $i]]
    set connections [list [list 11 [expr {$n+1}] [expr {$n+10}] [expr {$n+11}] [lindex $floorRightNodes $i] A]]
    if {$braceType eq "bflp"} {
        lappend connections [list 14 [expr {$n+4}] [expr {$n+13}] [expr {$n+12}] [lindex $floorLeftNodes $i] B]
    }
    foreach connection $connections {
        lassign $connection first bottom lower upper top direction
        set tag [expr {$e+$first+1}]
        addElasticMember [expr {$tag-1}] $story brace-$direction-bottom-rigid $bottom $lower $props 403 $rigidStiffnessFactor
        set core [list $tag $story $direction $lower $upper $L $h $theta $Fy]
        if {$deferBraceInstallation} {
            # Do not expose BFLP materials to the gravity-loading strain history.
            # Both end arms stay connected as cantilevers, so their nodes follow
            # the committed frame translations and rotations without free DOFs.
            lappend deferredBraces $core
        } else {
            addBraceCore {*}$core before_gravity
        }
        addElasticMember [expr {$tag+1}] $story brace-$direction-top-rigid $upper $top $props 403 $rigidStiffnessFactor
    }
}
writeBraceInfo
