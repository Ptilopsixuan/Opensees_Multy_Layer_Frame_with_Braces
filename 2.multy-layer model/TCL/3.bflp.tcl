# 严格对应 1.brace hysteresis/TCL/2.bflp.tcl。
# 只将固定材料号改为 elementTag*100 及其偏移；不调用单层框架文件。
# Fy 是每根支撑的目标屈服力，L 是该 truss 的初始净长。
proc make_bflp {Fy elementTag L h theta} {
    global bflp
    set mat [expr {$elementTag*100}]
    set E $bflp(E)
    set fy $bflp(fyS)
    set fu $bflp(fuS)
    set eu $bflp(euS)
    set area [expr {$Fy/$fy}]
    set ey [expr {$fy/$E}]
    set esh [expr {2*$ey}]
    set SRatio [expr {1.0/(1+2*$eu)}]
    set effectiveE [expr {$E/$SRatio}]
    set reserve [expr {$eu*$L*$SRatio}]

    addMaterial $elementTag Ratchet [expr {$mat+1}] [expr {$bflp(CkRS)*$effectiveE}] [expr {$bflp(dFT)/$L}]
    addMaterial $elementTag Elastic [expr {$mat+2}] [expr {$E/10000.0}]
    addMaterial $elementTag Parallel [expr {$mat+3}] [expr {$mat+1}] [expr {$mat+2}]
    addMaterial $elementTag ElasticPPGap [expr {$mat+4}] [expr {$E*10000}] [expr {-$fu*10000}] [expr {-$reserve/$L}]
    addMaterial $elementTag Parallel [expr {$mat+5}] [expr {$mat+3}] [expr {$mat+4}]
    addMaterial $elementTag ReinforcingSteel [expr {$mat+6}] $fy $fu $effectiveE [expr {$bflp(hS)*$effectiveE}] [expr {$esh*$SRatio}] [expr {$eu*$SRatio}]
    addMaterial $elementTag Series [expr {$mat+7}] [expr {$mat+5}] [expr {$mat+6}]
    addMaterial $elementTag ElasticPPGap [expr {$mat+8}] [expr {$E*10000}] [expr {-$fu*10000}] 0.0
    addMaterial $elementTag Parallel [expr {$mat+9}] [expr {$mat+7}] [expr {$mat+8}]
    addMaterial $elementTag ElasticPPGap [expr {$mat+10}] [expr {$E*10000}] [expr {$fu*10000}] 0.0
    set strains {-0.1 -0.00004 0}
    set stresses [list [expr {-$bflp(FSpr)/$area}] [expr {-$bflp(Fpre)/$area}] 0]
    addMaterial $elementTag ElasticMultiLinear [expr {$mat+11}] -strain {*}$strains -stress {*}$stresses
    addMaterial $elementTag Parallel [expr {$mat+12}] [expr {$mat+11}] [expr {$mat+10}]
    addMaterial $elementTag Series $mat [expr {$mat+9}] [expr {$mat+12}]
    return [list $area $mat]
}
