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
    foreach name {baseRotationFixed gravityBaseRotationFixed bflpInstallAfterGravity} {
        if {[set ::$name] ni {0 1}} {error "$name must be 0 or 1"}
    }
    if {$::bflpFormulation ni {explicit series}} {error "bflpFormulation must be explicit or series"}
    if {![string is integer -strict $::bflpMaxIterations] || $::bflpMaxIterations < 1} {error "bflpMaxIterations must be a positive integer"}
    foreach name {penaltyFactor regularizationFactor} {
        if {$::bflp($name) <= 0} {error "bflp($name) must be positive"}
    }
    foreach name {analysisTimeStep bflpAnalysisTimeStep tscAnalysisTimeStep gravityTestTolerance testTolerance minAnalysisDt} {
        if {[set ::$name] <= 0} {error "$name must be positive"}
    }
    foreach name {maxSubdivisions warningMaxSubdivisions stepRecoverySteps} {
        set value [set ::$name]
        if {![string is integer -strict $value] || $value < 0} {error "$name must be a non-negative integer"}
    }
    if {$::stepRecoverySteps < 1} {error "stepRecoverySteps must be at least 1"}
}

# Create a brace core at its installation state. Truss in this executable stores
# committed end displacements at creation and measures subsequent strain from them.
# Keep the frame's committed displacements, material history and P-Delta forces.
proc addBraceCore {tag story direction lower upper nominalLength h theta Fy stage} {
    global braceType braceTags braceLengths braceInfoRows bflpFormulation
    set L $nominalLength
    set dx [expr {[nodeCoord $upper 1]-[nodeCoord $lower 1]}]
    if {$stage eq "after_gravity"} {
        set lengthSquared 0.0
        for {set dof 1} {$dof <= 3} {incr dof} {
            set delta [expr {[nodeCoord $upper $dof]-[nodeCoord $lower $dof]+[nodeDisp $upper $dof]-[nodeDisp $lower $dof]}]
            set lengthSquared [expr {$lengthSquared+$delta*$delta}]
            if {$dof == 1} {set dx $delta}
        }
        set L [expr {sqrt($lengthSquared)}]
        if {$L <= 0} {error "Brace $tag has non-positive installation length"}
    }
    # N and the other design inputs remain based on the specified story geometry;
    # strain thresholds use the actual installed core length.
    lassign [make_${braceType} $Fy $tag $L $h $theta] area materialTag
    if {$braceType eq "bflp" && $bflpFormulation eq "explicit"} {
        addBflpNetwork $tag $story $direction $lower $upper $area $L $stage
    } else {
        element truss $tag $lower $upper $area $materialTag -doRayleigh 1
        logTag element $tag $story brace-$direction "nodes=$lower $upper material=$materialTag area=$area length=$L installation=$stage cosX=[expr {$dx/$L}]"
    }
    lappend braceTags $tag
    lappend braceLengths $L
    lappend braceInfoRows [list $tag $story $direction $lower $upper $L $area $materialTag $Fy $stage $nominalLength [expr {$dx/$L}]]
}

proc writeBraceInfo {} {
    global outputDir braceInfoRows
    set channel [open [file join $outputDir brace_info.csv] w]
    csvRow $channel {element story direction node_i node_j length_mm area_mm2 material yield_force_N installation_stage nominal_length_mm cos_x}
    foreach row $braceInfoRows {csvRow $channel $row}
    close $channel
}

# Complete the construction stage under constant gravity, before modal damping
# and earthquake recorders are defined. A zero load increment checks equilibrium
# without applying gravity a second time.
proc installDeferredBraces {} {
    global deferredBraces braceTags outputDir gravityTestTolerance gravityMaxIterations
    wipeAnalysis
    foreach core $deferredBraces {addBraceCore {*}$core after_gravity}
    writeBraceInfo
    constraints Plain
    numberer RCM
    system BandGeneral
    test NormDispIncr $gravityTestTolerance $gravityMaxIterations 0
    algorithm Newton
    integrator LoadControl 0.0
    analysis Static
    if {[analyze 1] != 0} {error "BFLP post-installation equilibrium did not converge"}
    loadConst -time 0.0
    writeBraceState [file join $outputDir installation_brace_state.csv] $braceTags
    set maxForce 0.0
    set maxDeformation 0.0
    foreach tag $braceTags {
        set maxForce [expr {max($maxForce,abs([lindex [eleResponse $tag axialForce] 0]))}]
        set maxDeformation [expr {max($maxDeformation,abs([braceDeformation $tag]))}]
    }
    if {$maxForce > 1.0 || $maxDeformation > 1.0e-6} {
        error "BFLP stress-free installation check failed: force=$maxForce N, deformation=$maxDeformation mm"
    }
    return [list $maxForce $maxDeformation]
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
    global bflpNetworks
    set channel [open $path w]
    csvRow $channel {element axial_force_N deformation_mm stress_MPa strain tangent_MPa}
    foreach tag $tags {
        if {[info exists bflpNetworks($tag)]} {
            set data $bflpNetworks($tag)
            set stress [expr {[lindex [eleResponse $tag axialForce] 0]/[dict get $data area]}]
            set strain [expr {[braceDeformation $tag]/[dict get $data length]}]
            set tangent [bflpNetworkTangent $tag]
        } else {
            lassign [eleResponse $tag material stressStrain] stress strain
            set tangent [lindex [eleResponse $tag material tangent] 0]
        }
        csvRow $channel [list $tag [lindex [eleResponse $tag axialForce] 0] \
            [braceDeformation $tag] $stress $strain $tangent]
    }
    close $channel
}

proc braceDeformation {tag} {
    global bflpNetworks
    if {[info exists bflpNetworks($tag)]} {return [bflpNetworkDeformation $tag]}
    return [lindex [eleResponse $tag deformations] 0]
}

# The representative element of an explicit network records its axial force.
# Total extension must instead be projected between the physical endpoints.
proc recordBraceDeformations {} {
    global braceDeformationChannel braceTags
    if {![info exists braceDeformationChannel]} {return}
    set row [list [format %.12g [getTime]]]
    foreach tag $braceTags {lappend row [format %.12g [braceDeformation $tag]]}
    puts $braceDeformationChannel [join $row " "]
    flush $braceDeformationChannel
}

# logFile captures native material diagnostics even when analyze returns 0.
# Read only new lines after each attempt; seeking clears Tcl's cached EOF.
proc transientWarnings {} {
    global transientControl
    set reader $transientControl(reader)
    seek $reader [tell $reader] start
    set count 0
    while {[gets $reader line] >= 0} {
        if {[regexp -nocase {R is negative in ReinforcingSteel::SetMP\(\)|ReinforcingSteel::SetMP\(\) - did not converge|Stuck in infinite loop.*ReinforcingSteel::SetMP\(\)|bad (stress|tangent|trial strain)|Large trial compressive strain} $line]} {
            incr count
        }
    }
    return $count
}

proc startTransientStepping {maxDt outputDir solverLog} {
    global transientControl warningMaxSubdivisions minAnalysisDt
    array set transientControl [list maxDt $maxDt nextDt $maxDt cleanSteps 0 \
        failedAttempts 0 warningSteps 0 warningCount 0 reductions 0 recoveries 0 minDt ""]
    set transientControl(warningFloor) [expr {max($minAnalysisDt,$maxDt/pow(2.0,$warningMaxSubdivisions))}]
    set transientControl(reader) [open $solverLog r]
    seek $transientControl(reader) 0 end
    set transientControl(events) [open [file join $outputDir adaptive_steps.csv] w]
    csvRow $transientControl(events) {time_s event attempted_dt_s next_dt_s algorithm return_code material_warning_count}
    flush $transientControl(events)
}

proc transientEvent {event dt nextDt strategy code warnings} {
    global transientControl
    csvRow $transientControl(events) [list [getTime] $event $dt $nextDt [join $strategy " "] $code $warnings]
    flush $transientControl(events)
    if {$event in {halve material_warning recover}} {
        puts "Adaptive step: t=[format %.6g [getTime]] s, $event, dt=[format %.6g $dt] -> [format %.6g $nextDt] s"
    }
}

# Advance ONE accepted step, which may be shorter than requested. Failed
# attempts are reverted by OpenSees before retrying. The caller uses getTime
# to finish the remaining duration and checks drift after every accepted step.
# A warning in an already committed step reduces the NEXT step, without
# pretending that setTime can undo material history or recorder output.
proc transientStep {dt} {
    global testTolerance maxIterations maxSubdivisions minAnalysisDt stepRecoverySteps transientControl
    global braceType bflpFormulation bflpMaxIterations
    set iterations $maxIterations
    set strategies {{KrylovNewton} {KrylovNewton -maxDim 4} {NewtonLineSearch}}
    if {$braceType eq "bflp" && $bflpFormulation eq "explicit"} {
        set iterations $bflpMaxIterations
        set strategies {{Newton} {NewtonLineSearch} {KrylovNewton}}
    }
    set hadFailure 0
    set warnings 0
    for {set depth 0} {1} {incr depth} {
        test NormDispIncr $testTolerance $iterations 0
        foreach strategy $strategies {
            algorithm {*}$strategy
            set ok [analyze 1 $dt]
            set attemptWarnings [transientWarnings]
            incr warnings $attemptWarnings
            incr transientControl(warningCount) $attemptWarnings
            if {$ok == 0} {break}
            set hadFailure 1
            set transientControl(cleanSteps) 0
            incr transientControl(failedAttempts)
            transientEvent retry $dt $dt $strategy $ok $attemptWarnings
        }
        if {$ok == 0} {break}
        set half [expr {$dt/2.0}]
        if {$depth >= $maxSubdivisions || $half < $minAnalysisDt} {
            transientEvent failed $dt $dt $strategy $ok $warnings
            return $ok
        }
        incr transientControl(reductions)
        transientEvent halve $dt $half $strategy $ok $warnings
        set dt $half
    }
    if {$transientControl(minDt) eq "" || $dt < $transientControl(minDt)} {set transientControl(minDt) $dt}
    set nextDt $dt
    if {$warnings > 0} {
        incr transientControl(warningSteps)
        set transientControl(cleanSteps) 0
        # Warning-only cuts have their own floor: persistent diagnostics must
        # not drive an otherwise convergent run to billions of tiny steps.
        set nextDt [expr {min($dt,max($transientControl(warningFloor),$dt/2.0))}]
        if {$nextDt < $dt} {
            incr transientControl(reductions)
            transientEvent material_warning $dt $nextDt $strategy 0 $warnings
        } else {
            transientEvent warning_at_floor $dt $nextDt $strategy 0 $warnings
        }
    } elseif {$hadFailure} {
        set transientControl(cleanSteps) 0
    } else {
        incr transientControl(cleanSteps)
        if {$transientControl(cleanSteps) >= $stepRecoverySteps} {
            set nextDt [expr {min($transientControl(maxDt),2.0*$dt)}]
            set transientControl(cleanSteps) 0
            if {$nextDt > $dt} {
                incr transientControl(recoveries)
                transientEvent recover $dt $nextDt $strategy 0 0
            }
        }
    }
    set transientControl(nextDt) $nextDt
    return 0
}

proc finishTransientStepping {statusFile} {
    global transientControl
    if {![info exists transientControl(reader)]} {return}
    foreach {key field} {
        adaptive_min_dt_s minDt
        adaptive_failed_attempts failedAttempts
        adaptive_warning_steps warningSteps
        adaptive_material_warning_count warningCount
        adaptive_step_reductions reductions
        adaptive_step_recoveries recoveries
    } {
        csvRow $statusFile [list $key $transientControl($field)]
    }
    close $transientControl(reader)
    close $transientControl(events)
    unset transientControl
}
