source [file join [file dirname [file normalize [info script]]] "1.frame.tcl"]

# brace material; assume area = 1
# 10.14006/j.jzjgxb.2024.0207 Table 3
set fy 288.0
set ES 208000.0
set k1Factor 3.0
set fuPT 1945.0
set EPT 99000.0
# 10.1002/eqe.3463 Section 4.4
set DriftAtFrac 0.045
set lambdaF 0.03
set PTRatio 0.75

set ptLength [expr {$PTRatio * $braceLength}]
set euPT [expr {$fuPT / $EPT}]
set Fpre [expr {(1 + $lambdaF) / 2.0 * $targetYieldForce}]
set Ffri [expr {(1 - $lambdaF) / 2.0 * $targetYieldForce}]

set k1 [expr {$k1Factor * $ES * $targetYieldForce / $fy}]

set dFrac [expr {$DriftAtFrac * $h * cos($braceAngle)}]
set Dk2 [expr {2.0 * $euPT * $PTRatio - $dFrac / $braceLength}]
set k2 [expr {$Fpre / $Dk2}]

set ptArea [expr {$k2 * $PTRatio / $EPT}]
set ePTInit [expr {$Fpre / $ptArea / $EPT / 2.0}]
set eyS [expr {$targetYieldForce / $k1}]
set eFracture [expr {($euPT - $ePTInit) * 2.0 * $ptLength / $braceLength}]

# SelfCentering provides the coupled activation/recentering rule.
# In OpenSees 3.0 its branch spacing at equal strain is beta*Fy*(1-k2/k1),
# so this beta preserves the original 2*Ffri spacing as well as k1, k2 and forward Fy.
set tscFlagBeta [expr {2.0*$Ffri/($targetYieldForce*(1.0-$k2/$k1))}]
if {$k2 <= 0.0 || $k2 >= $k1 || $tscFlagBeta <= 0.0 || $tscFlagBeta >= 1.0 || $eFracture <= $eyS} {
    error "TSC parameters do not permit a fully recentering flag with the specified friction and stiffness"
}

uniaxialMaterial SelfCentering 30011 $k1 $k2 $targetYieldForce $tscFlagBeta
uniaxialMaterial ElasticPP 30012 [expr {$Ffri / $eyS}] $eyS

# Effective PT mechanism = total flag - friction. Only this mechanism fails;
# the independent friction branch continues after the PT fracture threshold.
# Before fracture the two friction copies cancel exactly, giving the flag.
uniaxialMaterial Parallel 30013 30011 30012 -factors 1.0 -1.0
uniaxialMaterial MinMax 30014 30013 -min [expr {-$eFracture}] -max $eFracture
uniaxialMaterial Parallel 30010 30014 30012

set area 1.0

puts "tsc.tcl loaded"
