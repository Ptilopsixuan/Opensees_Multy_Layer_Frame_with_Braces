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
# Resolve inputs before switching to the case directory for native file streams.
set accelFile [file normalize $accelFile]
if {[llength $argv] >= 10 && [lindex $argv 9] ne ""} {
    lset argv 9 [file normalize [lindex $argv 9]]
}
initializeAnalysisOutput

set failed [catch {
    # ======================================================================
    # ========================== Initialization ============================
    # ======================================================================
    if {[llength $argv] >= 9 && [lindex $argv 8] >= 0} {set freeVibrationTime [lindex $argv 8]}
    if {[llength $argv] >= 10 && [lindex $argv 9] ne ""} {source [lindex $argv 9]}
    set targetPgaGal -1
    if {[llength $argv] >= 11} {set targetPgaGal [lindex $argv 10]}

    # A negative analysisDt asks for the central parameter-file default.
    if {$analysisDt < 0} {
        set analysisDt $analysisTimeStep
    }
    # Validate model parameters and ground-motion arguments after overrides.
    validateParameters 1
    
    # Resolve physical acceleration units with the same g used by Path below,
    # including arbitrary Tcl expressions in parameter overrides. 1 gal = 10 mm/s^2.
    set motionFile [open $accelFile r]
    set motionValues [regexp -all -inline {\S+} [read $motionFile]]
    close $motionFile
    if {[llength $motionValues] != $motionPoints} {error "Saved acceleration count does not match motionPoints"}
    set sourcePeakG 0.0
    foreach value $motionValues {set sourcePeakG [expr {max($sourcePeakG,abs($value))}]}
    unset motionValues
    # Python already saves this case-local file. Also support external inputs
    # when the Tcl entry point is invoked directly.
    set nativeAccelFile accel_g.txt
    if {$accelFile ne [file normalize $nativeAccelFile]} {
        file copy -force $accelFile $nativeAccelFile
    }

    if {$targetPgaGal >= 0} {
        if {$sourcePeakG <= 0} {error "Cannot normalize a zero record to a target PGA"}
        set groundScale [expr {$targetPgaGal*10.0/($sourcePeakG*$g)}]
    }
    writeAnalysisInfo $sourcePeakG $targetPgaGal

    # ======================================================================
    # =============================== Start ================================
    # ======================================================================
    wipe
    model BasicBuilder -ndm 3 -ndf 6
    source [file join $scriptDir 1.node.tcl]
    source [file join $scriptDir 2.element.tcl]
    source [file join $scriptDir 4.brace.tcl]

    writeFloorInfo

    # ======================================================================
    # ============================== Gravity ===============================
    # ======================================================================
    # 1. initial modes & periods of the unloaded model.
    constraints Plain
    numberer RCM
    system BandGeneral
    set modes [expr {min($numModes,$layer)}]
    set initialEigenvalues [eigen -genBandArpack $modes]
    csvRow $statusFile [list initial_modes_stage [expr {$deferBraceInstallation ? "unbraced_unloaded" : "braced_unloaded"}]]
    csvRow $statusFile [list eigenvalue_initial_1 [lindex $initialEigenvalues 0]]
    writePeriods [file join $outputDir periods_initial.csv] $initialEigenvalues

    # 2. load gravity
    timeSeries Linear 601
    logTag timeSeries 601 0 gravity Linear
    pattern Plain 601 601 {
        for {set i 0} {$i < $layer} {incr i} {
            # Gravity on the lateral-frame columns.
            foreach lateralNode [list [lindex $floorLeftNodes $i] [lindex $floorRightNodes $i]] {
                load $lateralNode 0 0 [expr {-$gravitySideLoad}] 0 0 0
                logTag load $lateralNode [expr {$i+1}] gravity-side-load "node=$lateralNode forceZ=[expr {-$gravitySideLoad}]"
            }
            # Gravity on the separate gravity-frame column.
            set gravityNode [lindex $floorGravityNodes $i]
            load $gravityNode 0 0 [expr {-$gravityColumnLoad}] 0 0 0
            logTag load $gravityNode [expr {$i+1}] gravity-column-load "node=$gravityNode forceZ=[expr {-$gravityColumnLoad}]"

            # Lateral-beam loads at the quarter points of the full column-axis span.
            set midpoint [expr {$Width/2.0}]
            set halfSpan [expr {$midpoint-[lindex $rigidBeam $i]}]
            set positions [list [expr {$Width/4.0}] $midpoint [expr {3.0*$Width/4.0}]]
            set pointLoad [expr {$gravityBeamTotalLoad/3.0}]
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
    
    # 3. gravity analysis
    test NormDispIncr $gravityTestTolerance $gravityMaxIterations 0
    algorithm Newton
    integrator LoadControl [expr {1.0/$gravitySteps}]
    analysis Static
    if {[analyze $gravitySteps] != 0} {error "Gravity analysis did not converge"}
    loadConst -time 0.0

    # 4. set brace
    if {$deferBraceInstallation} {
        # Install fresh brace cores into the gravity-deformed frame. 
        # Do not wipe/reset the domain: frame stress, shortening and P-Delta remain.
        lassign [installDeferredBraces] maxInstallationForce maxInstallationDeformation
        csvRow $statusFile [list installation_max_brace_force_N $maxInstallationForce]
        csvRow $statusFile [list installation_max_brace_deformation_mm $maxInstallationDeformation]
    }
    writeBraceMaterialInfo

    # 5. check gravity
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

    # 6. modes & periods of the loaded and braced model.
    wipeAnalysis
    constraints Plain
    numberer RCM
    system BandGeneral
    set eigenvalues [eigen -genBandArpack $modes]
    csvRow $statusFile [list eigenvalue_gravity_1 [lindex $eigenvalues 0]]
    writePeriods [file join $outputDir periods.csv] $eigenvalues
    puts "$braceType: [llength [getNodeTags]] nodes, [llength [getEleTags]] elements; gravity equilibrated."

    # ======================================================================
    # ============================== Seismic ===============================
    # ======================================================================
    if {$buildOnly} {
        csvRow $statusFile {status built}
    } else {
        # 3. Uniform excitation in global X; input acceleration is in g.
        # Keep the native stream filename ASCII even in Unicode result folders.
        timeSeries Path 602 -dt $waveDt -filePath $nativeAccelFile -factor [expr {$groundScale*$g*$userFactor}]
        logTag timeSeries 602 0 earthquake "Path file=$accelFile dt=$waveDt scale=$groundScale g=$g"
        pattern UniformExcitation 602 1 -accel 602
        logTag pattern 602 0 earthquake "UniformExcitation direction=1 series=602"
        # RunAnalysis.tcl uses the gravity-loaded modes for 3% modal damping.
        modalDamping $dampingRatio
        writeDampingInfo $modes

        set recorderTag [recorder Node -file [file join $outputDir floor_disp.out] -precision 12 -time -node {*}$floorLeftNodes -dof 1 disp]
        logTag recorder $recorderTag 0 floor-displacement "nodes=$floorLeftNodes dof=1; mm; includes gravity state"
        set recorderTag [recorder Node -file [file join $outputDir floor_accel_relative.out] -precision 12 -time -node {*}$floorLeftNodes -dof 1 accel]
        logTag recorder $recorderTag 0 relative-acceleration "nodes=$floorLeftNodes dof=1; mm/s2"
        set recorderTag [recorder Node -file [file join $outputDir floor_accel_absolute.out] -timeSeries 602 -precision 12 -time -node {*}$floorLeftNodes -dof 1 accel]
        logTag recorder $recorderTag 0 absolute-acceleration "nodes=$floorLeftNodes dof=1 series=602; mm/s2"
        set recorderTag [recorder Element -file [file join $outputDir brace_force.out] -precision 12 -time -ele {*}$braceTags axialForce]
        logTag recorder $recorderTag 0 brace-force "elements=$braceTags; N; tension positive"
        set recorderTag [recorder Element -file [file join $outputDir brace_deformation.out] -precision 12 -time -ele {*}$braceTags deformations]
        logTag recorder $recorderTag 0 brace-deformation "elements=$braceTags; axial extension in mm"
        if {$braceType eq "bflp"} {
            # BFLP material tree: final Series -> mat+9 -> mat+7 -> mat+5 -> mat+3 -> Ratchet.
            # Record the innermost Ratchet branch stress/strain for every physical brace.
            set recorderTag [recorder Element -file [file join $outputDir bflp_ratchet_stress_strain.out] \
                -precision 12 -time -ele {*}$braceTags material \
                component 1 component 1 component 1 component 1 component 1 stressStrain]
            logTag recorder $recorderTag 0 bflp-ratchet-stress-strain \
                "elements=$braceTags; nested material path=1/1/1/1/1; stress-strain"
        }
        set recorderTag [recorder Node -file [file join $outputDir base_reaction.out] -precision 12 -time -node 10101 10104 10149 -dof 1 reaction]
        logTag recorder $recorderTag 0 base-reaction "nodes=10101 10104 10149; dof=1; N"
        record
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

if {$failed} {
    csvRow $statusFile {status failed}
    csvRow $statusFile [list message $message]
    puts stderr [dict get $options -errorinfo]
}
close $numberingFile
close $statusFile
wipe
if {$failed} {exit 1}
puts "Output: [pwd]"
exit 0
