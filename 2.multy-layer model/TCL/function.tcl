# ======================================================================
# =============================== Write ================================
# ======================================================================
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

proc writeBraceInfo {} {
    global outputDir braceInfoRows
    set channel [open [file join $outputDir brace_info.csv] w]
    csvRow $channel {element story direction node_i node_j length_mm area_mm2 material yield_force_N installation_stage nominal_length_mm cos_x}
    foreach row $braceInfoRows {csvRow $channel $row}
    close $channel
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

proc writeBraceState {path tags} {
    set channel [open $path w]
    csvRow $channel {element axial_force_N deformation_mm stress_MPa strain tangent_MPa}
    foreach tag $tags {
        lassign [eleResponse $tag material stressStrain] stress strain
        set tangent [lindex [eleResponse $tag material tangent] 0]
        csvRow $channel [list $tag [lindex [eleResponse $tag axialForce] 0] \
            [braceDeformation $tag] $stress $strain $tangent]
    }
    close $channel
}

proc initializeAnalysisOutput {} {
    global outputDir solverLog statusFile numberingFile usedTags
    file mkdir $outputDir
    # OpenSees 3.0 native streams cannot reliably open Unicode absolute paths.
    # Keep their filenames relative; Tcl handles the Unicode directory change.
    cd $outputDir
    set outputDir .
    set solverLog [file join $outputDir solver_messages.log]
    logFile $solverLog
    set statusFile [open [file join $outputDir status.csv] w]
    fconfigure $statusFile -encoding utf-8
    csvRow $statusFile {key value}
    csvRow $statusFile {status running}
    flush $statusFile
    set numberingFile [open [file join $outputDir numbering.csv] w]
    fconfigure $numberingFile -encoding utf-8
    csvRow $numberingFile {category tag owner role details}
    array set usedTags {}
}

proc writeAnalysisInfo {sourcePeakG targetPgaGal} {
    global statusFile groundScale g analysisDt testTolerance maxIterations
    global baseRotationFixed gravityBaseRotationFixed braceInstallAfterGravity braceType
    if {$targetPgaGal >= 0} {
        csvRow $statusFile [list target_pga_gal $targetPgaGal]
    }
    csvRow $statusFile [list source_pga_g $sourcePeakG]
    csvRow $statusFile [list source_pga_gal [expr {$sourcePeakG*$g/10.0}]]
    csvRow $statusFile [list ground_motion_scale $groundScale]
    csvRow $statusFile [list pga_g [expr {$sourcePeakG*$groundScale}]]
    csvRow $statusFile [list pga_gal [expr {$sourcePeakG*$groundScale*$g/10.0}]]
    csvRow $statusFile [list analysis_dt_s $analysisDt]
    csvRow $statusFile [list gravity_acceleration_mm_s2 $g]
    csvRow $statusFile {constraint_handler Plain}
    csvRow $statusFile {convergence_test NormDispIncr}
    csvRow $statusFile [list convergence_tolerance $testTolerance]
    csvRow $statusFile [list convergence_max_iterations $maxIterations]
    csvRow $statusFile [list lateral_base_rotation_fixed $baseRotationFixed]
    csvRow $statusFile [list gravity_base_rotation_fixed $gravityBaseRotationFixed]
    set braceInstallationStage [expr {$braceInstallAfterGravity ? "after_gravity" : "before_gravity"}]
    csvRow $statusFile [list brace_installation_stage $braceInstallationStage]
    if {$braceType eq "bflp"} {
        csvRow $statusFile {bflp_formulation series}
        csvRow $statusFile {bflp_trusses_per_brace 1}
        csvRow $statusFile {bflp_solver_policy line_search_last_successful_retry}
        csvRow $statusFile {bflp_penalty_factor 10000.0}
        csvRow $statusFile {bflp_regularization_factor 10000.0}
        csvRow $statusFile {brace_material_source bflp_tcl}
    }
}

proc writeFloorInfo {} {
    global outputDir layer storyHeights floorLeftNodes floorRightNodes floorGravityNodes
    set floorsFile [open [file join $outputDir floors.csv] w]
    csvRow $floorsFile {story height_mm elevation_mm left_node right_node gravity_node}
    set elevation 0.0
    for {set i 0} {$i < $layer} {incr i} {
        set height [lindex $storyHeights $i]
        set elevation [expr {$elevation+$height}]
        csvRow $floorsFile [list [expr {$i+1}] $height $elevation [lindex $floorLeftNodes $i] [lindex $floorRightNodes $i] [lindex $floorGravityNodes $i]]
    }
    close $floorsFile
}

# Deferred cores must exist before exporting their material properties.
proc writeBraceMaterialInfo {} {
    global braceType statusFile outputDir
    if {$braceType eq "tsc"} {
        csvRow $statusFile {tsc_formulation coupled_self_centering_flag}
        lassign [writeTscMaterialInfo [file join $outputDir tsc_material_info.csv]] limited maximumReduction
        csvRow $statusFile [list tsc_beta_limited_braces $limited]
        csvRow $statusFile [list tsc_max_spacing_reduction_percent $maximumReduction]
        csvRow $statusFile {tsc_post_fracture_response surviving_friction_branch}
    }
}

proc writeDampingInfo {modes} {
    global statusFile dampingRatio freeVibrationTime
    csvRow $statusFile {damping_model modal}
    csvRow $statusFile [list modal_damping_ratio $dampingRatio]
    csvRow $statusFile [list modal_damping_modes $modes]
    csvRow $statusFile [list free_vibration_time_s $freeVibrationTime]
    csvRow $statusFile {residual_method free_vibration_extrema_midpoint}
}

# ======================================================================
# ============================== Section ===============================
# ======================================================================
# Its flange-centroid approximation for strong-axis Iy. J=Iy+Iz; torsion is restrained.
# H-section shape lists use {depth flangeWidth webThickness flangeThickness}.
proc hShapeProps {shape} {
    lassign $shape d b tw tf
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

# ======================================================================
# ============================== Element ===============================
# ======================================================================
proc tieNodes {master slave story args} {
    equalDOF $master $slave {*}$args
    logTag equalDOF $slave $story "master=$master" "dofs=$args"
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
    global webFibersDepth webFibersThickness flangeFibersWidth flangeFibersThickness
    set sectionTag [expr {$tag*100}]
    set steelTag [expr {$sectionTag+1}]
    lassign $shape d b tw tf
    lassign [hShapeProps $shape] A J Iy Iz
    addMaterial $tag Steel02 $steelTag $fy $frameE $steelHardening 15 0.925 0.15
    section Fiber $sectionTag -GJ [expr {$frameG*$J}] {
        patch rect $steelTag $webFibersThickness $webFibersDepth [expr {-$tw/2.0}] [expr {-$d/2.0+$tf}] [expr {$tw/2.0}] [expr {$d/2.0-$tf}]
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

# Create a brace core at its installation state. Truss in this executable stores
# committed end displacements at creation and measures subsequent strain from them.
# Keep the frame's committed displacements, material history and P-Delta forces.
proc addBraceCore {tag story direction lower upper nominalLength h theta Fy stage} {
    global braceType braceTags braceLengths braceInfoRows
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
    element truss $tag $lower $upper $area $materialTag -doRayleigh 1
    logTag element $tag $story brace-$direction "nodes=$lower $upper material=$materialTag area=$area length=$L installation=$stage cosX=[expr {$dx/$L}]"
    lappend braceTags $tag
    lappend braceLengths $L
    lappend braceInfoRows [list $tag $story $direction $lower $upper $L $area $materialTag $Fy $stage $nominalLength [expr {$dx/$L}]]
}

# Complete the construction stage under constant gravity, before modal damping
# and earthquake recorders are defined. A zero load increment checks equilibrium
# without applying gravity a second time.
proc installDeferredBraces {} {
    global deferredBraces braceTags braceType outputDir gravityTestTolerance gravityMaxIterations
    wipeAnalysis
    foreach core $deferredBraces {addBraceCore {*}$core after_gravity}
    writeBraceInfo

    # Check the braces are stress-free at installation.
    constraints Plain
    numberer RCM
    system BandGeneral
    test NormDispIncr $gravityTestTolerance $gravityMaxIterations 0
    algorithm Newton
    integrator LoadControl 0.0
    analysis Static
    if {[analyze 1] != 0} {error "$braceType post-installation equilibrium did not converge"}
    loadConst -time 0.0
    writeBraceState [file join $outputDir installation_brace_state.csv] $braceTags

    # Check the force & deformation
    set maxForce 0.0
    set maxDeformation 0.0
    foreach tag $braceTags {
        set maxForce [expr {max($maxForce,abs([lindex [eleResponse $tag axialForce] 0]))}]
        set maxDeformation [expr {max($maxDeformation,abs([braceDeformation $tag]))}]
    }
    if {$maxForce > 1.0 || $maxDeformation > 1.0e-6} {
        error "$braceType stress-free installation check failed: force=$maxForce N, deformation=$maxDeformation mm"
    }
    return [list $maxForce $maxDeformation]
}

# ======================================================================
# ============================ Parameters ==============================
# ======================================================================
# Geometry-only callers omit ground-motion checks; analysis enables them with 1.
proc validateParameters {{includeGroundMotion 0}} {
    global layer Width rigidColumn storyHeights rigidBeam rigidBrace braceType
    if {$braceType ni {brb csc tsc lpsc bflp}} {error "Unknown brace type: $braceType"}
    if {![string is integer -strict $layer] || $layer < 1 || $layer > 99} {error "layer must be 1..99"}
    if {$Width <= 0} {error "Width must be positive"}
    foreach name {storyHeights rigidColumn rigidBeam rigidBrace columnShapes beamShapes gravityColumnShapes gravityBeamShapes rigidBraceShapes braceYieldForces} {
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
        if {$q >= $Width/4.0} {error "Beam quarter-point gravity loads must lie inside the flexible spans at story [expr {$i+1}]"}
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
    foreach name {baseRotationFixed gravityBaseRotationFixed braceInstallAfterGravity} {
        if {[set ::$name] ni {0 1}} {error "$name must be 0 or 1"}
    }
    if {![string is integer -strict $::maxIterations] || $::maxIterations < 1} {error "maxIterations must be a positive integer"}
    foreach name {analysisTimeStep gravityTestTolerance testTolerance minAnalysisDt} {
        if {[set ::$name] <= 0} {error "$name must be positive"}
    }
    foreach name {maxSubdivisions warningMaxSubdivisions stepRecoverySteps} {
        set value [set ::$name]
        if {![string is integer -strict $value] || $value < 0} {error "$name must be a non-negative integer"}
    }
    if {$::stepRecoverySteps < 1} {error "stepRecoverySteps must be at least 1"}

    if {$includeGroundMotion} {
        global waveDt analysisDt groundScale motionPoints minAnalysisDt g
        if {$waveDt <= 0 || $analysisDt <= 0 || $groundScale < 0 || $motionPoints < 2} {error "Invalid ground-motion arguments"}
        if {$minAnalysisDt > $analysisDt} {error "minAnalysisDt must not exceed analysisDt"}
        if {$g <= 0 || $g >= Inf} {error "g must be finite and positive"}
    }
}

# ======================================================================
# ============================= Analysis ===============================
# ======================================================================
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
        failedAttempts 0 warningSteps 0 warningCount 0 reductions 0 recoveries 0 minDt "" successfulStrategies {}]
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
    global braceType
    set strategies {{KrylovNewton} {KrylovNewton -maxDim 4} {NewtonLineSearch}}
    if {$braceType eq "bflp"} {
        set strategies {
            {NewtonLineSearch -type Bisection -tol 0.5 -maxIter 50 -minEta 0.01 -maxEta 10.0}
            {NewtonLineSearch -type Secant -tol 0.5 -maxIter 50 -minEta 0.01 -maxEta 10.0}
            {KrylovNewton -maxDim 8}
            {Broyden 8}
            {NewtonLineSearch}
            {Newton}
        }
        # Start the next step with the last strategy that converged. Retain
        # every other strategy as a fallback before reducing the time step.
        if {[info exists transientControl(preferredStrategy)]} {
            set position [lsearch -exact $strategies $transientControl(preferredStrategy)]
            if {$position >= 0} {
                set strategies [linsert [lreplace $strategies $position $position] 0 $transientControl(preferredStrategy)]
            }
        }
    }
    set hadFailure 0
    set warnings 0
    for {set depth 0} {1} {incr depth} {
        test NormDispIncr $testTolerance $maxIterations 0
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
    if {$braceType eq "bflp"} {set transientControl(preferredStrategy) $strategy}
    dict incr transientControl(successfulStrategies) [join $strategy " "]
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
        adaptive_successful_algorithm_counts successfulStrategies
    } {
        csvRow $statusFile [list $key $transientControl($field)]
    }
    close $transientControl(reader)
    close $transientControl(events)
    unset transientControl
}

# ======================================================================
# ============================== Others ================================
# ======================================================================
proc braceDeformation {tag} {
    return [lindex [eleResponse $tag deformations] 0]
}
