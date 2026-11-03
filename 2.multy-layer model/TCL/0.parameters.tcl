# Units: N, mm, s, tonne. Lists are ordered from story 1 to the roof.
set layer 9
set storyHeights {5490.0 3960.0 3960.0 3960.0 3960.0 3960.0 3960.0 3960.0 3960.0}
set Width 9140.0
# Column bottom/top rigid lengths; the roof has no top rigid segment.
set rigidColumn {{500 207} {500 207} {500 207} {450 207} {450 207} {450 207} {400 207} {400 207} {400 0}}
set rigidBeam {450 450 400 400 400 350 350 350 181}
set rigidBrace {450 450 450 400 400 400 350 350 350}
set rigidStiffnessFactor 10.0

# H sections: {depth flangeWidth flangeThickness webThickness}, in mm.
# User-supplied rolled-H schedule, common to all five brace models, stories 1-9.
# Full H x B x tw x tf dimensions and references are listed in ../README.md.
# The Tcl lists below use H B tf tw (flange thickness BEFORE web thickness).
# Real-valued dimensions preserve fractional flange-centroid coordinates in Tcl.
# Braced-bay columns.
set columnShapes {
    {458.0 417.0 50.0 30.0}
    {458.0 417.0 50.0 30.0}
    {428.0 407.0 35.0 20.0}
    {428.0 407.0 35.0 20.0}
    {400.0 400.0 21.0 13.0}
    {400.0 400.0 21.0 13.0}
    {350.0 350.0 19.0 12.0}
    {350.0 350.0 19.0 12.0}
    {350.0 350.0 19.0 12.0}
}
# Braced-bay beams.
set beamShapes {
    {400.0 200.0 13.0 8.0}
    {400.0 200.0 13.0 8.0}
    {400.0 150.0 13.0 8.0}
    {400.0 150.0 13.0 8.0}
    {400.0 150.0 13.0 8.0}
    {400.0 150.0 13.0 8.0}
    {400.0 150.0 13.0 8.0}
    {400.0 150.0 13.0 8.0}
    {350.0 175.0 11.0 7.0}
}
# Gravity-bay columns.
set gravityColumnShapes {
    {428.0 407.0 35.0 20.0}
    {428.0 407.0 35.0 20.0}
    {414.0 405.0 28.0 18.0}
    {414.0 405.0 28.0 18.0}
    {350.0 350.0 19.0 12.0}
    {350.0 350.0 19.0 12.0}
    {300.0 300.0 15.0 10.0}
    {300.0 300.0 15.0 10.0}
    {300.0 300.0 15.0 10.0}
}
set gravityColumnMultiplier 7.0
# Gravity-bay beams: HN350x175 at stories 1-8; HN300x150 at the roof.
set gravityBeamShapes {
    {350.0 175.0 11.0 7.0}
    {350.0 175.0 11.0 7.0}
    {350.0 175.0 11.0 7.0}
    {350.0 175.0 11.0 7.0}
    {350.0 175.0 11.0 7.0}
    {350.0 175.0 11.0 7.0}
    {350.0 175.0 11.0 7.0}
    {350.0 175.0 11.0 7.0}
    {300.0 150.0 9.0 6.5}
}
set gravityBeamMultiplier 6.5
# Square tubes at brace ends: {outerWidth thickness}.
set rigidBraceShapes {
    {300.0 15.0} {300.0 15.0} {300.0 15.0}
    {300.0 15.0} {300.0 15.0} {300.0 15.0}
    {300.0 15.0} {300.0 15.0} {300.0 15.0}
}
# Yield force of EACH truss, not the sum of two BFLP trusses (N).
# Use the supplied Fy directly, converting kN to N without further factors.
# Fy (kN), stories 1-9: 650 540 522 497 462 418 361 289 192.
set braceYieldForces {650000 540000 522000 497000 462000 418000 361000 289000 192000}

set frameE 200000.0
set frameG 79000.0
set columnFy 379.5
set beamFy 379.5
set steelHardening 0.01
set integrationPoints 5
# Section depth is along local z, so local Iy is the strong-axis inertia.
set webFibersDepth 4
set flangeFibersWidth 10
set flangeFibersThickness 2

set m 130.0
# BFfixendFlag only controls the lateral columns in the MATLAB generator.
set baseRotationFixed 0
set gravityBaseRotationFixed 0
# 1: install BFLP trusses stress-free after frame gravity equilibrium.
# Brace-end rigid arms remain attached during gravity; 0 keeps one-stage construction.
# Default to a fresh brace reference at the gravity-deformed frame geometry.
# Frame gravity forces/displacements remain; internal disc-spring preload is retained.
set bflpInstallAfterGravity 1
# Explicit internal equilibrium avoids Series/ReinforcingSteel rollback errors
# in OpenSees 3.0.0. "series" retains the original material assembly.
set bflpFormulation explicit
set bflpAnalysisTimeStep 0.002
set bflpMaxIterations 80
set tscAnalysisTimeStep 0.002
set gravitySideLoad 266000.0
# Three equal point loads; X coordinates measured from the left column axis.
# loads act inside the corresponding half-beam (20xx08 or 20xx09).
set gravityBeamTotalLoad 90000.0
set gravityBeamPointPositions {
    {2285 4570 6855} {2285 4570 6855} {2260 4570 6880}
    {2285 4570 6855} {2285 4570 6855} {2260 4570 6880}
    {2285 4570 6855} {2285 4570 6855} {2200.5 4570 6939.5}
}
set gravityColumnLoad 2789000.0
# Pinching4 envelope: {M1 theta1 M2 theta2 M3 theta3 M4 theta4}.
set roofSpringEnvelope {3800000 0.0042 7500000 0.05 7500000 0.097 750000 0.1067}
set gravitySpringEnvelope {5500000 0.0042 11000000 0.05 11000000 0.1 1100000 0.11}

# Brace constitutive inputs follow 1.brace hysteresis/TCL/2.*.tcl.
# Keep physical constants real-valued: Tcl otherwise uses integer division.
array set brb {fy 288.0 E 208000.0 b 0.005 R0 20 CR1 0.925 CR2 0.15 a1 0.05 a2 1 a3 0.03 a4 1 coreRatio 0.70 fatigueE0 0.191 fatigueM -0.458}
array set csc {fy 288.0 E 208000.0 k1Factor 3.0 fuPT 1945.0 EPT 99000.0 driftAtFuse 0.02 lambdaF 0.03 lambdaD 1.15 PTRatio 0.75}
array set tsc {fy 288.0 E 208000.0 k1Factor 3.0 fuPT 1945.0 EPT 99000.0 driftAtFracture 0.045 lambdaF 0.03 PTRatio 0.75}
array set lpsc {Fpre 30000.0 deltaSC 0.025 CkRS 3.0 dFT 3.0 fyS 212.0 fuS 438.0 E 197000.0 hS 0.011 euS 0.4 fyPT 785.0 EPT 206000.0 PTRatio 0.75 FuSpr 64000.0 dSprPreOne 1.44 dSprAllOne 3.6}
array set bflp {Fpre 30000.0 deltaSC 0.025 CkRS 3.0 dFT 3.0 fyS 212.0 fuS 438.0 E 197000.0 hS 0.011 euS 0.4 FuSpr 64000.0 dSprPreOne 1.44 dSprAllOne 3.6 hSprOne 9.6 Esleeve 200000.0 fysleeve 350.0 penaltyFactor 100.0 regularizationFactor 100.0}

set g 9816.0
set dampingRatio 0.03
set numModes 3
set analysisTimeStep 0.02
set gravitySteps 10
# 使用位移增量判据，重力与地震分析分别设置容差。
set gravityTestTolerance 1.0e-7
set gravityMaxIterations 2000
set testTolerance 1.0e-7
set maxIterations 500
set minAnalysisDt 1.0e-10
set maxSubdivisions 28
# 自适应时程：连续稳定 8 步后加倍恢复；负 R 等警告单独触发时最多缩到基础步长的 1/16。
# 不收敛仍可继续二分，直到 minAnalysisDt / maxSubdivisions 限制。
set stepRecoverySteps 8
set warningMaxSubdivisions 4
# 地震动结束后自由振动 30 秒，残余响应取该段最大值与最小值的平均。
set freeVibrationTime 30.0
set collapseDriftLimit 0.10
