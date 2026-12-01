# ======================================================================
# =============================== Length ===============================
# ======================================================================
# Units: N, mm, s, tonne. Lists are ordered from story 1 to the roof.
set layer 9
set storyHeights {5490.0 3960.0 3960.0 3960.0 3960.0 3960.0 3960.0 3960.0 3960.0}
set Width 9140.0
# Column bottom/top rigid lengths; the roof has no top rigid segment.
set rigidColumn {{500 207} {500 207} {500 207} {450 207} {450 207} {450 207} {400 207} {400 207} {400 0}}
set rigidBeam {450 450 400 400 400 350 350 350 181}
set rigidBrace {450 450 450 400 400 400 350 350 350}
set rigidStiffnessFactor 10.0

# ======================================================================
# ============================== Section ===============================
# ======================================================================
# H sections: {depth flangeWidth webThickness flangeThickness}, in mm.
# User-supplied rolled-H schedule, common to all five brace models, stories 1-9.
# Full H x B x tw x tf dimensions and references are listed in ../README.md.
# The Tcl lists below use the conventional H B tw tf order.
# Braced-bay columns.
set columnShapes {
    {498.0 432.0 45.0 70.0}
    {498.0 432.0 45.0 70.0}
    {458.0 417.0 30.0 50.0}
    {458.0 417.0 30.0 50.0}
    {428.0 407.0 20.0 35.0}
    {428.0 407.0 20.0 35.0}
    {400.0 400.0 13.0 21.0}
    {400.0 400.0 13.0 21.0}
    {400.0 400.0 13.0 21.0}
}
    # {458.0 417.0 30.0 50.0}
    # {458.0 417.0 30.0 50.0}
    # {428.0 407.0 20.0 35.0}
    # {428.0 407.0 20.0 35.0}
    # {400.0 400.0 13.0 21.0}
    # {400.0 400.0 13.0 21.0}
    # {350.0 350.0 12.0 19.0}
    # {350.0 350.0 12.0 19.0}
    # {350.0 350.0 12.0 19.0}

# Braced-bay beams.
set beamShapes {
    {450.0 200.0 9.0 14.0}
    {450.0 200.0 9.0 14.0}
    {400.0 200.0 8.0 13.0}
    {400.0 200.0 8.0 13.0}
    {400.0 200.0 8.0 13.0}
    {400.0 200.0 8.0 13.0}
    {400.0 200.0 8.0 13.0}
    {400.0 200.0 8.0 13.0}
    {400.0 150.0 8.0 13.0}
}
    # {400.0 200.0 8.0 13.0}
    # {400.0 200.0 8.0 13.0}
    # {400.0 150.0 8.0 13.0}
    # {400.0 150.0 8.0 13.0}
    # {400.0 150.0 8.0 13.0}
    # {400.0 150.0 8.0 13.0}
    # {400.0 150.0 8.0 13.0}
    # {400.0 150.0 8.0 13.0}
    # {350.0 175.0 7.0 11.0}

# Gravity-bay columns.
set gravityColumnShapes {
    {458.0 417.0 30.0 50.0}
    {458.0 417.0 30.0 50.0}
    {428.0 407.0 20.0 35.0}
    {428.0 407.0 20.0 35.0}
    {414.0 405.0 18.0 28.0}
    {414.0 405.0 18.0 28.0}
    {350.0 350.0 12.0 19.0}
    {350.0 350.0 12.0 19.0}
    {350.0 350.0 12.0 19.0}
}
    # {428.0 407.0 20.0 35.0}
    # {428.0 407.0 20.0 35.0}
    # {414.0 405.0 18.0 28.0}
    # {414.0 405.0 18.0 28.0}
    # {350.0 350.0 12.0 19.0}
    # {350.0 350.0 12.0 19.0}
    # {300.0 300.0 10.0 15.0}
    # {300.0 300.0 10.0 15.0}
    # {300.0 300.0 10.0 15.0}

set gravityColumnMultiplier 7.0
# Gravity-bay beams: HN350x175 at stories 1-8; HN300x150 at the roof.
set gravityBeamShapes {
    {396.0 199.0 7.0 11.0}
    {396.0 199.0 7.0 11.0}
    {396.0 199.0 7.0 11.0}
    {396.0 199.0 7.0 11.0}
    {396.0 199.0 7.0 11.0}
    {396.0 199.0 7.0 11.0}
    {396.0 199.0 7.0 11.0}
    {396.0 199.0 7.0 11.0}
    {350.0 175.0 7.0 11.0}
}
    # {350.0 175.0 7.0 11.0}
    # {350.0 175.0 7.0 11.0}
    # {350.0 175.0 7.0 11.0}
    # {350.0 175.0 7.0 11.0}
    # {350.0 175.0 7.0 11.0}
    # {350.0 175.0 7.0 11.0}
    # {350.0 175.0 7.0 11.0}
    # {350.0 175.0 7.0 11.0}
    # {300.0 150.0 6.5 9.0}

set gravityBeamMultiplier 6.5
# Square tubes at brace ends: {outerWidth thickness}.
set rigidBraceShapes {
    {400.0 25.0} {400.0 25.0} {400.0 25.0}
    {400.0 25.0} {400.0 25.0} {400.0 25.0}
    {400.0 25.0} {400.0 25.0} {400.0 25.0}
}

# ======================================================================
# ============================== Material ==============================
# ======================================================================
set frameE 200000.0
set frameG 79000.0
set columnFy 379.5
set beamFy 379.5
set steelHardening 0.01
# Section depth is along local z, so local Iy is the strong-axis inertia.
set webFibersDepth 4
set webFibersThickness 2
set flangeFibersWidth 10
set flangeFibersThickness 2

set integrationPoints 5

# ======================================================================
# =============================== Gravity ==============================
# ======================================================================
# Mass at EACH lateral-frame floor node in UX and UZ (tonne); total floor mass is 2*m.
# All nine floors, including the roof, use the reference total mass of 260 tonne.
set m 130.0
# Restore the reference loading layout and magnitudes; loads are independent of mass.
set gravitySideLoad 266000.0
set gravityColumnLoad 2789000.0
# Three equal point loads on the lateral beam at Width/4, Width/2 and 3*Width/4 (N).
set gravityBeamTotalLoad 90000.0
# Pinching4 envelope: {M1 theta1 M2 theta2 M3 theta3 M4 theta4}.
set roofSpringEnvelope {3800000 0.0042 7500000 0.05 7500000 0.097 750000 0.1067}
set gravitySpringEnvelope {5500000 0.0042 11000000 0.05 11000000 0.1 1100000 0.11}
# Fix & Set
set baseRotationFixed 0
set gravityBaseRotationFixed 0
# 1: install all brace cores stress-free after frame gravity equilibrium. Brace-end rigid arms remain attached during gravity;
# 0: keeps one-stage construction. Default to a fresh brace reference at the gravity-deformed frame geometry.
# Frame gravity forces/displacements remain; internal disc-spring preload is retained.
set braceInstallAfterGravity 1

# ======================================================================
# ================================ Brace ===============================
# ======================================================================
# Yield force of EACH truss, not the sum of two BFLP trusses (N).
# BRB/CSC/TSC/LPSC use one diagonal per story; BFLP keeps its X pair, each at full Fy.
# Original per-brace inverted-V Fy (kN): 650 540 522 497 462 418 361 289 192.
# Conversion: Fy_single = Fy_V * hypot(Width,h) / hypot(Width/2,h), rounded to 1 kN.
# Use the converted values directly; no division by two in this layout.
# Fy (kN), stories 1-9: 970.205 889.517 859.867 818.685 761.031 688.552 594.659 476.056 316.273.
# set braceYieldForces {975000 890000 860000 819000 761000 689000 595000 476000 316000}
set braceYieldForces {2177000.0 1399000.0 1399000.0 1243000.0 1243000.0 932000.0 932000.0 622000.0 622000.0}
# Brace constitutive inputs follow 1.brace hysteresis/TCL/2.*.tcl.
array set brb {fy 288.0 E 208000.0 b 0.005 R0 24 CR1 0.9 CR2 0.15 a1 0.05 a2 1 a3 0.03 a4 1 coreRatio 0.60 fatigueE0 0.191 fatigueM -0.4}
array set csc {fy 288.0 E 208000.0 k1Factor 3.0 fuPT 1945.0 EPT 99000.0 driftAtFuse 0.02 lambdaF 0.03 lambdaD 1.15 PTRatio 0.75}
array set tsc {fy 288.0 E 208000.0 k1Factor 3.0 fuPT 1945.0 EPT 99000.0 driftAtFracture 0.045 lambdaF 0.03 PTRatio 0.75}
# LPSC/BFLP disc-spring maximum force is derived per brace: FuSpr = 2*Fpre = 2*preRatio*Fy.
array set lpsc {preRatio 0.05 deltaSC 0.025 CkRS 3.0 dFT 3.0 fyS 212.0 fuS 438.0 E 197000.0 hS 0.011 euS 0.4 fyPT 785.0 EPT 206000.0 PTRatio 0.75 dSprPreOne 1.44 dSprAllOne 3.6}
array set bflp {preRatio 0.05 deltaSC 0.045 CkRS 3.0 dFT 3.0 fyS 212.0 fuS 438.0 E 197000.0 hS 0.011 euS 0.4 dSprPreOne 1.44 dSprAllOne 3.6 hSprOne 9.6 Esleeve 200000.0 fysleeve 350.0}

# ======================================================================
# ============================== Analysis ==============================
# ======================================================================
set g 9816.0
set dampingRatio 0.05
set numModes 3

set gravitySteps 10
set gravityTestTolerance 1.0e-7
set gravityMaxIterations 2000

set testTolerance 1.0e-7
set maxIterations 500

set analysisTimeStep 0.002
set minAnalysisDt 1.0e-10

# Non-convergence: halve dt up to 28 times per advance, limited by minAnalysisDt.
# dt -> dt/2 -> ... -> dt/(2^28)
set maxSubdivisions 28
# After 8 consecutive successful steps without warnings or retries: double dt, up to the base step.
# dt - 8 consecutive successful steps -> analysisTimeStep
set stepRecoverySteps 8
# Material warnings (e.g., negative R): halve the next dt, down to 1/16 of the base step.
# dt -> dt/(2^4)
set warningMaxSubdivisions 4

# ======================================================================
# ============================== Seismic ===============================
# ======================================================================
set freeVibrationTime 30.0
set collapseDriftLimit 0.10
set userFactor [expr {1.0}]
