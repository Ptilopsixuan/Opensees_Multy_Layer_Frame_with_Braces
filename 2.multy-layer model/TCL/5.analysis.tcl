# Entry point, normally called by PY/run.py.
# Arguments: brace accelFile waveDt scale analysisDt npts outputDir buildOnly
# Optional ninth argument: free-vibration duration (-1 keeps the parameter file).
# Optional tenth argument: a Tcl file overriding selected default parameters.
# Optional eleventh argument: target PGA in gal (-1 keeps the scale argument).
set scriptDir [file dirname [file normalize [info script]]]
source [file join $scriptDir function.tcl]
source [file join $scriptDir 0.parameters.tcl]
if {[llength $argv] < 8 || [llength $argv] > 11} {
    puts stderr "Usage: OpenSees 5.analysis.tcl brace accelFile waveDt scale analysisDt npts outputDir buildOnly ?freeTime? ?parameters? ?targetPgaGal?"
    exit 1
}
lassign $argv braceType accelFile waveDt groundScale analysisDt motionPoints outputDir buildOnly
file mkdir $outputDir
set solverLog [file join $outputDir solver_messages.log]
logFile $solverLog
set statusFile [open [file join $outputDir status.csv] w]
csvRow $statusFile {key value}
csvRow $statusFile {status running}
flush $statusFile
set numberingFile [open [file join $outputDir numbering.csv] w]
csvRow $numberingFile {category tag owner role details}
array set usedTags {}

set failed [catch {
    if {$braceType ni {brb csc tsc lpsc bflp}} {error "Unknown brace type: $braceType"}
    if {[llength $argv] >= 10 && [lindex $argv 9] ne ""} {source [lindex $argv 9]}
    if {[llength $argv] >= 9 && [lindex $argv 8] >= 0} {set freeVibrationTime [lindex $argv 8]}
    # A negative analysisDt asks for the central parameter-file default.
    if {$analysisDt < 0} {
        set analysisDt $analysisTimeStep
        if {$braceType eq "bflp" && $bflpFormulation eq "explicit"} {set analysisDt $bflpAnalysisTimeStep}
        if {$braceType eq "tsc"} {set analysisDt $tscAnalysisTimeStep}
    }
    if {$waveDt <= 0 || $analysisDt <= 0 || $groundScale < 0 || $motionPoints < 2} {error "Invalid ground-motion arguments"}
    validateParameters
    if {$minAnalysisDt > $analysisDt} {error "minAnalysisDt must not exceed analysisDt"}
    # Resolve physical acceleration units with the same g used by Path below,
    # including arbitrary Tcl expressions in parameter overrides. 1 gal = 10 mm/s^2.
    if {$g <= 0 || $g >= Inf} {error "g must be finite and positive"}
    set motionFile [open $accelFile r]
    set motionValues [regexp -all -inline {\S+} [read $motionFile]]
    close $motionFile
    if {[llength $motionValues] != $motionPoints} {error "Saved acceleration count does not match motionPoints"}
    set sourcePeakG 0.0
    foreach value $motionValues {set sourcePeakG [expr {max($sourcePeakG,abs($value))}]}
    unset motionValues
    set targetPgaGal -1
    if {[llength $argv] >= 11} {set targetPgaGal [lindex $argv 10]}
    if {$targetPgaGal >= 0} {
        if {$sourcePeakG <= 0} {error "Cannot normalize a zero record to a target PGA"}
        set groundScale [expr {$targetPgaGal*10.0/($sourcePeakG*$g)}]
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
    csvRow $statusFile [list lateral_base_rotation_fixed $baseRotationFixed]
    csvRow $statusFile [list gravity_base_rotation_fixed $gravityBaseRotationFixed]
    set braceInstallationStage [expr {$braceType eq "bflp" && $bflpInstallAfterGravity ? "after_gravity" : "before_gravity"}]
    csvRow $statusFile [list brace_installation_stage $braceInstallationStage]
    if {$braceType eq "bflp"} {
        csvRow $statusFile [list bflp_formulation $bflpFormulation]
        csvRow $statusFile [list bflp_penalty_factor $bflp(penaltyFactor)]
        csvRow $statusFile [list bflp_regularization_factor $bflp(regularizationFactor)]
        csvRow $statusFile {brace_material_source bflp_tcl}
    }
    wipe
    model BasicBuilder -ndm 3 -ndf 6
    source [file join $scriptDir 1.node.tcl]
    source [file join $scriptDir 2.element.tcl]
    source [file join $scriptDir 4.brace.tcl]
    if {$braceType eq "tsc"} {
        csvRow $statusFile {tsc_formulation coupled_self_centering_flag}
        lassign [writeTscMaterialInfo [file join $outputDir tsc_material_info.csv]] limited maximumReduction
        csvRow $statusFile [list tsc_beta_limited_braces $limited]
        csvRow $statusFile [list tsc_max_spacing_reduction_percent $maximumReduction]
        csvRow $statusFile {tsc_post_fracture_response surviving_friction_branch}
    }

    set floorsFile [open [file join $outputDir floors.csv] w]
    csvRow $floorsFile {story height_mm elevation_mm left_node right_node gravity_node}
    set elevation 0.0
    for {set i 0} {$i < $layer} {incr i} {
        set height [lindex $storyHeights $i]
        set elevation [expr {$elevation+$height}]
        csvRow $floorsFile [list [expr {$i+1}] $height $elevation [lindex $floorLeftNodes $i] [lindex $floorRightNodes $i] [lindex $floorGravityNodes $i]]
    }
    close $floorsFile

    constraints Plain
    numberer RCM
    system BandGeneral
    set modes [expr {min($numModes,$layer)}]
    set initialEigenvalues [eigen -genBandArpack $modes]
    csvRow $statusFile [list initial_modes_stage [expr {$deferBraceInstallation ? "unbraced_unloaded" : "braced_unloaded"}]]
    csvRow $statusFile [list eigenvalue_initial_1 [lindex $initialEigenvalues 0]]
    writePeriods [file join $outputDir periods_initial.csv] $initialEigenvalues

    # 1. Gravity equilibrium, then keep gravity loads constant.
    timeSeries Linear 601
    logTag timeSeries 601 0 gravity Linear
    pattern Plain 601 601 {
        for {set i 0} {$i < $layer} {incr i} {
            load [lindex $floorLeftNodes $i] 0 0 [expr {-$gravitySideLoad}] 0 0 0
            load [lindex $floorRightNodes $i] 0 0 [expr {-$gravitySideLoad}] 0 0 0
            load [lindex $floorGravityNodes $i] 0 0 [expr {-$gravityColumnLoad}] 0 0 0
            set midpoint [expr {$Width/2.0}]
            set halfSpan [expr {$midpoint-[lindex $rigidBeam $i]}]
            set positions [lindex $gravityBeamPointPositions $i]
            set pointLoad [expr {$gravityBeamTotalLoad/double([llength $positions])}]
            foreach x $positions {
                if {abs($x-$midpoint) < 1.0e-9} {
                    set middleNode [expr {10108+100*$i}]
                    load $middleNode 0 0 [expr {-$pointLoad}] 0 0 0
                    logTag load $middleNode [expr {$i+1}] gravity-beam-point "node=$middleNode globalX=$x forceZ=[expr {-$pointLoad}]"
                } else {
                    if {$x < $midpoint} {
                        set beamTag [expr {20108+100*$i}]
                        set startX [lindex $rigidBeam $i]
                    } else {
                        set beamTag [expr {20109+100*$i}]
                        set startX $midpoint
                    }
                    set xi [expr {($x-$startX)/$halfSpan}]
                    eleLoad -ele $beamTag -type -beamPoint 0 [expr {-$pointLoad}] $xi
                    logTag load $beamTag [expr {$i+1}] gravity-beam-point "globalX=$x forceZ=[expr {-$pointLoad}] relativePosition=$xi"
                }
            }
        }
    }
    logTag pattern 601 0 gravity "Plain series=601; side=$gravitySideLoad beamTotal=$gravityBeamTotalLoad (3 points) gravityColumn=$gravityColumnLoad per floor"
    constraints Plain
    numberer RCM
    system BandGeneral
    test NormDispIncr $gravityTestTolerance $gravityMaxIterations 0
    algorithm Newton
    integrator LoadControl [expr {1.0/$gravitySteps}]
    analysis Static
    if {[analyze $gravitySteps] != 0} {error "Gravity analysis did not converge"}
    loadConst -time 0.0

    if {$deferBraceInstallation} {
        # 1b. Install fresh BFLP cores into the gravity-deformed frame. Do not
        # wipe/reset the domain: frame stress, shortening and P-Delta remain.
        lassign [installDeferredBraces] maxInstallationForce maxInstallationDeformation
        csvRow $statusFile [list installation_max_brace_force_N $maxInstallationForce]
        csvRow $statusFile [list installation_max_brace_deformation_mm $maxInstallationDeformation]
    }
    reactions
    set supports {10101 10104 10149}
    for {set i 0} {$i < $layer} {incr i} {
        lappend supports [expr {10151+100*$i}] [expr {10154+100*$i}]
    }
    set verticalReaction 0.0
    foreach tag $supports {set verticalReaction [expr {$verticalReaction+[nodeReaction $tag 3]}]}
    set gravityTotal [expr {$layer*(2*$gravitySideLoad+$gravityBeamTotalLoad+$gravityColumnLoad)}]
    csvRow $statusFile [list gravity_load_N $gravityTotal]
    csvRow $statusFile [list gravity_reaction_N $verticalReaction]
    if {abs($verticalReaction-$gravityTotal) > 0.001*$gravityTotal} {error "Gravity vertical reactions do not balance applied loads"}

    # 2. Modes of the gravity-loaded model.
    wipeAnalysis
    constraints Plain
    numberer RCM
    system BandGeneral
    set eigenvalues [eigen -genBandArpack $modes]
    csvRow $statusFile [list eigenvalue_gravity_1 [lindex $eigenvalues 0]]
    if {$braceType eq "bflp"} {
        writeBraceState [file join $outputDir gravity_brace_state.csv] $braceTags
    }
    writePeriods [file join $outputDir periods.csv] $eigenvalues
    puts "$braceType: [llength [getNodeTags]] nodes, [llength [getEleTags]] elements; gravity equilibrated."

    if {$buildOnly} {
        csvRow $statusFile {status built}
    } else {
        # 3. Uniform excitation in global X; input acceleration is in g.
        timeSeries Path 602 -dt $waveDt -filePath $accelFile -factor [expr {$groundScale*$g}]
        logTag timeSeries 602 0 earthquake "Path file=$accelFile dt=$waveDt scale=$groundScale g=$g"
        pattern UniformExcitation 602 1 -accel 602
        logTag pattern 602 0 earthquake "UniformExcitation direction=1 series=602"
        # RunAnalysis.tcl uses the gravity-loaded modes for 3% modal damping.
        modalDamping $dampingRatio
        csvRow $statusFile {damping_model modal}
        csvRow $statusFile [list modal_damping_ratio $dampingRatio]
        csvRow $statusFile [list modal_damping_modes $modes]
        csvRow $statusFile [list free_vibration_time_s $freeVibrationTime]
        csvRow $statusFile {residual_method free_vibration_extrema_midpoint}

        set recorderTag [recorder Node -file [file join $outputDir floor_disp.out] -precision 12 -time -node {*}$floorLeftNodes -dof 1 disp]
        logTag recorder $recorderTag 0 floor-displacement "nodes=$floorLeftNodes dof=1; mm; includes gravity state"
        set recorderTag [recorder Node -file [file join $outputDir floor_accel_relative.out] -precision 12 -time -node {*}$floorLeftNodes -dof 1 accel]
        logTag recorder $recorderTag 0 relative-acceleration "nodes=$floorLeftNodes dof=1; mm/s2"
        set recorderTag [recorder Node -file [file join $outputDir floor_accel_absolute.out] -timeSeries 602 -precision 12 -time -node {*}$floorLeftNodes -dof 1 accel]
        logTag recorder $recorderTag 0 absolute-acceleration "nodes=$floorLeftNodes dof=1 series=602; mm/s2"
        set recorderTag [recorder Element -file [file join $outputDir brace_force.out] -precision 12 -time -ele {*}$braceTags axialForce]
        logTag recorder $recorderTag 0 brace-force "elements=$braceTags; N; tension positive"
        if {$braceType eq "bflp" && $bflpFormulation eq "explicit"} {
            set braceDeformationChannel [open [file join $outputDir brace_deformation.out] w]
        } else {
            set recorderTag [recorder Element -file [file join $outputDir brace_deformation.out] -precision 12 -time -ele {*}$braceTags deformations]
            logTag recorder $recorderTag 0 brace-deformation "elements=$braceTags; axial extension in mm"
        }
        set recorderTag [recorder Node -file [file join $outputDir base_reaction.out] -precision 12 -time -node 10101 10104 10149 -dof 1 reaction]
        logTag recorder $recorderTag 0 base-reaction "nodes=10101 10104 10149; dof=1; N"
        record
        recordBraceDeformations
        system UmfPack
        integrator Newmark 0.5 0.25
        test NormDispIncr $testTolerance $maxIterations 0
        algorithm KrylovNewton
        analysis Transient
        startTransientStepping $analysisDt $outputDir $solverLog
        csvRow $statusFile [list adaptive_warning_floor_dt_s $transientControl(warningFloor)]
        csvRow $statusFile [list adaptive_recovery_steps $stepRecoverySteps]
        set recordEnd [expr {($motionPoints-1)*$waveDt}]
        set targetTime [expr {$recordEnd+$freeVibrationTime}]
        csvRow $statusFile [list record_end_s $recordEnd]
        csvRow $statusFile [list target_time_s $targetTime]
        set nextProgress 10.0
        while {[getTime] < $targetTime-1.0e-9} {
            set dt [expr {min($transientControl(nextDt),$targetTime-[getTime])}]
            if {[transientStep $dt] != 0} {error "Transient analysis failed at t=[getTime] s (requested dt=$dt s); see adaptive_steps.csv"}
            recordBraceDeformations
            set previous 0.0
            for {set i 0} {$i < $layer} {incr i} {
                set current [nodeDisp [lindex $floorLeftNodes $i] 1]
                set drift [expr {abs(($current-$previous)/[lindex $storyHeights $i])}]
                if {$drift > $collapseDriftLimit} {error "Drift limit exceeded at story [expr {$i+1}], t=[getTime] s"}
                set previous $current
            }
            if {[getTime] >= $nextProgress} {
                puts "$braceType: t=[format %.2f [getTime]] / [format %.2f $targetTime] s"
                set nextProgress [expr {$nextProgress+10}]
            }
        }
        csvRow $statusFile [list reached_time_s [getTime]]
        csvRow $statusFile {status completed}
        remove recorders
    }
} message options]
finishTransientStepping $statusFile
if {[info exists braceDeformationChannel]} {close $braceDeformationChannel; unset braceDeformationChannel}
if {$failed} {
    csvRow $statusFile {status failed}
    csvRow $statusFile [list message $message]
    puts stderr [dict get $options -errorinfo]
}
close $numberingFile
close $statusFile
wipe
if {$failed} {exit 1}
puts "Output: $outputDir"
exit 0
