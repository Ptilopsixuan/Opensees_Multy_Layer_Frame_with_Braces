proc make_bflp {Fy elementTag L h theta} {
    global bflp bflpFormulation
    set explicit [expr {[info exists bflpFormulation] && $bflpFormulation eq "explicit"}]
    set mat [expr {$elementTag*100}]
    set E $bflp(E)
    set fy $bflp(fyS)
    set fu $bflp(fuS)
    set eu $bflp(euS)
    set area [expr {$Fy/$fy}]
    set ey [expr {$fy/$E}]
    set esh [expr {(1 + 13)*$ey}]
    set SRatio [expr {1.0/(1+2*$eu)}]
    set effectiveE [expr {$E/$SRatio}]
    set reserve [expr {$eu*$L*$SRatio}]
    set penalty $bflp(penaltyFactor)

    # Disc-spring stack and sleeve follow the single-story BFLP method.
    set Fpre $bflp(Fpre)
    set dSprEffOne [expr {$bflp(dSprAllOne)-$bflp(dSprPreOne)}]
    if {$dSprEffOne <= 0 || $bflp(hSprOne) <= $bflp(dSprPreOne) || $Fpre <= 0 || $bflp(FuSpr) <= $Fpre} {
        error "BFLP $elementTag: invalid disc-spring parameters"
    }
    set N [expr {int(ceil($bflp(deltaSC)*$h*cos($theta)/$dSprEffOne))}]
    if {$N < 1} {error "BFLP $elementTag: spring count must be positive"}
    set dSprEff [expr {$dSprEffOne*$N}]
    set Lsleeve [expr {($bflp(hSprOne)-$bflp(dSprPreOne))*$N}]
    set Asleeve [expr {$Fy/$bflp(fysleeve)}]
    set ksleeve [expr {$bflp(Esleeve)*$Asleeve/$Lsleeve}]
    set Dopen [expr {$Fpre/$ksleeve}]
    set eopen [expr {$Dopen/$L}]
    set ecomp [expr {($Dopen+$dSprEff)/$L}]

    # Energy-dissipating branch: ratchet and reinforcing steel in series.
    addMaterial $elementTag Ratchet [expr {$mat+1}] [expr {$bflp(CkRS)*$effectiveE}] [expr {$bflp(dFT)/$L}]
    addMaterial $elementTag Elastic [expr {$mat+2}] [expr {$E/$bflp(regularizationFactor)}]
    addMaterial $elementTag Parallel [expr {$mat+3}] [expr {$mat+1}] [expr {$mat+2}]
    addMaterial $elementTag ElasticPPGap [expr {$mat+4}] [expr {$E*$penalty}] [expr {-$fu*$penalty}] [expr {-$reserve/$L}]
    addMaterial $elementTag Parallel [expr {$mat+5}] [expr {$mat+3}] [expr {$mat+4}]
    addMaterial $elementTag ReinforcingSteel [expr {$mat+6}] $fy $fu $effectiveE [expr {$bflp(hS)*$effectiveE}] [expr {$esh*$SRatio}] [expr {$eu*$SRatio}]
    if {!$explicit} {addMaterial $elementTag Series [expr {$mat+7}] [expr {$mat+5}] [expr {$mat+6}]}
    # The explicit bypass spans 2L; double E to retain its force/extension law.
    addMaterial $elementTag ElasticPPGap [expr {$mat+8}] [expr {$E*$penalty*($explicit ? 2.0 : 1.0)}] [expr {-$fu*$penalty}] 0.0
    if {!$explicit} {addMaterial $elementTag Parallel [expr {$mat+9}] [expr {$mat+7}] [expr {$mat+8}]}

    # Spring branch: sleeve opening followed by disc-spring compression.
    addMaterial $elementTag ElasticPPGap [expr {$mat+10}] [expr {$E*$penalty}] [expr {$fu*$penalty}] 0.0
    set strains [list [expr {-1.0}] [expr {-$ecomp}] [expr {-$eopen}] 0.0]
    set stresses [list [expr {-2*$bflp(FuSpr)/$area}] [expr {-$bflp(FuSpr)/$area}] [expr {-$Fpre/$area}] 0.0]
    addMaterial $elementTag ElasticMultiLinear [expr {$mat+11}] -strain {*}$strains -stress {*}$stresses
    addMaterial $elementTag Parallel [expr {$mat+12}] [expr {$mat+11}] [expr {$mat+10}]

    # Compression stop engages once the disc-spring stack is compacted.
    # addMaterial $elementTag ElasticPPGap [expr {$mat+13}] [expr {$E*10000}] [expr {-$fu*10000}] [expr {-$ecomp}]
    # addMaterial $elementTag Parallel [expr {$mat+14}] [expr {$mat+12}] [expr {$mat+13}]
    # addMaterial $elementTag Series $mat [expr {$mat+9}] [expr {$mat+14}]
    if {$explicit} {return [list $area [expr {$mat+12}]]}
    addMaterial $elementTag Series $mat [expr {$mat+9}] [expr {$mat+12}]
    return [list $area $mat]
}

source [file join [file dirname [info script]] 3.bflp-network.tcl]
