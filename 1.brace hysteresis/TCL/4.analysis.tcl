if {[llength $argv] >= 1} {
    set braceType [lindex $argv 0]
} else {
    set braceType "brb"
}

if {[llength $argv] >= 2} {
    set targetYieldForce [lindex $argv 1]
} else {
    set targetYieldForce 1000000.0
}
if {[llength $argv] > 4} {error "Usage: 4.analysis.tcl brace ?yieldForce? ?outputRoot? ?bflpFormulation?"}
if {$braceType ni {brb csc tsc lpsc bflp} || $targetYieldForce <= 0} {error "Invalid brace or yield force"}
if {[llength $argv] >= 3 && [lindex $argv 2] ne ""} {set outputRoot [file normalize [lindex $argv 2]]}
set bflpFormulation [expr {[llength $argv] >= 4 ? [lindex $argv 3] : "explicit"}]

source [file join [file dirname [file normalize [info script]]] "3.brace.tcl"]
source [file join [file dirname [file normalize [info script]]] "function.tcl"]

# Load
timeSeries Linear 1
pattern Plain 1 1 {load $controlNode 1.0 0.0 0.0}
# Deformation control
set driftLevels {0.005 0.010 0.015 0.020 0.025 0.030}
set cyclesPerLevel 1
set maxStepMm 1.0
set minStepMm 0.02
set testTolerance 1.0e-7
set maxIterations 200
if {$braceType eq "bflp" && $bflpFormulation eq "explicit"} {
    set maxStepMm 0.25
    set minStepMm 0.0025
}
if {$braceType eq "tsc"} {
    set maxStepMm 0.25
    set minStepMm 0.0025
}
set statusFile [open [file join $outputDir status.csv] w]
puts $statusFile "key,value"
puts $statusFile "status,running"
puts $statusFile "brace,$braceType"
puts $statusFile "yield_force_N,$targetYieldForce"
puts $statusFile "brace_length_mm,$braceLength"
puts $statusFile "max_step_mm,$maxStepMm"
if {$braceType eq "tsc"} {
    puts $statusFile "tsc_formulation,coupled_self_centering_flag"
    puts $statusFile "tsc_flag_beta,$tscFlagBeta"
    puts $statusFile "tsc_fracture_strain,$eFracture"
    puts $statusFile "response_deformation,initial_axis_projection"
}
if {$braceType eq "bflp"} {
    puts $statusFile "bflp_formulation,$bflpFormulation"
    puts $statusFile "penalty_factor,$bflpPenaltyFactor"
    puts $statusFile "regularization_factor,$bflpRegularizationFactor"
    if {$bflpFormulation eq "explicit"} {
        puts $statusFile "convergence_test,NormDispIncr"
        puts $statusFile "convergence_tolerance,$testTolerance"
    }
}
flush $statusFile
# Analysis
constraints Transformation
numberer RCM
system BandGeneral
test NormDispIncr $testTolerance $maxIterations
algorithm Newton
integrator DisplacementControl $controlNode $controlDof $maxStepMm
analysis Static
# Initialization
set globalFile [open [file join $outputDir global_force_displacement.csv] w]
set braceFile [open [file join $outputDir brace_force_displacement.csv] w]
puts $globalFile "step,control_disp_mm,applied_force_N"
puts $braceFile "step,brace_tag,brace_deformation_mm,brace_force_N,brace_strain"
set step 0
set ok 0
set reductions 0
if {$braceType eq "bflp"} {
    set bflpIndividualFile [open [file join $outputDir brace_individual_response.csv] w]
    puts $bflpIndividualFile "step,brace_tag,brace_deformation_mm,brace_force_N,brace_strain"
    set bflpLateralFile [open [file join $outputDir bflp_combined_hysteresis.csv] w]
    puts $bflpLateralFile "step,story_displacement_mm,projected_resistance_N"
    if {$bflpFormulation eq "explicit"} {
        set bflpBranchFile [open [file join $outputDir bflp_branch_response.csv] w]
        puts $bflpBranchFile "step,brace_tag,component,length_mm,deformation_mm,axial_force_N,stress_MPa,strain,tangent_MPa"
    }
}
# step 0, initial state
writeAnalysisResponseRows $globalFile $braceFile $step $controlNode $controlDof $braceType $braceLength
# cyclicTargets see function.tcl
set targets [cyclicTargets $frameHeight $driftLevels $cyclesPerLevel]
if {$braceType eq "tsc"} {
    # Commit an actual equilibrium at zero when crossing between signs. This
    # resolves the sharp recentering corner in the recorded curve.
    set zeroCrossingTargets {}
    foreach target $targets {
        if {$target < 0.0} {lappend zeroCrossingTargets 0.0}
        lappend zeroCrossingTargets $target
    }
    set targets $zeroCrossingTargets
}
puts "Cyclic targets: $targets"
set targetsFile [open [file join $outputDir loading_targets.csv] w]
puts $targetsFile "target_displacement_mm"
foreach target $targets {puts $targetsFile $target}
close $targetsFile
foreach target $targets {
    while {1} {
        set current [nodeDisp $controlNode $controlDof]
        set remaining [expr {$target - $current}]
        if {[expr {abs($remaining)}] <= 1.0e-8} {
            break
        }

        set direction [expr {$remaining >= 0.0 ? 1.0 : -1.0}]
        set increment [expr {$direction * min(abs($remaining), $maxStepMm)}]

        while {1} {
            set ok [analyzeOneStep $controlNode $controlDof $increment $testTolerance $maxIterations]
            if {$ok == 0} {
                incr step
                writeAnalysisResponseRows $globalFile $braceFile $step $controlNode $controlDof $braceType $braceLength
                break
            }

            set increment [expr {$increment * 0.5}]
            incr reductions
            if {[expr {abs($increment)}] < $minStepMm} {
                puts "Analysis stopped: convergence failed near target displacement $target mm at step $step."
                close $globalFile
                close $braceFile
                puts $statusFile "status,failed"
                puts $statusFile "failed_target_mm,$target"
                puts $statusFile "accepted_steps,$step"
                close $statusFile
                foreach name {bflpIndividualFile bflpLateralFile bflpBranchFile} {
                    if {[info exists $name]} {close [set $name]}
                }
                exit 1
            }
        }
    }
}

close $globalFile
close $braceFile
foreach name {bflpIndividualFile bflpLateralFile bflpBranchFile} {
    if {[info exists $name]} {close [set $name]}
}
puts $statusFile "accepted_steps,$step"
puts $statusFile "step_reductions,$reductions"
puts $statusFile "final_control_disp_mm,[nodeDisp $controlNode $controlDof]"
writeFrameGeometry $outputDir
puts $statusFile "status,completed"
close $statusFile
remove recorders

puts "analysis.tcl loaded"
puts "$braceType single-brace cyclic example finished."
