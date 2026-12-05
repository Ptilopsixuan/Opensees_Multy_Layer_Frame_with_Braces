proc make_bflp {Fy elementTag L h theta} {
    global bflp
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

    # Disc-spring stack and sleeve follow the single-story BFLP method.
    set preRatio $bflp(preRatio)
    set Fpre [expr {$Fy*$preRatio}]
    # Scale the disc-spring capacity with this brace's preload.
    set FuSpr [expr {2.0*$Fpre}]
    set dSprEffOne [expr {$bflp(dSprAllOne)-$bflp(dSprPreOne)}]
    if {$dSprEffOne <= 0 || $bflp(hSprOne) <= $bflp(dSprPreOne) || $Fpre <= 0 || $FuSpr <= $Fpre} {
        error "BFLP $elementTag: invalid disc-spring parameters"
    }
    set N [expr {int(ceil($bflp(deltaSC)*$h*cos($theta)/$dSprEffOne)*2)}]
    if {$N < 1} {error "BFLP $elementTag: spring count must be positive"}
    set dSprEff [expr {$dSprEffOne*$N}]
    set Lsleeve [expr {($bflp(hSprOne)-$bflp(dSprPreOne))*$N}]
    set Asleeve [expr {$Fy/$bflp(fysleeve)}]
    set ksleeve [expr {$bflp(Esleeve)*$Asleeve/$Lsleeve*5}]
    set Dopen [expr {$Fpre/$ksleeve}]
    set eopen [expr {$Dopen/$L}]
    set ecomp [expr {($Dopen+$dSprEff)/$L}]

    # Energy-dissipating branch: ratchet and reinforcing steel in series.
    # Fixed numerical stiffness factors match the single-story brace.
    addMaterial $elementTag Ratchet [expr {$mat+1}] [expr {$bflp(CkRS)*$effectiveE}] [expr {$bflp(dFT)/$L}] 2
    addMaterial $elementTag Elastic [expr {$mat+2}] [expr {$E/10000.0}]
    addMaterial $elementTag Parallel [expr {$mat+3}] [expr {$mat+1}] [expr {$mat+2}]
    addMaterial $elementTag ElasticPPGap [expr {$mat+4}] [expr {$E*10000.0}] [expr {-$fu*10000.0}] [expr {-$reserve/$L}]
    addMaterial $elementTag Parallel [expr {$mat+5}] [expr {$mat+3}] [expr {$mat+4}]
    addMaterial $elementTag ReinforcingSteel [expr {$mat+6}] $fy $fu $effectiveE [expr {$bflp(hS)*$effectiveE}] [expr {$esh*$SRatio}] [expr {$eu*$SRatio}]
    addMaterial $elementTag Series [expr {$mat+7}] [expr {$mat+5}] [expr {$mat+6}]
    addMaterial $elementTag ElasticPPGap [expr {$mat+8}] [expr {$E*10000.0}] [expr {-$fu*10000.0}] 0.0
    addMaterial $elementTag Parallel [expr {$mat+9}] [expr {$mat+7}] [expr {$mat+8}]

    # Spring branch: sleeve opening followed by disc-spring compression.
    # addMaterial $elementTag ElasticPPGap [expr {$mat+11}] [expr {$E*10000.0}] [expr {$fu*10000.0}] 0.0
    set strains [list [expr {-1.0}] [expr {-$ecomp}] [expr {-$eopen}] 0.0 1.0]
    set stresses [list [expr {-2*$FuSpr/$area}] [expr {-$FuSpr/$area}] [expr {-$Fpre/$area}] 0.0 [expr {$ksleeve*$L/$area}]]
    addMaterial $elementTag ElasticMultiLinear [expr {$mat+10}] -strain {*}$strains -stress {*}$stresses
    # addMaterial $elementTag Parallel [expr {$mat+12}] [expr {$mat+11}] [expr {$mat+10}]

    # Compression stop engages once the disc-spring stack is compacted.
    # addMaterial $elementTag ElasticPPGap [expr {$mat+13}] [expr {$E*10000}] [expr {-$fu*10000}] [expr {-$ecomp}]
    # addMaterial $elementTag Parallel [expr {$mat+14}] [expr {$mat+12}] [expr {$mat+13}]
    # addMaterial $elementTag Series $mat [expr {$mat+9}] [expr {$mat+14}]
    addMaterial $elementTag Series $mat [expr {$mat+9}] [expr {$mat+10}]
    return [list $area $mat]
}
