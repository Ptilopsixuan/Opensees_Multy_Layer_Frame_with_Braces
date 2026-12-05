# 1. CSV 与日志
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

proc initializeAnalysisOutput {} {
    global outputDir solverLog statusFile numberingFile usedTags
    file mkdir $outputDir
    # 旧版 OpenSees 使用相对文件名，兼容中文结果目录。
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

# 2. 参数校验
# 几何检查入口使用默认值；正式分析传入 1，同时校验地震动参数。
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

# 3. 截面与单元创建
# 截面顺序为 {H B tw tf}；强轴 Iy 沿用翼缘形心近似。J=Iy+Iz，扭转受约束。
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
    set A [expr {$A*$multiplier}]
    set J [expr {$J*$multiplier}]
    set Iy [expr {$Iy*$multiplier}]
    set Iz [expr {$Iz*$multiplier}]
    element elasticBeamColumn $tag $ni $nj $A \
        [expr {$frameE*$factor}] [expr {$frameG*$factor}] \
        $J $Iy $Iz $transform
    logTag element $tag $story $role "nodes=$ni $nj transform=$transform A=$A factor=$factor J=$J Iy=$Iy Iz=$Iz"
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

# 4. 支撑安装与状态
proc writeBraceInfo {} {
    global outputDir braceInfoRows
    set channel [open [file join $outputDir brace_info.csv] w]
    csvRow $channel {element story direction node_i node_j length_mm area_mm2 material yield_force_N installation_stage nominal_length_mm cos_x}
    foreach row $braceInfoRows {csvRow $channel $row}
    close $channel
}

# 当前求解器以创建时已提交的端部位移为支撑参考，保留框架重力位移和内力。
proc addBraceCore {tag story direction lower upper nominalLength h theta Fy stage} {
    global braceType braceTags braceInfoRows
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
    # 构造参数按设计几何计算，应变阈值采用实际安装净长。
    lassign [make_${braceType} $Fy $tag $L $h $theta] area materialTag
    element truss $tag $lower $upper $area $materialTag -doRayleigh 1
    set cosX [expr {$dx/$L}]
    logTag element $tag $story brace-$direction "nodes=$lower $upper material=$materialTag area=$area length=$L installation=$stage cosX=$cosX"
    lappend braceTags $tag
    lappend braceInfoRows [list $tag $story $direction $lower $upper $L $area $materialTag $Fy $stage $nominalLength $cosX]
}

# 在恒定重力下安装支撑，以零荷载增量检查平衡及无应力状态。
proc installDeferredBraces {} {
    global deferredBraces braceTags braceType outputDir gravityTestTolerance gravityMaxIterations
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
    if {[analyze 1] != 0} {error "$braceType post-installation equilibrium did not converge"}
    loadConst -time 0.0
    # 一次读取支撑响应，同时导出状态并检查安装轴力和变形。
    set channel [open [file join $outputDir installation_brace_state.csv] w]
    csvRow $channel {element axial_force_N deformation_mm stress_MPa strain tangent_MPa}
    set maxForce 0.0
    set maxDeformation 0.0
    foreach tag $braceTags {
        set force [lindex [eleResponse $tag axialForce] 0]
        set deformation [lindex [eleResponse $tag deformations] 0]
        lassign [eleResponse $tag material stressStrain] stress strain
        set tangent [lindex [eleResponse $tag material tangent] 0]
        csvRow $channel [list $tag $force $deformation $stress $strain $tangent]
        set maxForce [expr {max($maxForce,abs($force))}]
        set maxDeformation [expr {max($maxDeformation,abs($deformation))}]
    }
    close $channel
    if {$maxForce > 1.0 || $maxDeformation > 1.0e-6} {
        error "$braceType stress-free installation check failed: force=$maxForce N, deformation=$maxDeformation mm"
    }
    return [list $maxForce $maxDeformation]
}

# 5. 模型与分析信息导出
proc writeAnalysisInfo {sourcePeakG targetPgaGal} {
    global statusFile groundScale g analysisDt testTolerance maxIterations
    global baseRotationFixed gravityBaseRotationFixed braceInstallAfterGravity braceType
    if {$targetPgaGal >= 0} {csvRow $statusFile [list target_pga_gal $targetPgaGal]}
    foreach {key value} [list \
        source_pga_g $sourcePeakG source_pga_gal [expr {$sourcePeakG*$g/10.0}] \
        ground_motion_scale $groundScale \
        pga_g [expr {$sourcePeakG*$groundScale}] pga_gal [expr {$sourcePeakG*$groundScale*$g/10.0}] \
        analysis_dt_s $analysisDt gravity_acceleration_mm_s2 $g \
        constraint_handler Plain convergence_test NormDispIncr \
        convergence_tolerance $testTolerance convergence_max_iterations $maxIterations \
        lateral_base_rotation_fixed $baseRotationFixed gravity_base_rotation_fixed $gravityBaseRotationFixed \
        brace_installation_stage [expr {$braceInstallAfterGravity ? "after_gravity" : "before_gravity"}]] {
        csvRow $statusFile [list $key $value]
    }
    if {$braceType eq "bflp"} {
        foreach {key value} {
            bflp_formulation series bflp_trusses_per_brace 1
            bflp_solver_policy line_search_last_successful_retry
            bflp_penalty_factor 10000.0 bflp_regularization_factor 10000.0
            brace_material_source bflp_tcl
        } {csvRow $statusFile [list $key $value]}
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

# 先写完全部模态再报告非正特征值，保留失败时的诊断数据。
proc writePeriods {path eigenvalues} {
    set channel [open $path w]
    csvRow $channel {mode eigenvalue period_s}
    set mode 0
    set unstableValue ""
    foreach value $eigenvalues {
        incr mode
        set period [expr {$value > 0 ? 2*acos(-1)/sqrt($value) : ""}]
        csvRow $channel [list $mode $value $period]
        if {$value <= 0 && $unstableValue eq ""} {set unstableValue $value}
    }
    close $channel
    if {$unstableValue ne ""} {error "Non-positive eigenvalue $unstableValue: check stability and constraints"}
}

# 重力后安装的支撑核心创建完成后，再导出材料诊断。
proc writeBraceMaterialInfo {} {
    global braceType statusFile outputDir
    if {$braceType ne "tsc"} {return}
    csvRow $statusFile {tsc_formulation coupled_self_centering_flag}
    lassign [writeTscMaterialInfo [file join $outputDir tsc_material_info.csv]] limited maximumReduction
    foreach {key value} [list \
        tsc_beta_limited_braces $limited \
        tsc_max_spacing_reduction_percent $maximumReduction \
        tsc_post_fracture_response surviving_friction_branch] {csvRow $statusFile [list $key $value]}
}

proc writeDampingInfo {modes} {
    global statusFile dampingRatio freeVibrationTime
    foreach {key value} [list \
        damping_model modal \
        modal_damping_ratio $dampingRatio modal_damping_modes $modes \
        free_vibration_time_s $freeVibrationTime \
        residual_method free_vibration_extrema_midpoint] {csvRow $statusFile [list $key $value]}
}

# 6. 自适应时程分析
proc startTransientStepping {maxDt outputDir solverLog} {
    global transientControl warningMaxSubdivisions minAnalysisDt braceType
    array set transientControl [list maxDt $maxDt nextDt $maxDt cleanSteps 0 \
        failedAttempts 0 warningSteps 0 warningCount 0 reductions 0 recoveries 0 minDt "" successfulStrategies {}]
    set transientControl(strategies) {{KrylovNewton} {KrylovNewton -maxDim 4} {NewtonLineSearch}}
    if {$braceType eq "bflp"} {
        set transientControl(strategies) {
            {NewtonLineSearch -type Bisection -tol 0.5 -maxIter 50 -minEta 0.01 -maxEta 10.0}
            {NewtonLineSearch -type Secant -tol 0.5 -maxIter 50 -minEta 0.01 -maxEta 10.0}
            {KrylovNewton -maxDim 8}
            {Broyden 8}
            {NewtonLineSearch}
            {Newton}
        }
    }
    set transientControl(warningPattern) [join {
        {R is negative in ReinforcingSteel::SetMP\(\)}
        {ReinforcingSteel::SetMP\(\) - did not converge}
        {Stuck in infinite loop.*ReinforcingSteel::SetMP\(\)}
        {bad (stress|tangent|trial strain)}
        {Large trial compressive strain}
    } |]
    set transientControl(warningFloor) [expr {max($minAnalysisDt,$maxDt/pow(2.0,$warningMaxSubdivisions))}]
    set transientControl(reader) [open $solverLog r]
    seek $transientControl(reader) 0 end
    set transientControl(events) [open [file join $outputDir adaptive_steps.csv] w]
    csvRow $transientControl(events) {time_s event attempted_dt_s next_dt_s algorithm return_code material_warning_count}
    flush $transientControl(events)
}

# 读取本次新增的材料警告；seek 用于清除日志追加前缓存的 EOF 状态。
proc transientWarnings {} {
    global transientControl
    set reader $transientControl(reader)
    seek $reader [tell $reader] start
    set count 0
    while {[gets $reader line] >= 0} {
        if {[regexp -nocase $transientControl(warningPattern) $line]} {
            incr count
        }
    }
    return $count
}

proc transientEvent {event dt nextDt strategy code warnings} {
    global transientControl
    csvRow $transientControl(events) [list [getTime] $event $dt $nextDt [join $strategy " "] $code $warnings]
    flush $transientControl(events)
    if {$event in {halve material_warning recover}} {
        puts "Adaptive step: t=[format %.6g [getTime]] s, $event, dt=[format %.6g $dt] -> [format %.6g $nextDt] s"
    }
}

# 推进一个已收敛步；失败回滚由 OpenSees 处理，外部按实际时间继续推进。
# 已提交步中的材料警告只缩小下一步，不能用 setTime 代替状态回滚。
proc transientStep {dt} {
    global testTolerance maxIterations maxSubdivisions minAnalysisDt stepRecoverySteps transientControl
    global braceType
    set strategies $transientControl(strategies)
    # Try the last successful BFLP algorithm first, then the original fallbacks.
    if {$braceType eq "bflp" && [info exists transientControl(preferredStrategy)]} {
        set position [lsearch -exact $strategies $transientControl(preferredStrategy)]
        if {$position >= 0} {
            set strategies [linsert [lreplace $strategies $position $position] 0 $transientControl(preferredStrategy)]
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
        # 警告只缩小下一步至警告下限；真实不收敛仍可继续二分。
        set nextDt [expr {min($dt,max($transientControl(warningFloor),$dt/2.0))}]
        if {$nextDt < $dt} {
            incr transientControl(reductions)
            transientEvent material_warning $dt $nextDt $strategy 0 $warnings
        } else {
            transientEvent warning_at_floor $dt $nextDt $strategy 0 $warnings
        }
    } elseif {!$hadFailure} {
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
