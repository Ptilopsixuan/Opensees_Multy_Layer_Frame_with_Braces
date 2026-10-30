# 2D equivalent axial network, independent of the multistory directory.
# lower -- ratchet (L) -- a -- steel (L) -- b -- spring (L) -- proxy
#       \--------- compression bypass (2L, material 2E) --------/
# The proxy follows the real upper endpoint. No internal node carries mass.
proc addBflpNetwork2D {tag lower upper area} {
    global bflpNetworks
    set dx [expr {[nodeCoord $upper 1]-[nodeCoord $lower 1]}]
    set dy [expr {[nodeCoord $upper 2]-[nodeCoord $lower 2]}]
    set L [expr {hypot($dx,$dy)}]
    if {$L <= 0 || abs($dx/$L) < 1e-8} {error "BFLP $tag requires a nonvertical brace axis"}
    set a [expr {5000000+10*$tag+1}]
    set b [expr {$a+1}]
    set proxy [expr {$a+2}]
    foreach pair [list [list $a 1] [list $b 2] [list $proxy 3]] {
        lassign $pair ni multiple
        node $ni [expr {[nodeCoord $lower 1]+$multiple*$dx}] [expr {[nodeCoord $lower 2]+$multiple*$dy}]
        fix $ni 0 0 1
    }
    # Internal UX are the two equilibrium unknowns; UY follow lower to remove
    # transverse mechanisms without an artificial transverse stiffness.
    equalDOF $lower $a 2
    equalDOF $lower $b 2
    equalDOF $upper $proxy 1 2
    set ratchet [expr {100*$tag+51}]
    set steel [expr {100*$tag+52}]
    set bypass [expr {100*$tag+53}]
    element truss $ratchet $lower $a $area 30015
    element truss $steel $a $b $area 30016
    element truss $bypass $lower $b $area 30018
    element truss $tag $b $proxy $area 30022
    set bflpNetworks($tag) [dict create lower $lower upper $upper a $a b $b proxy $proxy length $L cosX [expr {$dx/$L}] cosY [expr {$dy/$L}] ratchet $ratchet steel $steel bypass $bypass]
}

proc bflpNetworkDeformation2D {tag} {
    global bflpNetworks
    set data $bflpNetworks($tag)
    set lower [dict get $data lower]
    set upper [dict get $data upper]
    return [expr {([nodeDisp $upper 1]-[nodeDisp $lower 1])*[dict get $data cosX]+([nodeDisp $upper 2]-[nodeDisp $lower 2])*[dict get $data cosY]}]
}

proc writeBflpNetworkInfo {path} {
    global bflpNetworks
    set f [open $path w]
    puts $f "brace_tag,component,element,node_i,node_j,length_mm,material"
    foreach tag [lsort -integer [array names bflpNetworks]] {
        set data $bflpNetworks($tag)
        foreach row [list \
            [list ratchet [dict get $data ratchet] [dict get $data lower] [dict get $data a] 1 30015] \
            [list steel [dict get $data steel] [dict get $data a] [dict get $data b] 1 30016] \
            [list bypass [dict get $data bypass] [dict get $data lower] [dict get $data b] 2 30018] \
            [list spring $tag [dict get $data b] [dict get $data proxy] 1 30022]] {
            lassign $row name element ni nj multiple material
            puts $f "$tag,$name,$element,$ni,$nj,[expr {$multiple*[dict get $data length]}],$material"
        }
    }
    close $f
}
