proc make_lpsc {Fy elementTag L h theta} {
    global lpsc
    set mat [expr {$elementTag*100}]
    set E $lpsc(E)
    set fy $lpsc(fyS)
    set preRatio $lpsc(preRatio)
    set Fpre [expr {$Fy*$preRatio}]
    # Scale the disc-spring capacity with this brace's preload.
    set FuSpr [expr {2.0*$Fpre}]
    set CkRS $lpsc(CkRS)
    set ey [expr {$fy/$E}]
    set esh [expr {(1 + 13)*$ey}]
    set SRatio [expr {0.7/(1+$lpsc(euS))}]
    set lS [expr {$L*$SRatio}]
    set lPT [expr {$L*$lpsc(PTRatio)}]
    set eyPT [expr {$lpsc(fyPT)/$lpsc(EPT)}]
    set deltaSC [expr {$lpsc(deltaSC)*$h*cos($theta)}]
    set dSprOne [expr {$lpsc(dSprAllOne)-$lpsc(dSprPreOne)}]
    if {$dSprOne <= 0 || $Fpre <= 0 || $FuSpr <= $Fpre} {
        error "LPSC $elementTag: invalid disc-spring parameters"
    }
    set N [expr {int(ceil(($deltaSC-$eyPT*$lPT)/$dSprOne))}]
    if {$N < 1 || $Fy <= $Fpre} {error "LPSC $elementTag: invalid spring count or yield force"}
    set dSprEff [expr {$dSprOne*$N}]
    set dSprPre [expr {$lpsc(dSprPreOne)*$N}]
    set kSpr [expr {($FuSpr-$Fpre)/$dSprEff}]
    set dPTPre [expr {$dSprEff+$eyPT*$lPT-$deltaSC}]
    if {$dPTPre <= 0} {error "LPSC $elementTag: PT pre-extension must be positive"}
    set kPT [expr {$Fpre/$dPTPre}]
    set APT [expr {$kPT*$lPT/$lpsc(EPT)}]
    set k1 [expr {($Fy-$Fpre)/$ey/$lS*$CkRS/($CkRS+1)}]
    set k3 [expr {$kPT*$kSpr/($kPT+$kSpr)}]
    set kS [expr {($k1-$k3)*($CkRS+1)/$CkRS}]
    set AS [expr {$kS*$lS/$E}]
    set fpre [expr {$Fpre/$APT}]
    set fuSpr [expr {$FuSpr/$APT}]
    if {$AS <= 0 || $fpre >= $lpsc(fyPT)} {error "LPSC $elementTag: invalid ED area or PT prestress"}

    # Self-centering branch: PT steel + disc springs in series.
    addMaterial $elementTag Steel01 [expr {$mat+1}] [expr {$lpsc(fyPT)-$fpre}] $lpsc(EPT) 0.001
    set strains [list -1 [expr {-$dSprPre/$lPT}] 0 [expr {$dSprEff/$lPT}] [expr {($dSprEff+0.01)/$lPT}]]
    set stresses [list [expr {-2*$fpre}] [expr {-$fpre}] 0 [expr {$fuSpr-$fpre}] $fuSpr]
    addMaterial $elementTag ElasticMultiLinear [expr {$mat+2}] -strain {*}$strains -stress {*}$stresses
    addMaterial $elementTag Series [expr {$mat+3}] [expr {$mat+1}] [expr {$mat+2}]

    # Small supplemental branch used by the existing hysteresis example.
    # Fixed auxiliary stiffness divisors match the single-story brace.
    set Dopen [expr {$Fpre/$Fy*$lS*$fy/$E/3.0}]
    set eopen [expr {$Dopen/$lPT}]
    set fadj [expr {$fpre-$k3*$Dopen/$APT}]
    addMaterial $elementTag ElasticBilin [expr {$mat+4}] [expr {$fadj/$eopen}] [expr {$lpsc(EPT)/10000.0}] $eopen
    addMaterial $elementTag Parallel [expr {$mat+5}] [expr {$mat+3}] [expr {$mat+4}]

    # Energy-dissipating branch: ratchet + reinforcing steel.
    addMaterial $elementTag Ratchet [expr {$mat+6}] [expr {$CkRS*$E}] [expr {$lpsc(dFT)/$lS}]
    addMaterial $elementTag Elastic [expr {$mat+7}] [expr {$E/10000.0}]
    addMaterial $elementTag Parallel [expr {$mat+8}] [expr {$mat+6}] [expr {$mat+7}]
    addMaterial $elementTag ReinforcingSteel [expr {$mat+9}] $fy $lpsc(fuS) $E [expr {$lpsc(hS)*$E}] $esh $lpsc(euS)
    addMaterial $elementTag MinMax [expr {$mat+10}] [expr {$mat+9}] -max $lpsc(euS)
    addMaterial $elementTag Elastic [expr {$mat+11}] [expr {$E/10000.0}]
    addMaterial $elementTag Parallel [expr {$mat+12}] [expr {$mat+10}] [expr {$mat+11}]
    addMaterial $elementTag Series [expr {$mat+13}] [expr {$mat+8}] [expr {$mat+12}]
    addMaterial $elementTag LPSCED $mat $lpsc(PTRatio) $SRatio [expr {$APT/$AS}] [expr {$mat+5}] [expr {$mat+13}]
    return [list $AS $mat]
}
