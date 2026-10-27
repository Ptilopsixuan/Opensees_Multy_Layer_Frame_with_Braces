# Elements: 2 + two-digit story + two-digit order.
geomTransf PDelta 401 1 0 0
geomTransf PDelta 402 0 0 1
geomTransf PDelta 403 0 1 0
logTag transform 401 0 column "PDelta vecxz=1 0 0"
logTag transform 402 0 beam "PDelta vecxz=0 0 1"
logTag transform 403 0 brace "PDelta vecxz=0 1 0"

for {set story 1} {$story <= $layer} {incr story} {
    set i [expr {$story-1}]
    set n [expr {10000+100*$story}]
    set e [expr {20000+100*$story}]
    set leftTop [lindex $floorLeftNodes $i]
    set rightTop [lindex $floorRightNodes $i]
    set column [lindex $columnShapes $i]
    set beam [lindex $beamShapes $i]
    set cp [hShapeProps $column]
    set bp [hShapeProps $beam]
    foreach side {0 1} {
        set offset [expr {3*$side}]
        set top [expr {$side == 0 ? $leftTop : $rightTop}]
        set a [expr {$n+1+$offset}]
        set b [expr {$n+2+$offset}]
        set c [expr {$n+3+$offset}]
        addElasticMember [expr {$e+1+$offset}] $story column-bottom-rigid $a $b $cp 401 $rigidStiffnessFactor
        addFiberMember [expr {$e+2+$offset}] $story column $b $c $column $columnFy 401
        if {$story < $layer} {
            addElasticMember [expr {$e+3+$offset}] $story column-top-rigid $c $top $cp 401 $rigidStiffnessFactor
        } else {
            logTag reserved [expr {$e+3+$offset}] $story omitted-roof-column-top "no element; zero top rigid length"
        }
    }
    set beamLeft [expr {$n+7}]
    set beamRight [expr {$n+9}]
    if {$story == $layer} {
        set beamLeft [expr {$n+47}]
        set beamRight [expr {$n+48}]
        addSpring [expr {$e+47}] $story roof-left-spring [expr {$n+7}] $beamLeft $roofSpringEnvelope
        addSpring [expr {$e+48}] $story roof-right-spring [expr {$n+9}] $beamRight $roofSpringEnvelope
    }
    addElasticMember [expr {$e+7}] $story beam-left-rigid $leftTop $beamLeft $bp 402 $rigidStiffnessFactor
    addFiberMember [expr {$e+8}] $story beam [expr {$n+7}] [expr {$n+8}] $beam $beamFy 402
    addFiberMember [expr {$e+9}] $story beam [expr {$n+8}] [expr {$n+9}] $beam $beamFy 402
    addElasticMember [expr {$e+10}] $story beam-right-rigid $beamRight $rightTop $bp 402 $rigidStiffnessFactor

    if {$story == 1} {set gravityBottom 10149} else {set gravityBottom [expr {$n-50}]}
    addElasticMember [expr {$e+50}] $story gravity-column $gravityBottom [expr {$n+50}] \
        [hShapeProps [lindex $gravityColumnShapes $i]] 401 1 $gravityColumnMultiplier
    set gp [hShapeProps [lindex $gravityBeamShapes $i]]
    addElasticMember [expr {$e+51}] $story gravity-beam-left [expr {$n+51}] [expr {$n+52}] $gp 402 1 $gravityBeamMultiplier
    addElasticMember [expr {$e+52}] $story gravity-beam-right [expr {$n+53}] [expr {$n+54}] $gp 402 1 $gravityBeamMultiplier
    addSpring [expr {$e+53}] $story gravity-left-spring [expr {$n+52}] [expr {$n+50}] $gravitySpringEnvelope
    addSpring [expr {$e+54}] $story gravity-right-spring [expr {$n+50}] [expr {$n+53}] $gravitySpringEnvelope
}
