# Source frame node.tcl first. Units: mm, N, s, t.
# Elastic members; nonlinear rotational springs retain the original laws.
# Brace materials belong to the brace material script, which must not wipe
# or rebuild the model (the single-story 2.*.tcl scripts do both).
# Workflow: source nodes -> source elements -> define per-story brace
# materials -> frameElements::addBraces $braceAreas $braceMaterialTags.
if {![info exists layer] || [llength [getNodeTags]] == 0} {
    error "Source frame node.tcl before frame element.tcl"
}
if {[info exists braceAreas] != [info exists braceMaterialTags]} {
    error "Provide both braceAreas and braceMaterialTags, or define both later"
}

namespace eval frameElements {
    variable tags {}
    variable braceCores {}
    variable braceTags {}
}

# Properties: A J Iy Iz. Local z is normal to the X-Z frame for both
# columns and beams, so Iz is the strong-axis bending inertia.
# J retains the original model's polar-inertia approximation.
set columnProperties {
    {33312.74 1236501004.068483 352792689.580117 883708314.488366}
    {33312.74 1236501004.068483 352792689.580117 883708314.488366}
    {29977.74 1100499874.207650 312746022.603450 787753851.604200}
    {29977.74 1100499874.207650 312746022.603450 787753851.604200}
    {24803.04 859438306.947733 226726523.287200 632711783.660533}
    {24803.04 859438306.947733 226726523.287200 632711783.660533}
    {24803.04 859438306.947733 226726523.287200 632711783.660533}
    {24803.04 859438306.947733 226726523.287200 632711783.660533}
    {24803.04 859438306.947733 226726523.287200 632711783.660533}
}
set beamProperties {
    {7485.88 223494210.051833 12045943.029433 211448267.022400}
    {6746.90 195060325.801417 10258986.185417 184801339.616000}
    {6746.90 195060325.801417 10258986.185417 184801339.616000}
    {6746.90 195060325.801417 10258986.185417 184801339.616000}
    {6746.90 195060325.801417 10258986.185417 184801339.616000}
    {6746.90 195060325.801417 10258986.185417 184801339.616000}
    {6746.90 195060325.801417 10258986.185417 184801339.616000}
    {6746.90 195060325.801417 10258986.185417 184801339.616000}
    {5807.20 158512534.749333 5133040.733333 153379494.016000}
}
set gravityColumnProperties {
    {233189.18 8655507028.479382 2469548827.060816 6185958201.418566}
    {233189.18 8655507028.479382 2469548827.060816 6185958201.418566}
    {209844.18 7703499119.453549 2189222158.224150 5514276961.229400}
    {209844.18 7703499119.453549 2189222158.224150 5514276961.229400}
    {142965.34 4847447824.833250 1299186695.250383 3548261129.582866}
    {142965.34 4847447824.833250 1299186695.250383 3548261129.582866}
    {142965.34 4847447824.833250 1299186695.250383 3548261129.582866}
    {142965.34 4847447824.833250 1299186695.250383 3548261129.582866}
    {79611.70 2147491592.380750 313699301.227083 1833792291.153666}
}
set gravityBeamProperties {
    {31882.24 828179960.358400 26213623.432533 801966336.925867}
    {31882.24 828179960.358400 26213623.432533 801966336.925867}
    {31882.24 828179960.358400 26213623.432533 801966336.925867}
    {31882.24 828179960.358400 26213623.432533 801966336.925867}
    {31882.24 828179960.358400 26213623.432533 801966336.925867}
    {31882.24 828179960.358400 26213623.432533 801966336.925867}
    {31882.24 828179960.358400 26213623.432533 801966336.925867}
    {31882.24 828179960.358400 26213623.432533 801966336.925867}
    {26512.20 537204925.899417 18897175.414000 518307750.485417}
}
set braceRigidProperties {
    {12656.96 193775863.726933 96887931.863467 96887931.863467}
    {12656.96 193775863.726933 96887931.863467 96887931.863467}
    {12656.96 193775863.726933 96887931.863467 96887931.863467}
    {11153.28 132774593.536000 66387296.768000 66387296.768000}
    {11153.28 132774593.536000 66387296.768000 66387296.768000}
    {11153.28 132774593.536000 66387296.768000 66387296.768000}
    {7835.20 72332581.482667 36166290.741333 36166290.741333}
    {7835.20 72332581.482667 36166290.741333 36166290.741333}
    {7835.20 72332581.482667 36166290.741333 36166290.741333}
}
if {$layer > [llength $columnProperties]} {
    error "Provide section properties for all $layer stories"
}
set frameElasticModulus 200000.0
set frameShearModulus 79000.0
set rigidSegmentStiffnessFactor 10.0

proc frameElements::addElastic {tag nodeI nodeJ properties transfTag {factor 1.0}} {
    variable tags
    lassign $properties area torsion iy iz
    element elasticBeamColumn $tag $nodeI $nodeJ $area \
        [expr {$::frameElasticModulus * $factor}] \
        [expr {$::frameShearModulus * $factor}] $torsion $iy $iz $transfTag
    lappend tags $tag
}

geomTransf PDelta 401 1 0 0
geomTransf PDelta 402 0 0 1
geomTransf Linear 403 0 1 0

uniaxialMaterial Pinching4 200001 3800000.0 0.0042 7500000.0 0.05 7500000.0 0.097 750000.0 0.1067 0.3 0.2 0.05 1.2 0.0 1.0 1.0 0.2 1.0 0.0 1.4 1.0 0.1 1.5 0.0 1.0 1.0 0.1 2.0 energy
uniaxialMaterial Pinching4 200002 5500000.0 0.0042 11000000.0 0.05 11000000.0 0.1 1100000.0 0.11 0.3 0.2 0.05 1.2 0.0 1.0 1.0 0.2 1.0 0.0 1.4 1.0 0.1 1.5 0.0 1.0 1.0 0.1 2.0 energy

# Element tags: 5 + two-digit story + two-digit member number.
# 01...06 columns, 07...09 beam, 10/11 roof springs,
# 21...26 brace assemblies (22/25 cores), 50...54 gravity frame.
for {set i 0} {$i < $layer} {incr i} {
    set n [expr {10100 + 100 * $i}]
    set e [expr {50100 + 100 * $i}]
    if {$i == $layer - 1} {
        set leftTop [expr {$n + 3}]
        set rightTop [expr {$n + 6}]
    } else {
        set leftTop [expr {$n + 101}]
        set rightTop [expr {$n + 104}]
    }
    set cp [lindex $columnProperties $i]
    set bp [lindex $beamProperties $i]
    set rp [lindex $braceRigidProperties $i]
    foreach offset {0 3} firstTag {1 4} top [list $leftTop $rightTop] {
        frameElements::addElastic [expr {$e + $firstTag}] [expr {$n + 1 + $offset}] [expr {$n + 2 + $offset}] $cp 401 $rigidSegmentStiffnessFactor
        frameElements::addElastic [expr {$e + $firstTag + 1}] [expr {$n + 2 + $offset}] [expr {$n + 3 + $offset}] $cp 401
        # Roof upper rigid length is zero: the +3/+6 node is the joint.
        if {$i < $layer - 1} {
            frameElements::addElastic [expr {$e + $firstTag + 2}] [expr {$n + 3 + $offset}] $top $cp 401 $rigidSegmentStiffnessFactor
        }
    }
    set beamLeft [expr {$n + 7}]
    set beamRight [expr {$n + 8}]
    if {$i == $layer - 1} {
        set beamLeft [expr {$n + 47}]
        set beamRight [expr {$n + 48}]
        element zeroLength [expr {$e + 10}] [expr {$n + 7}] $beamLeft -mat 200001 -dir 5
        element zeroLength [expr {$e + 11}] [expr {$n + 8}] $beamRight -mat 200001 -dir 5
        lappend frameElements::tags [expr {$e + 10}] [expr {$e + 11}]
    }
    frameElements::addElastic [expr {$e + 7}] $leftTop $beamLeft $bp 402 $rigidSegmentStiffnessFactor
    frameElements::addElastic [expr {$e + 8}] [expr {$n + 7}] [expr {$n + 8}] $bp 402
    frameElements::addElastic [expr {$e + 9}] $beamRight $rightTop $bp 402 $rigidSegmentStiffnessFactor

    # Full-bay rising diagonal. BFLP adds a descending diagonal, without
    # a shared crossing node; node order follows the single-story model.
    set diagonals [list [list 21 22 23 [expr {$n + 1}] [expr {$n + 9}] [expr {$n + 10}] $rightTop]]
    if {[info exists braceType] && $braceType eq "bflp"} {
        lappend diagonals [list 24 25 26 [expr {$n + 4}] [expr {$n + 12}] [expr {$n + 11}] $leftTop]
    }
    foreach diagonal $diagonals {
        lassign $diagonal startTag coreTag endTag bottom coreI coreJ top
        frameElements::addElastic [expr {$e + $startTag}] $bottom $coreI $rp 403 $rigidSegmentStiffnessFactor
        frameElements::addElastic [expr {$e + $endTag}] $coreJ $top $rp 403 $rigidSegmentStiffnessFactor
        lassign [nodeCoord $coreI] xi yi zi
        lassign [nodeCoord $coreJ] xj yj zj
        set coreLength [expr {sqrt(pow($xj-$xi,2) + pow($yj-$yi,2) + pow($zj-$zi,2))}]
        lappend frameElements::braceCores [list [expr {$e + $coreTag}] $coreI $coreJ $i $coreLength]
    }

    set gravityBottom [expr {$i == 0 ? 10149 : $n - 50}]
    frameElements::addElastic [expr {$e + 50}] $gravityBottom [expr {$n + 50}] [lindex $gravityColumnProperties $i] 401
    frameElements::addElastic [expr {$e + 51}] [expr {$n + 51}] [expr {$n + 52}] [lindex $gravityBeamProperties $i] 402
    frameElements::addElastic [expr {$e + 52}] [expr {$n + 53}] [expr {$n + 54}] [lindex $gravityBeamProperties $i] 402
    element zeroLength [expr {$e + 53}] [expr {$n + 52}] [expr {$n + 50}] -mat 200002 -dir 5
    element zeroLength [expr {$e + 54}] [expr {$n + 50}] [expr {$n + 53}] -mat 200002 -dir 5
    lappend frameElements::tags [expr {$e + 53}] [expr {$e + 54}]
}

# Call after defining brace materials: one area and one material tag per
# story. Each BFLP pair uses that story's material and area independently.
# braceCores rows: elementTag nodeI nodeJ zeroBasedStory actualCoreLength.
proc frameElements::addBraces {areas materialTags} {
    variable braceCores
    variable braceTags
    variable tags
    if {[llength $areas] != $::layer || [llength $materialTags] != $::layer} {
        error "Brace areas and material tags must each contain $::layer entries"
    }
    if {[llength $braceTags]} {error "Brace cores have already been created"}
    foreach area $areas {
        if {![string is double -strict $area] || $area <= 0} {
            error "Brace areas must be positive numbers"
        }
    }
    foreach core $braceCores {
        lassign $core tag nodeI nodeJ story length
        element Truss $tag $nodeI $nodeJ [lindex $areas $story] [lindex $materialTags $story]
        lappend braceTags $tag
        lappend tags $tag
    }
}

if {[info exists braceAreas] && [info exists braceMaterialTags]} {
    frameElements::addBraces $braceAreas $braceMaterialTags
} else {
    puts "Frame elements created; define brace materials, then call frameElements::addBraces with per-story areas and material tags."
}
