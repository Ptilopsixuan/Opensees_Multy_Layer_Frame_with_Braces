# 对应旧 Python 的 braces.py::BFLPSCBrace，参数公式来自 design.py，
# 默认常数来自 config.py::BraceDesignInput。保留本项目的单元、材料编号。
# 与 bflp 的区别包括：没有微小弹性分支、三处限位为 ElasticMultiLinear，
# 钢材、预压力、滑移量及弹簧拐点也按旧 Python 设置。

# 对应 Python 的 _one_sided_stop：接触侧为有限弹性刚度，另一侧应力为零。
# force 仅决定插值点的位置，不是 ElasticPPGap 的塑性屈服上限。
proc addBflp2Stop {owner tag side gap stiffness force} {
    set stiffness [expr {abs($stiffness)}]
    set force [expr {abs($force)}]
    if {$stiffness <= 0 || $force <= 0} {error "BFLP2 stop stiffness and force must be positive"}
    set delta [expr {max($force/$stiffness,1.0e-9)}]
    if {$side eq "compression"} {
        set strains [list [expr {$gap-$delta}] $gap [expr {max(0.0,$gap+$delta)}]]
        set stresses [list [expr {-$force}] 0.0 0.0]
    } elseif {$side eq "tension"} {
        set strains [list [expr {min(0.0,$gap-$delta)}] $gap [expr {$gap+$delta}]]
        set stresses [list 0.0 0.0 $force]
    } else {
        error "BFLP2 stop side must be compression or tension"
    }
    # 与 Python 相同：合并相距不超过 1e-12 的应变点，避免重复横坐标。
    set cleanStrains {}
    set cleanStresses {}
    foreach strain $strains stress $stresses {
        if {[llength $cleanStrains] && abs($strain-[lindex $cleanStrains end]) <= 1.0e-12} {
            lset cleanStrains end $strain
            lset cleanStresses end $stress
        } else {
            lappend cleanStrains $strain
            lappend cleanStresses $stress
        }
    }
    addMaterial $owner ElasticMultiLinear $tag -strain {*}$cleanStrains -stress {*}$cleanStresses
}

proc make_bflp2 {Fy elementTag L h theta} {
    global bflp2
    set mat [expr {$elementTag*100}]
    set E $bflp2(E)
    set fy $bflp2(fyS)
    set fu $bflp2(fuS)
    set area [expr {$Fy/$fy}]
    # design.py: l_ed = l_brace/1.8，预留长度 = 0.4*l_ed。
    set edLength [expr {$L/$bflp2(edLengthDivisor)}]
    set edRatio [expr {$edLength/$L}]
    set reserveGap [expr {-$bflp2(reservedLengthFactor)*$edLength/$L}]
    set effectiveE [expr {$E/$edRatio}]
    set gapStiffness [expr {$bflp2(CkRS)*$effectiveE*$bflp2(enlargeFactor)}]
    set gapForce [expr {$fu*$bflp2(enlargeFactor)}]

    addMaterial $elementTag Ratchet [expr {$mat+1}] [expr {$bflp2(CkRS)*$effectiveE}] [expr {$bflp2(dFT)/$L}] 0.0 2
    addBflp2Stop $elementTag [expr {$mat+2}] compression $reserveGap $gapStiffness $gapForce
    addMaterial $elementTag Parallel [expr {$mat+3}] [expr {$mat+1}] [expr {$mat+2}]
    addMaterial $elementTag ReinforcingSteel [expr {$mat+4}] $fy $fu $effectiveE \
        [expr {$bflp2(hS)*$effectiveE}] \
        [expr {($fy/$E+$bflp2(epsilonPlatform))*$edRatio}] [expr {$bflp2(euS)*$edRatio}]
    addMaterial $elementTag Series [expr {$mat+5}] [expr {$mat+3}] [expr {$mat+4}]
    addBflp2Stop $elementTag [expr {$mat+6}] compression 0.0 $gapStiffness $gapForce
    addMaterial $elementTag Parallel [expr {$mat+7}] [expr {$mat+5}] [expr {$mat+6}]
    addBflp2Stop $elementTag [expr {$mat+9}] tension 0.0 $gapStiffness $gapForce
    set strains {-0.10 -0.004 0.0}
    set stresses [list [expr {-$bflp2(FSpr)/$area}] [expr {-$bflp2(Fpre)/$area}] 0.0]
    addMaterial $elementTag ElasticMultiLinear [expr {$mat+10}] -strain {*}$strains -stress {*}$stresses
    addMaterial $elementTag Parallel [expr {$mat+8}] [expr {$mat+9}] [expr {$mat+10}]
    addMaterial $elementTag Series $mat [expr {$mat+7}] [expr {$mat+8}]
    return [list $area $mat]
}
