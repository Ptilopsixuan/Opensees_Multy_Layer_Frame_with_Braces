proc make_tsc {Fy elementTag L h theta} {
    global tsc
    set mat [expr {$elementTag*100}]
    set ptLength [expr {$tsc(PTRatio)*$L}]
    set euPT [expr {$tsc(fuPT)/$tsc(EPT)}]
    set Fpre [expr {(1+$tsc(lambdaF))*$Fy/2.0}]
    set Ffri [expr {(1-$tsc(lambdaF))*$Fy/2.0}]
    set k1 [expr {$tsc(k1Factor)*$tsc(E)*$Fy/$tsc(fy)}]
    set dFrac [expr {$tsc(driftAtFracture)*$h*cos($theta)}]
    set availableStrain [expr {2*$euPT*$tsc(PTRatio)-$dFrac/$L}]
    if {$availableStrain <= 0} {error "TSC $elementTag: insufficient PT strain reserve"}
    set k2 [expr {$Fpre/$availableStrain}]
    set ptArea [expr {$k2*$tsc(PTRatio)/$tsc(EPT)}]
    set ePTInit [expr {$Fpre/$ptArea/$tsc(EPT)/2.0}]
    set ey [expr {$Fy/$k1}]
    set eFracture [expr {($euPT-$ePTInit)*2*$ptLength/$L}]
    if {$eFracture <= $ey} {error "TSC $elementTag: fracture precedes yield"}
    set FPTMax [expr {$Fpre+(0.1-$ey)*$k2}]
    set strains [list -0.1 [expr {-$ey}] 0 $ey 0.1]
    set stresses [list [expr {-$FPTMax}] [expr {-$Fpre}] 0 $Fpre $FPTMax]
    addMaterial $elementTag ElasticMultiLinear [expr {$mat+1}] -strain {*}$strains -stress {*}$stresses
    addMaterial $elementTag MinMax [expr {$mat+2}] [expr {$mat+1}] -min [expr {-$eFracture}] -max $eFracture
    addMaterial $elementTag ElasticPP [expr {$mat+3}] [expr {$Ffri/$ey}] $ey
    addMaterial $elementTag Parallel $mat [expr {$mat+2}] [expr {$mat+3}]
    return [list 1.0 $mat]
}
