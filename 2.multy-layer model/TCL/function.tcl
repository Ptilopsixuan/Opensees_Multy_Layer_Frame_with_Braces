# Quote CSV fields, including paths and material parameters.
proc csvRow {channel values} {
    set fields {}
    foreach value $values {
        lappend fields "\"[string map [list \" \"\"] $value]\""
    }
    puts $channel [join $fields ,]
}

proc logTag {category tag owner role details} {
    global numberingFile usedTags
    set key "$category,$tag"
    if {$category in {node element material section transform timeSeries pattern region recorder}} {
        if {[info exists usedTags($key)]} {error "Duplicate $category tag: $tag"}
        set usedTags($key) 1
    }
    csvRow $numberingFile [list $category $tag $owner $role $details]
    flush $numberingFile
}

proc tieNodes {master slave story args} {
    equalDOF $master $slave {*}$args
    logTag equalDOF $slave $story "master=$master" "dofs=$args"
}

# Match the MATLAB section formulas, including its flange-centroid
# approximation for strong-axis Iy. J=Iy+Iz; torsion is restrained.
proc hShapeProps {shape} {
    lassign $shape d b tf tw
    if {$d <= 2*$tf || $b <= $tw || min($tf,$tw) <= 0} {error "Invalid H section: $shape"}
    set hw [expr {$d - 2.0*$tf}]
    set A [expr {2*$b*$tf + $hw*$tw}]
    set Iy [expr {2*$b*$tf*pow(($d-$tf)/2,2) + $tw*pow($hw,3)/12}]
    set Iz [expr {2*$tf*pow($b,3)/12 + $hw*pow($tw,3)/12}]
    return [list $A [expr {$Iy+$Iz}] $Iy $Iz]
}

proc tubeProps {shape} {
    lassign $shape b t
    if {$b <= 2*$t || $t <= 0} {error "Invalid tube: $shape"}
    set A [expr {$b*$b-pow($b-2*$t,2)}]
    set I [expr {(pow($b,4)-pow($b-2*$t,4))/12}]
    return [list $A [expr {2*$I}] $I $I]
}

proc addMaterial {owner type tag args} {
    uniaxialMaterial $type $tag {*}$args
    logTag material $tag $owner $type $args
}

proc addElasticMember {tag story role ni nj props transform {factor 1.0} {multiplier 1.0}} {
    global frameE frameG
    lassign $props A J Iy Iz
    element elasticBeamColumn $tag $ni $nj [expr {$A*$multiplier}] \
        [expr {$frameE*$factor}] [expr {$frameG*$factor}] \
        [expr {$J*$multiplier}] [expr {$Iy*$multiplier}] [expr {$Iz*$multiplier}] $transform
    logTag element $tag $story $role "nodes=$ni $nj transform=$transform A=[expr {$A*$multiplier}] factor=$factor J=[expr {$J*$multiplier}] Iy=[expr {$Iy*$multiplier}] Iz=[expr {$Iz*$multiplier}]"
}

proc addFiberMember {tag story role ni nj shape fy transform} {
    global frameE frameG steelHardening integrationPoints
    global webFibersDepth flangeFibersWidth flangeFibersThickness
    set sectionTag [expr {$tag*100}]
    set steelTag [expr {$sectionTag+1}]
    lassign $shape d b tf tw
    lassign [hShapeProps $shape] A J Iy Iz
    addMaterial $tag Steel02 $steelTag $fy $frameE $steelHardening 15 0.925 0.15
    section Fiber $sectionTag -GJ [expr {$frameG*$J}] {
        patch rect $steelTag 2 $webFibersDepth [expr {-$tw/2.0}] [expr {-$d/2.0+$tf}] [expr {$tw/2.0}] [expr {$d/2.0-$tf}]
        patch rect $steelTag $flangeFibersWidth $flangeFibersThickness [expr {-$b/2.0}] [expr {$d/2.0-$tf}] [expr {$b/2.0}] [expr {$d/2.0}]
        patch rect $steelTag $flangeFibersWidth $flangeFibersThickness [expr {-$b/2.0}] [expr {-$d/2.0}] [expr {$b/2.0}] [expr {-$d/2.0+$tf}]
    }
    logTag section $sectionTag $tag Fiber "material=$steelTag shape=$shape GJ=[expr {$frameG*$J}]"
    element forceBeamColumn $tag $ni $nj $integrationPoints $sectionTag $transform
    logTag element $tag $story $role "nodes=$ni $nj section=$sectionTag transform=$transform"
}

proc addSpring {tag story role ni nj envelope} {
    set mat [expr {$tag*100}]
    addMaterial $tag Pinching4 $mat {*}$envelope \
        0.3 0.2 0.05 1.2 0 1 1 0.2 1 0 1.4 1 0.1 1.5 0 1 1 0.1 2 energy
    element zeroLength $tag $ni $nj -mat $mat -dir 5
    logTag element $tag $story $role "nodes=$ni $nj material=$mat direction=5"
}

proc validateParameters {} {
    global layer Width rigidColumn storyHeights rigidBeam rigidBrace
    if {![string is integer -strict $layer] || $layer < 1 || $layer > 99} {error "layer must be 1..99"}
    if {$Width <= 0} {error "Width must be positive"}
    foreach name {storyHeights rigidColumn rigidBeam rigidBrace columnShapes beamShapes gravityColumnShapes gravityBeamShapes rigidBraceShapes braceYieldForces gravityBeamPointPositions} {
        upvar #0 $name values
        if {[llength $values] != $layer} {error "$name must contain exactly $layer rows"}
    }
    for {set i 0} {$i < $layer} {incr i} {
        set h [lindex $storyHeights $i]
        lassign [lindex $rigidColumn $i] p1 p2
        if {$h <= 0 || $p1 <= 0 || $p2 < 0 || $h <= $p1+$p2} {error "Invalid column rigid lengths at story [expr {$i+1}]"}
        if {$i < $layer-1 && $p2 <= 0} {error "Only the roof may omit its top rigid segment"}
        if {$i == $layer-1 && $p2 != 0} {error "Roof top rigid length must be zero"}
        set p [lindex $rigidBrace $i]
        set q [lindex $rigidBeam $i]
        if {$p <= 0 || 2*$p >= hypot($h,$Width) || $q <= 0 || 2*$q >= $Width} {error "Invalid beam/brace rigid length at story [expr {$i+1}]"}
        set positions [lindex $::gravityBeamPointPositions $i]
        if {[llength $positions] != 3} {error "Three beam gravity point loads required at story [expr {$i+1}]"}
        set previous $q
        foreach x $positions {
            if {$x <= $previous || $x >= $Width-$q} {error "Beam gravity point positions must increase inside the flexible span"}
            set previous $x
        }
    }
    foreach name {columnShapes beamShapes gravityColumnShapes gravityBeamShapes} {
        upvar #0 $name shapes
        foreach shape $shapes {
            if {[llength $shape] != 4} {error "$name rows require four dimensions"}
            hShapeProps $shape
        }
    }
    global rigidBraceShapes braceYieldForces
    foreach shape $rigidBraceShapes {tubeProps $shape}
    foreach force $braceYieldForces {if {$force <= 0} {error "Brace yield forces must be positive"}}
    foreach name {baseRotationFixed gravityBaseRotationFixed} {
        if {[set ::$name] ni {0 1}} {error "$name must be 0 or 1"}
    }
    foreach name {analysisTimeStep gravityTestTolerance testTolerance minAnalysisDt} {
        if {[set ::$name] <= 0} {error "$name must be positive"}
    }
    if {$::braceType eq "bflp" && $::bflp(stopMaterial) ne "ElasticPPGap"} {
        error "BFLP now follows the single-story Tcl exactly; use --braces bflp2 for the legacy Python definition"
    }
}

# Keep the two modal states in separate files. Negative values remain a failure.
proc writePeriods {path eigenvalues} {
    set channel [open $path w]
    csvRow $channel {mode eigenvalue period_s}
    set mode 0
    set unstableValue ""
    foreach value $eigenvalues {
        incr mode
        if {$value <= 0} {
            # 仍然拒绝不稳定模型，但保留各阶特征值便于排查。
            csvRow $channel [list $mode $value ""]
            if {$unstableValue eq ""} {set unstableValue $value}
        } else {
            csvRow $channel [list $mode $value [expr {2*acos(-1)/sqrt($value)}]]
        }
    }
    close $channel
    if {$unstableValue ne ""} {
        error "Non-positive eigenvalue $unstableValue: check stability and constraints"
    }
}

# BFLP 在重力后两根支撑可能同时进入柔软受压分支，保存其实际状态。
proc writeBraceState {path tags} {
    set channel [open $path w]
    csvRow $channel {element axial_force_N deformation_mm stress_MPa strain tangent_MPa}
    foreach tag $tags {
        lassign [eleResponse $tag material stressStrain] stress strain
        csvRow $channel [list $tag [lindex [eleResponse $tag axialForce] 0] \
            [lindex [eleResponse $tag deformations] 0] $stress $strain \
            [lindex [eleResponse $tag material tangent] 0]]
    }
    close $channel
}

# Retry the failed interval, then bisect if needed. Committed half-steps remain
# in the domain; each successful call reaches exactly its requested end time.
proc transientStep {dt depth} {
    global testTolerance maxIterations maxSubdivisions minAnalysisDt
    test NormDispIncr $testTolerance $maxIterations 0
    algorithm KrylovNewton
    set ok [analyze 1 $dt]
    if {$ok != 0} {
        algorithm KrylovNewton -maxDim 4
        set ok [analyze 1 $dt]
    }
    if {$ok != 0} {
        # Retain the earlier line-search retry for abrupt brace transitions.
        algorithm NewtonLineSearch
        set ok [analyze 1 $dt]
    }
    if {$ok == 0} {return 0}
    if {$depth >= $maxSubdivisions || $dt/2.0 < $minAnalysisDt} {return $ok}
    set half [expr {$dt/2.0}]
    set ok [transientStep $half [expr {$depth+1}]]
    if {$ok != 0} {return $ok}
    return [transientStep $half [expr {$depth+1}]]
}
