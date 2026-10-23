# Return {area_mm2 finalMaterialTag}. Each call owns a separate material block.
proc make_brb {Fy elementTag L h theta} {
    global brb
    set mat [expr {$elementTag*100}]
    set area [expr {$Fy/$brb(fy)}]
    set effectiveE [expr {$brb(E)/$brb(coreRatio)}]
    set fatigueE0 [expr {$brb(fatigueE0)*$brb(coreRatio)}]
    addMaterial $elementTag Steel02 [expr {$mat+1}] $brb(fy) $effectiveE $brb(b) $brb(R0) $brb(CR1) $brb(CR2) $brb(a1) $brb(a2) $brb(a3) $brb(a4)
    addMaterial $elementTag Fatigue $mat [expr {$mat+1}] -E0 $fatigueE0 -m $brb(fatigueM)
    return [list $area $mat]
}
