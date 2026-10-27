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
# User-specified HN/HW schedule, ordered from story 1 to story 9.
# Full h x b x tw x tf dimensions: Ma Steel H-section specification list.
# https://mfs.mysteelcdn.com/group1/M00/71/32/rBL64GhcvqWASfMQAAGbUCWKtMw539.pdf
# Braced-bay columns: HW458x417 (1-2), HW428x407 (3-4),
# HW400x400 (5-6), HW350x350 (7-9).
set columnShapes {
    {458 417 50 30} {458 417 50 30} {428 407 35 20}
    {428 407 35 20} {400 400 21 13} {400 400 21 13}
    {350 350 19 12} {350 350 19 12} {350 350 19 12}
}
# Braced-bay beams: HN400x200 (1-2), HN400x150 (3-8), HN350x175 (9).
set beamShapes {
    {400 200 13 8} {400 200 13 8} {400 150 13 8}
    {400 150 13 8} {400 150 13 8} {400 150 13 8}
    {400 150 13 8} {400 150 13 8} {350 175 11 7}
}
# Gravity-bay columns: HW428x407 (1-2), HW414x405 (3-4),
# HW350x350 (5-6), HW300x300 (7-9).
set gravityColumnShapes {
    {428 407 35 20} {428 407 35 20} {414 405 28 18}
    {414 405 28 18} {350 350 19 12} {350 350 19 12}
    {300 300 15 10} {300 300 15 10} {300 300 15 10}
}
set gravityColumnMultiplier 1.0;# 7.0
# Gravity-bay beams: HN350x175 (1-8), HN300x150 (9).
set gravityBeamShapes {
    {350 175 11 7} {350 175 11 7} {350 175 11 7}
    {350 175 11 7} {350 175 11 7} {350 175 11 7}
    {350 175 11 7} {350 175 11 7} {300 150 9 6.5}
}
set gravityBeamMultiplier 1.0;# 6.5
# Square tubes at brace ends: {outerWidth thickness}.
set rigidBraceShapes {
    {300.0 15.0} {300.0 15.0} {300.0 15.0}
    {300.0 15.0} {300.0 15.0} {300.0 15.0}
    {300.0 15.0} {300.0 15.0} {300.0 15.0}
}
# Yield force of EACH truss, not the sum of two BFLP trusses (N).
# User-specified Fy (kN), stories 1-9: 650 540 522 497 462 418 361 289 192.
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
set gravitySideLoad 266000.0
# Three equal point loads; X coordinates measured from the left column axis.
# Locations match the old beam nodes, without adding nodes or splitting 20xx08.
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
array set bflp {Fpre 30000.0 deltaSC 0.025 CkRS 3.0 dFT 3.0 fyS 212.0 fuS 438.0 E 197000.0 hS 0.011 euS 0.4 FuSpr 64000.0 dSprPreOne 1.44 dSprAllOne 3.6 hSprOne 9.6 Esleeve 200000.0 fysleeve 350.0}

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
# 地震动结束后自由振动 10 秒，残余响应取该段最大值与最小值的平均。
set freeVibrationTime 30.0
set collapseDriftLimit 0.10
