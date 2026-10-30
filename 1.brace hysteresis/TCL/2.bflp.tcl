source [file join [file dirname [file normalize [info script]]] "1.frame.tcl"]

if {![info exists bflpFormulation]} {set bflpFormulation explicit}
if {$bflpFormulation ni {explicit series}} {error "bflpFormulation must be explicit or series"}
# Preserve this single-story example's original coefficients and physical inputs.
set bflpPenaltyFactor 10000.0
set bflpRegularizationFactor 10000.0
set explicitBflp [expr {$bflpFormulation eq "explicit"}]
set lambdaF [expr {30000.0 / $targetYieldForce}]
set CkRS 3.0
set dFT 3
set deltaSC 0.045

set fyS 212.0
set fuS 438.0
set Es 197000.0
set eyS [expr {$fyS / $Es}]
set eshS [expr {(1 + 13) * $eyS}]
set hS 0.011; # Esh / Es
set euS 0.4
set yieldArea [expr {$targetYieldForce / $fyS}]

set SRatio [expr 1 / (1 + 2 * $euS)]
set EsEff [expr {$Es / $SRatio}]
set lS [expr {$braceLength * $SRatio}]
set dReserve [expr {$euS * $lS}]
set reserveRatio [expr {$dReserve / $braceLength}]

# Spr
set Fpre [expr $lambdaF * $targetYieldForce]
set FuSpr 64000.0
set dSprPreOne 1.44
set dSprAllOne 3.6
set hSprOne 9.6
set dSprEffOne [expr {$dSprAllOne - $dSprPreOne}]
set kSprOne [expr {($FuSpr - $Fpre) / $dSprEffOne}]
set N [expr {ceil($deltaSC * $h * cos($braceAngle) / $dSprEffOne)}]
set dSprEff [expr {$dSprEffOne * $N}]
set dSprPre [expr {$dSprPreOne * $N}]
set kSpr [expr {$kSprOne / $N}]

# Sleeve
set Esleeve 200000.0
set Lsleeve [expr {($hSprOne - $dSprPreOne) * $N}]
set fysleeve 350.0
set Asleeve [expr {$targetYieldForce / $fysleeve}]
set ksleeve [expr {$Esleeve * $Asleeve / $Lsleeve}]
set Dopen [expr {$Fpre / $ksleeve}]
set eopen [expr {$Dopen / $braceLength}]
set ecomp [expr {($Dopen + $dSprEff) / $braceLength}]

uniaxialMaterial Ratchet 30011 [expr {$CkRS * $EsEff}] [expr {$dFT / $braceLength}]
uniaxialMaterial Elastic 30012 [expr {$Es / $bflpRegularizationFactor}]
uniaxialMaterial Parallel 30013 30011 30012
uniaxialMaterial ElasticPPGap 30014 [expr {$Es * $bflpPenaltyFactor}] [expr {-$fuS * $bflpPenaltyFactor}] [expr {-$dReserve / $braceLength}]
uniaxialMaterial Parallel 30015 30013 30014
uniaxialMaterial ReinforcingSteel 30016 $fyS $fuS $EsEff [expr {$hS * $EsEff}] [expr {$eshS * $SRatio}] [expr {$euS * $SRatio}]
if {!$explicitBflp} {uniaxialMaterial Series 30017 30015 30016}
# The explicit bypass spans 2L; 2E preserves its force/extension law.
uniaxialMaterial ElasticPPGap 30018 [expr {$Es * $bflpPenaltyFactor * ($explicitBflp ? 2.0 : 1.0)}] [expr {-$fuS * $bflpPenaltyFactor}] 0.0
if {!$explicitBflp} {uniaxialMaterial Parallel 30019 30017 30018}

uniaxialMaterial ElasticPPGap 30020 [expr {$Es * $bflpPenaltyFactor}] [expr {$fuS * $bflpPenaltyFactor}] 0.0
set sprStrains [list [expr {-1.0}] [expr {-$ecomp}] [expr {-$eopen}] 0.0]
set sprStresses [list [expr {-2 * $FuSpr / $yieldArea}] [expr {-$FuSpr / $yieldArea}] [expr {-$Fpre / $yieldArea}] 0.0]
uniaxialMaterial ElasticMultiLinear 30021 -strain {*}$sprStrains -stress {*}$sprStresses
uniaxialMaterial Parallel 30022 30021 30020
# uniaxialMaterial ElasticPPGap 30023 [expr {$Es * 10000.0}] [expr {-$fuS * 10000.0}] [expr {-$ecomp}]
# uniaxialMaterial Parallel 30024 30022 30023

if {!$explicitBflp} {uniaxialMaterial Series 30010 30019 30022}
set area $yieldArea
source [file join [file dirname [file normalize [info script]]] "2.bflp-network.tcl"]
puts "bflp.tcl loaded"
