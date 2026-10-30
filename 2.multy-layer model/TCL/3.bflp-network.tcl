# Equivalent small-strain axial network:
#       ratchet/regularization/reserve       steel       spring/tension stop
# lower --------------------------- a ---------------- b ---------------- p
#       \------------- compression bypass ------------/
# p follows the physical upper endpoint. All branches have gauge length L,
# except the bypass (2L, with 2E). Proxy coordinates are numerical only.
proc addBflpNetwork {tag story direction lower upper area L stage} {
    global bflpNetworks
    set m [expr {$tag*100}]
    set lc [nodeCoord $lower]
    set uc [nodeCoord $upper]
    set lu [nodeDisp $lower]
    set uu [nodeDisp $upper]
    set vector {}
    for {set k 0} {$k < 3} {incr k} {
        set delta [expr {[lindex $uc $k]-[lindex $lc $k]}]
        if {$stage eq "after_gravity"} {set delta [expr {$delta+[lindex $uu $k]-[lindex $lu $k]}]}
        lappend vector $delta
    }
    set a [expr {5000000+$tag*10+1}]
    set b [expr {$a+1}]
    set p [expr {$a+2}]
    foreach pair [list [list $a 1 a] [list $b 2 b] [list $p 3 endpoint]] {
        lassign $pair nodeTag multiple role
        set coords {}
        for {set k 0} {$k < 3} {incr k} {
            set coordinate [expr {[lindex $lc $k]+$multiple*[lindex $vector $k]}]
            if {$nodeTag == $p && $stage eq "after_gravity"} {
                set coordinate [expr {$coordinate+[lindex $lu $k]-[lindex $uu $k]}]
            }
            lappend coords $coordinate
        }
        node $nodeTag {*}$coords
        logTag node $nodeTag $story bflp-internal-$role "x=[lindex $coords 0] y=[lindex $coords 1] z=[lindex $coords 2] physical_brace=$tag"
        fix $nodeTag 0 0 0 1 1 1
        logTag fix $nodeTag $story bflp-internal-rotation "0 0 0 1 1 1"
        if {$stage eq "after_gravity"} {
            set initial [expr {$nodeTag == $p ? $uu : $lu}]
            for {set k 1} {$k <= 3} {incr k} {setNodeDisp $nodeTag $k [lindex $initial [expr {$k-1}]] -commit}
        }
    }
    # Free UX gives the two internal axial unknowns. The remaining translations
    # follow lower so no transverse mechanisms or artificial transverse springs
    # are introduced. This planar model always has a nonzero axial X component.
    foreach ni [list $a $b] {
        equalDOF $lower $ni 2 3
        logTag equalDOF $ni $story "master=$lower" "dofs=2 3 internal=1"
    }
    equalDOF $upper $p 1 2 3
    logTag equalDOF $p $story "master=$upper" "dofs=1 2 3 internal=1"
    set e5 [expr {$m+51}]
    set e6 [expr {$m+52}]
    set e8 [expr {$m+53}]
    foreach row [list [list $e5 $lower $a 5 ratchet] [list $e6 $a $b 6 steel] [list $e8 $lower $b 8 bypass] [list $tag $b $p 12 spring]] {
        lassign $row elementTag ni nj offset role
        # This model uses modal damping. Avoid adding the legacy truss Rayleigh
        # path to internal massless elements.
        element truss $elementTag $ni $nj $area [expr {$m+$offset}] -doRayleigh 0
        if {$elementTag == $tag} {
            logTag element $tag $story brace-$direction "nodes=$ni $nj physical_nodes=$lower $upper material=[expr {$m+$offset}] area=$area length=$L installation=$stage formulation=explicit"
        } else {
            logTag element $elementTag $story bflp-internal-$role "nodes=$ni $nj material=[expr {$m+$offset}] area=$area physical_brace=$tag"
        }
    }
    set bflpNetworks($tag) [dict create lower $lower upper $upper vector $vector length $L area $area lowerDisp $lu upperDisp $uu ratchet $e5 steel $e6 bypass $e8]
}

proc bflpNetworkDeformation {tag} {
    global bflpNetworks
    set data $bflpNetworks($tag)
    set value 0.0
    for {set k 1} {$k <= 3} {incr k} {
        set i [expr {$k-1}]
        set delta [expr {[nodeDisp [dict get $data upper] $k]-[nodeDisp [dict get $data lower] $k]-[lindex [dict get $data upperDisp] $i]+[lindex [dict get $data lowerDisp] $i]}]
        set value [expr {$value+$delta*[lindex [dict get $data vector] $i]/[dict get $data length]}]
    }
    return $value
}

proc bflpNetworkTangent {tag} {
    global bflpNetworks
    set data $bflpNetworks($tag)
    set k5 [lindex [eleResponse [dict get $data ratchet] material tangent] 0]
    set k6 [lindex [eleResponse [dict get $data steel] material tangent] 0]
    set k8 [expr {[lindex [eleResponse [dict get $data bypass] material tangent] 0]/2.0}]
    set k12 [lindex [eleResponse $tag material tangent] 0]
    if {abs($k5+$k6) < 1e-16} {return 0.0}
    set inner [expr {$k5*$k6/($k5+$k6)+$k8}]
    if {abs($inner+$k12) < 1e-16} {return 0.0}
    return [expr {$inner*$k12/($inner+$k12)}]
}
