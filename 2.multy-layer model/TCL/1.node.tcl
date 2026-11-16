# Called after 0.parameters.tcl and function.tcl; do not rebuild here.
# Elements: 1 + two-digit story + two-digit order.
set floorLeftNodes {}
set floorRightNodes {}
set floorGravityNodes {}
set cumZ 0.0
for {set story 1} {$story <= $layer} {incr story} {
    set i [expr {$story - 1}]
    set n [expr {10000 + 100 * $story}]
    set h [lindex $storyHeights $i]
    lassign [lindex $rigidColumn $i] bottomRigid topRigid
    set beamRigid [lindex $rigidBeam $i]
    set p [lindex $rigidBrace $i]
    set angle [expr {atan2($h, $Width)}]
    set dx [expr {$p * cos($angle)}]
    set dz [expr {$p * sin($angle)}]
    set zTop [expr {$cumZ + $h}]

    set coordinates [list \
        [list 1 0 $cumZ left-column-bottom] \
        [list 2 0 [expr {$cumZ + $bottomRigid}] left-column-lower-end] \
        [list 3 0 [expr {$zTop - $topRigid}] left-column-upper-end] \
        [list 4 $Width $cumZ right-column-bottom] \
        [list 5 $Width [expr {$cumZ + $bottomRigid}] right-column-lower-end] \
        [list 6 $Width [expr {$zTop - $topRigid}] right-column-upper-end] \
        [list 7 $beamRigid $zTop beam-left] \
        [list 8 [expr {$Width / 2.0}] $zTop beam-middle] \
        [list 9 [expr {$Width - $beamRigid}] $zTop beam-right] \
        [list 10 $dx [expr {$cumZ + $dz}] brace-A-lower] \
        [list 11 [expr {$Width - $dx}] [expr {$zTop - $dz}] brace-A-upper] \
        [list 50 [expr {2 * $Width}] $zTop gravity-column] \
        [list 51 [expr {1.5 * $Width}] $zTop gravity-beam-left-end] \
        [list 52 [expr {2 * $Width}] $zTop gravity-beam-left-joint] \
        [list 53 [expr {2 * $Width}] $zTop gravity-beam-right-joint] \
        [list 54 [expr {2.5 * $Width}] $zTop gravity-beam-right-end]]
    if {$story == 1} {
        lappend coordinates [list 49 [expr {2 * $Width}] 0 gravity-base]
    }
    if {$story == $layer} {
        lappend coordinates [list 47 $beamRigid $zTop roof-left-duplicate]
        lappend coordinates [list 48 [expr {$Width - $beamRigid}] $zTop roof-right-duplicate]
    }
    if {$braceType eq "bflp"} {
        lappend coordinates [list 12 $dx [expr {$zTop - $dz}] brace-B-upper]
        lappend coordinates [list 13 [expr {$Width - $dx}] [expr {$cumZ + $dz}] brace-B-lower]
    }
    foreach row $coordinates {
        lassign $row order x z role
        set tag [expr {$n + $order}]
        node $tag $x 0.0 $z
        logTag node $tag $story $role "x=$x y=0 z=$z"
    }
    if {$story < $layer} {
        set left [expr {$n + 101}]
        set right [expr {$n + 104}]
    } else {
        set left [expr {$n + 3}]
        set right [expr {$n + 6}]
    }
    lappend floorLeftNodes $left
    lappend floorRightNodes $right
    lappend floorGravityNodes [expr {$n + 50}]
    set cumZ $zTop
}

# base floor fix
fix 10101 1 1 1 1 $baseRotationFixed 1
fix 10104 1 1 1 1 $baseRotationFixed 1
fix 10149 1 1 1 1 $gravityBaseRotationFixed 1
logTag fix 10101 1 base "1 1 1 1 $baseRotationFixed 1"
logTag fix 10104 1 base "1 1 1 1 $baseRotationFixed 1"
logTag fix 10149 1 gravity-base "1 1 1 1 $gravityBaseRotationFixed 1"

for {set i 0} {$i < $layer} {incr i} {
    set story [expr {$i + 1}]
    set n [expr {10000 + 100 * $story}]
    set left [lindex $floorLeftNodes $i]
    set right [lindex $floorRightNodes $i]

    # Split the floor mass equally between the two lateral-frame column nodes.
    mass $left $m 0 $m 0 0 0
    mass $right $m 0 $m 0 0 0
    logTag mass $left $story lateral-mass "$m 0 $m 0 0 0"
    logTag mass $right $story lateral-mass "$m 0 $m 0 0 0"

    # Lateral restraint at the beam midpoint.
    fix [expr {$n + 8}] 0 1 0 0 0 0
    logTag fix [expr {$n + 8}] $story beam-middle "0 1 0 0 0 0"
    # Apply the floor out-of-plane restraints at the roof as well.
    fix $left 0 1 0 1 0 1
    fix $right 0 1 0 1 0 1
    logTag fix $left $story lateral-floor "0 1 0 1 0 1"
    logTag fix $right $story lateral-floor "0 1 0 1 0 1"

    # Roof
    if {$story == $layer} {
        tieNodes [expr {$n + 7}] [expr {$n + 47}] $story 1 2 3 4 6
        tieNodes [expr {$n + 9}] [expr {$n + 48}] $story 1 2 3 4 6
    }
}

for {set i 0} {$i < $layer} {incr i} {
    set story [expr {$i + 1}]
    set n [expr {10000 + 100 * $story}]
    set gravity [lindex $floorGravityNodes $i]
    fix $gravity 0 1 0 1 0 1
    fix [expr {$n + 51}] 0 1 1 1 0 1
    fix [expr {$n + 54}] 0 1 1 1 0 1
    logTag fix $gravity $story gravity-floor "0 1 0 1 0 1"
    logTag fix [expr {$n + 51}] $story gravity-beam-support "0 1 1 1 0 1"
    logTag fix [expr {$n + 54}] $story gravity-beam-support "0 1 1 1 0 1"
    # Use gravity-column node 50 as the common retained node at each floor to avoid chained equalDOF constraints.
    # Tie the left and right column UX to the gravity-column UX at every floor, including the roof.
    tieNodes $gravity [lindex $floorLeftNodes $i] $story 1
    tieNodes $gravity [lindex $floorRightNodes $i] $story 1
    foreach order {52 53} {
        set joint [expr {$n + $order}]
        # Tie all joint DOFs to the gravity column except RY, which is controlled by the beam-end rotational spring.
        tieNodes $gravity $joint $story 1 2 3 4 6
    }
}
