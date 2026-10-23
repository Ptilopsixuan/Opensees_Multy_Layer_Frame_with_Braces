# Equivalent area=1, so material stress numerically represents axial force.
proc make_csc {Fy elementTag L h theta} {
    global csc
    set mat [expr {$elementTag*100}]
    set euPT [expr {$csc(fuPT)/$csc(EPT)}]
    set Fpre [expr {(1+$csc(lambdaF))*$Fy/2.0}]
    set k1 [expr {$csc(k1Factor)*$csc(E)*$Fy/$csc(fy)}]
    set dFuse [expr {$csc(driftAtFuse)*$h*cos($theta)}]
    set eSlip [expr {$dFuse/$L}]
    set availableStrain [expr {$euPT*$csc(PTRatio)-$csc(lambdaD)*$eSlip}]
    if {$availableStrain <= 0} {error "CSC $elementTag: insufficient PT strain reserve"}
    set k2 [expr {$Fpre/$availableStrain}]
    addMaterial $elementTag SelfCentering $mat $k1 $k2 $Fy [expr {1-$csc(lambdaF)}] $eSlip
    return [list 1.0 $mat]
}
