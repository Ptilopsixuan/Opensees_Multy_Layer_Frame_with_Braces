proc make_tsc {Fy elementTag L h theta} {
    global tsc tscMaterials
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
    # Equal-strain branch spacing in OpenSees 3.0 is beta*Fy*(1-k2/k1).
    # Preserve the requested 2*Ffri spacing wherever a recentering flag permits.
    if {$k2 <= 0 || $k2 >= $k1} {error "TSC $elementTag: invalid activation stiffnesses"}
    set requestedBeta [expr {2*$Ffri/($Fy*(1-$k2/$k1))}]
    if {$requestedBeta <= 0} {error "TSC $elementTag: non-positive flag beta"}
    # The shorter first-story core slightly exceeds beta=1 with current inputs.
    # Use the limiting recentering flag and expose the exact spacing change.
    set beta [expr {min(1.0,$requestedBeta)}]
    set actualSpacing [expr {$beta*$Fy*(1-$k2/$k1)}]
    set reduction [expr {100*(2*$Ffri-$actualSpacing)/(2*$Ffri)}]
    set tscMaterials($elementTag) [dict create length $L Fy $Fy k1 $k1 k2 $k2 ey $ey Fpre $Fpre Ffri $Ffri requestedBeta $requestedBeta beta $beta requestedSpacing [expr {2*$Ffri}] actualSpacing $actualSpacing reduction $reduction fracture $eFracture]

    addMaterial $elementTag SelfCentering [expr {$mat+1}] $k1 $k2 $Fy $beta
    addMaterial $elementTag ElasticPP [expr {$mat+2}] [expr {$Ffri/$ey}] $ey
    # Effective PT mechanism = intact flag - friction. MinMax cuts only that
    # mechanism; the independent friction branch survives PT fracture.
    addMaterial $elementTag Parallel [expr {$mat+3}] [expr {$mat+1}] [expr {$mat+2}] -factors 1.0 -1.0
    addMaterial $elementTag MinMax [expr {$mat+4}] [expr {$mat+3}] -min [expr {-$eFracture}] -max $eFracture
    addMaterial $elementTag Parallel $mat [expr {$mat+4}] [expr {$mat+2}]
    return [list 1.0 $mat]
}

# Diagnostics only: report each installed core's parameters and any beta cap.
# This export does not modify materials or participate in the analysis.
proc writeTscMaterialInfo {path} {
    global tscMaterials
    set channel [open $path w]
    csvRow $channel {element length_mm yield_force_N initial_stiffness_N post_activation_stiffness_N activation_strain prestress_N friction_N requested_beta used_beta requested_branch_spacing_N actual_branch_spacing_N spacing_reduction_percent fracture_strain}
    set limited 0
    set maximumReduction 0.0
    foreach tag [lsort -integer [array names tscMaterials]] {
        set data $tscMaterials($tag)
        set row [list $tag]
        foreach key {length Fy k1 k2 ey Fpre Ffri requestedBeta beta requestedSpacing actualSpacing reduction fracture} {
            lappend row [dict get $data $key]
        }
        csvRow $channel $row
        if {[dict get $data requestedBeta] > 1} {incr limited}
        set maximumReduction [expr {max($maximumReduction,[dict get $data reduction])}]
    }
    close $channel
    return [list $limited $maximumReduction]
}
