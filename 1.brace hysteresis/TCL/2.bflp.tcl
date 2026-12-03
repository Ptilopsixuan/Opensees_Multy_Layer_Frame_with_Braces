source [file join [file dirname [file normalize [info script]]] "1.frame.tcl"]
# ======================================================================
# ============================== Parameters ============================
# ======================================================================
# set lambdaF [expr {30000.0 / $targetYieldForce}]
set lambdaF 0.05

set CkRS 3.0
set dFT 3
set deltaSC 0.045
# ======================================================================

# Dissipation Steel
set fyS 212.0
set fuS 438.0
set Es 197000.0
set eyS [expr {$fyS / $Es}]
set eshS [expr {(1 + 13) * $eyS}]
set hS 0.011; # Esh / Es
set euS 0.4
set yieldArea [expr {$targetYieldForce / $fyS}]

# Ratchet
set SRatio [expr 1 / (1 + 2 * $euS)]
set EsEff [expr {$Es / $SRatio}]
set lS [expr {$braceLength * $SRatio}]
set dReserve [expr {$euS * $lS}]
set reserveRatio [expr {$dReserve / $braceLength}]

# Disk Spring
set Fpre [expr {$lambdaF * $targetYieldForce}]
set FuSpr [expr {2.0 * $Fpre}]
set dSprPreOne 1.44
set dSprAllOne 3.6
set hSprOne 9.6
set dSprEffOne [expr {$dSprAllOne - $dSprPreOne}]
set kSprOne [expr {($FuSpr - $Fpre) / $dSprEffOne}]
set N [expr {int(ceil($deltaSC * $h * cos($braceAngle) / $dSprEffOne) * 2)}]
set dSprEff [expr {$dSprEffOne * $N}]
set dSprPre [expr {$dSprPreOne * $N}]
set kSpr [expr {$kSprOne / $N}]

# Sleeve
set Esleeve 200000.0
set Lsleeve [expr {($hSprOne - $dSprPreOne) * $N}]
set fysleeve 350.0
set Asleeve [expr {5 * $targetYieldForce / $fysleeve}]
set ksleeve [expr {$Esleeve * $Asleeve / $Lsleeve}]
set Dopen [expr {$Fpre / $ksleeve}]
set eopen [expr {$Dopen / $braceLength}]
set ecomp [expr {($Dopen + $dSprEff) / $braceLength}]

uniaxialMaterial Ratchet 30011 [expr {$CkRS * $EsEff}] [expr {$dFT / $braceLength}] 2
uniaxialMaterial Elastic 30012 [expr {$Es / 10000.0}]
uniaxialMaterial Parallel 30013 30011 30012
uniaxialMaterial ElasticPPGap 30014 [expr {$Es * 10000.0}] [expr {-$fuS * 10000.0}] [expr {-$dReserve / $braceLength}]
uniaxialMaterial Parallel 30015 30013 30014
uniaxialMaterial ReinforcingSteel 30016 $fyS $fuS $EsEff [expr {$hS * $EsEff}] [expr {$eshS * $SRatio}] [expr {$euS * $SRatio}]
uniaxialMaterial Series 30017 30015 30016
uniaxialMaterial ElasticPPGap 30018 [expr {$Es * 10000.0}] [expr {-$fuS * 10000.0}] 0.0
uniaxialMaterial Parallel 30019 30017 30018

# Disk Spring & Sleeve
set sprStrains [list [expr {-1.0}] [expr {-$ecomp}] [expr {-$eopen}] 0.0 1.0]
set sprStresses [list [expr {-2 * $FuSpr / $yieldArea}] [expr {-$FuSpr / $yieldArea}] [expr {-$Fpre / $yieldArea}] 0.0 [expr {$ksleeve * $braceLength / $yieldArea}]]
uniaxialMaterial ElasticMultiLinear 30020 -strain {*}$sprStrains -stress {*}$sprStresses
# uniaxialMaterial ElasticPPGap 30021 [expr {$Es * 10000.0}] [expr {$fuS * 10000.0}] 0.0
# uniaxialMaterial Parallel 30022 30021 30020
# uniaxialMaterial ElasticPPGap 30023 [expr {$Es * 10000.0}] [expr {-$fuS * 10000.0}] [expr {-$ecomp}]
# uniaxialMaterial Parallel 30024 30022 30023

uniaxialMaterial Series 30010 30019 30020
set area $yieldArea
puts "bflp.tcl loaded"
