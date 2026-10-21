wipe
model BasicBuilder -ndm 3 -ndf 6

# # output node coordinates to file
# set outputFile [file join [pwd] "node_coordinates.txt"]
# set fp [open $outputFile w]
# puts $fp "nodeID x y z"

# ======================================================================
# ======================== Node Generation =============================
# ======================================================================
set layer 9
set storyHeights {5490.0 3960.0 3960.0 3960.0 3960.0 3960.0 3960.0 3960.0 3960.0}
set Width 9140.0
set rigidColumn {{500.0 207.0} {500.0 207.0} {500.0 207.0} {450.0 207.0} {450.0 207.0} {450.0 207.0} {400.0 207.0} {400.0 207.0} {400.0 0.0}}
set rigidBeam {450.0 450.0 400.0 400.0 400.0 350.0 350.0 350.0 181.0}
set rigidBrace {450.0 450.0 450.0 400.0 400.0 400.0 350.0 350.0 350.0}

# node start with 1, following 2-digit for layer and 2-digit for node
set cumZ 0.0
for {set i 0} {$i < $layer} {incr i} {
    set nodeID [expr {10100 + $i * 100}]
    set storyHeight [lindex $storyHeights $i]
    lassign [lindex $rigidColumn $i] z2Offset z3Offset
    set xOffset [lindex $rigidBeam $i]
    set diagonalLength [expr {sqrt($storyHeight * $storyHeight + $Width * $Width)}]
    set braceOffset [lindex $rigidBrace $i]
    set netDiagonalLength [expr {$diagonalLength - 2.0 * $braceOffset}]
    set braceAngle [expr {atan2($storyHeight, $Width)}]
    set braceLength $netDiagonalLength

    set z1 [expr {$cumZ}]
    set z2 [expr {$cumZ + $z2Offset}]
    set z3 [expr {$cumZ + $storyHeight - $z3Offset}]
    set z4 [expr {$cumZ + $storyHeight}]
    set braceNode1X [expr {$braceOffset * cos($braceAngle)}]
    set braceNode1Z [expr {$z1 + $braceOffset * sin($braceAngle)}]
    set braceNode2X [expr {$Width - $braceOffset * cos($braceAngle)}]
    set braceNode2Z [expr {$z4 - $braceOffset * sin($braceAngle)}]

    # left column   1-3
    # right column  4-6
    # beam          7-8; 47,48 copy 7, 8 for roof beam nodes to simulate a beam bending/rotation discontinuity at the joint region
    # brace         9-10(12)
    # gravity base  49
    # gravity column 50
    # gravity beam  51-54; 50, 52, 53 are intentionally coincident to simulate a beam bending/rotation discontinuity at the joint region
    set nodeList [list \
        [list [expr {$nodeID + 1}] 0.0 0.0 $z1] \
        [list [expr {$nodeID + 2}] 0.0 0.0 $z2] \
        [list [expr {$nodeID + 3}] 0.0 0.0 $z3] \
        [list [expr {$nodeID + 4}] $Width 0.0 $z1] \
        [list [expr {$nodeID + 5}] $Width 0.0 $z2] \
        [list [expr {$nodeID + 6}] $Width 0.0 $z3] \
        [list [expr {$nodeID + 7}] $xOffset 0.0 $z4] \
        [list [expr {$nodeID + 8}] [expr {$Width - $xOffset}] 0.0 $z4] \
        [list [expr {$nodeID + 9}] $braceNode1X 0.0 $braceNode1Z] \
        [list [expr {$nodeID + 10}] $braceNode2X 0.0 $braceNode2Z] \
        [list [expr {$nodeID + 50}] [expr {2.0 * $Width}] 0.0 $z4] \
        [list [expr {$nodeID + 51}] [expr {1.5 * $Width}] 0.0 $z4] \
        [list [expr {$nodeID + 52}] [expr {2.0 * $Width}] 0.0 $z4] \
        [list [expr {$nodeID + 53}] [expr {2.0 * $Width}] 0.0 $z4] \
        [list [expr {$nodeID + 54}] [expr {2.5 * $Width}] 0.0 $z4]]
    # gravity frame base node 10149
    if {$i eq 0} {
        set nodeList [concat $nodeList [list \
            [list [expr {$nodeID + 49}] [expr {2.0 * $Width}] 0.0 $z1]]]
    }
    # roof beam duplicate node 10947, 10948
    if {$i eq [expr {$layer - 1}]} {
        set nodeList [concat $nodeList [list \
            [list [expr {$nodeID + 47}] $xOffset 0.0 $z4] \
            [list [expr {$nodeID + 48}] [expr {$Width - $xOffset}] 0.0 $z4]]]
    }
    if {[info exists braceType] && $braceType eq "bflp"} {
        set nodeList [concat $nodeList [list \
            [list [expr {$nodeID + 11}] $braceNode1X 0.0 $braceNode2Z] \
            [list [expr {$nodeID + 12}] $braceNode2X 0.0 $braceNode1Z]]]
    }
    foreach item $nodeList {
        lassign $item nodeNum x y z
        node $nodeNum $x $y $z
        # puts $fp [format "%d %.6f %.6f %.6f" $nodeNum $x $y $z]
    }

    set cumZ [expr {$cumZ + $storyHeight}]
}

# close $fp
# puts "node coordinates saved to $outputFile"

# ======================================================================
# ======================== Mass Generation =============================
# ======================================================================
set m 130.0

# fixed supports at the base of the frame
fix 10101 1 1 1 1 0 1
fix 10104 1 1 1 1 0 1
fix 10149 1 1 1 1 0 1
# lateral frame mass & fixity
for {set i 1} {$i < $layer} {incr i} {
    set storyBase [expr {10100 + $i * 100}];     # 10200
    set leftMassNode [expr {$storyBase + 1}];    # 10201
    set rightMassNode [expr {$storyBase + 4}];   # 10204
    mass $leftMassNode $m 0.0 $m 0.0 0.0 0.0
    mass $rightMassNode $m 0.0 $m 0.0 0.0 0.0
    fix $leftMassNode 0 1 0 1 0 1
    fix $rightMassNode 0 1 0 1 0 1
    equalDOF $leftMassNode $rightMassNode 1
    # last story roof nodes
    if {$i eq [expr {$layer - 1}]} {
        set leftRoofNode [expr {$storyBase + 3}]
        set rightRoofNode [expr {$storyBase + 6}]
        mass $leftRoofNode $m 0.0 $m 0.0 0.0 0.0
        mass $rightRoofNode $m 0.0 $m 0.0 0.0 0.0
        equalDOF [expr {$storyBase + 7}] [expr {$storyBase + 47}] 1 2 3 4 6
        equalDOF [expr {$storyBase + 8}] [expr {$storyBase + 48}] 1 2 3 4 6
    }
}
# gravity frame fixity

# The gravity frame uses one column node (+50) and four beam nodes
# (+51...+54) at each floor.  The two coincident beam nodes (+52/+53)
# are kept independent in rotation 5; frame element.tcl connects them
# to the column node with the rotational zeroLength springs.
for {set i 0} {$i < $layer} {incr i} {
    set storyBase [expr {10100 + $i * 100}]
    set gravityColumnNode [expr {$storyBase + 50}]
    set gravityBeamLeftNode [expr {$storyBase + 51}]
    set gravityBeamLeftJointNode [expr {$storyBase + 52}]
    set gravityBeamRightJointNode [expr {$storyBase + 53}]
    set gravityBeamRightNode [expr {$storyBase + 54}]

    # Gravity column: free in the lateral and vertical directions,
    # restrained in the out-of-plane and warping directions.
    fix $gravityColumnNode 0 1 0 1 0 1

    # The two beam ends are horizontal support nodes.  Their vertical
    # translation and rotations are restrained as in the original model.
    fix $gravityBeamLeftNode 0 1 1 1 0 1
    fix $gravityBeamRightNode 0 1 1 1 0 1

    # Transfer the frame lateral displacement to the gravity column.
    # At the roof, the right column roof node is in the current layer;
    # at lower floors it is the right base node of the next layer.
    if {$i < [expr {$layer - 1}]} {
        set lateralFrameNode [expr {10100 + ($i + 1) * 100 + 4}]
    } else {
        set lateralFrameNode [expr {$storyBase + 6}]
    }
    equalDOF $lateralFrameNode $gravityColumnNode 1

    # Keep translations and rotations 1, 2, 3, 4, and 6 continuous at
    # the duplicated beam-column joint nodes.  Rotation 5 is released.
    equalDOF $gravityColumnNode $gravityBeamLeftJointNode 1 2 3 4 6
    equalDOF $gravityColumnNode $gravityBeamRightJointNode 1 2 3 4 6
}
