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
# Frame dimensions follow .old/Model_Generator_v2_commented_CN.m.
set columnShapes {
    {386 399 33.3 21.1} {386 399 33.3 21.1} {381 396 30.2 18.9}
    {381 396 30.2 18.9} {373 373 26.2 16.4} {373 373 26.2 16.4}
    {373 373 26.2 16.4} {373 373 26.2 16.4} {373 373 26.2 16.4}
}
set beamShapes {
    {406 178 12.8 7.7} {404 178 10.9 7.5} {404 178 10.9 7.5}
    {404 178 10.9 7.5} {404 178 10.9 7.5} {404 178 10.9 7.5}
    {404 178 10.9 7.5} {404 178 10.9 7.5} {404 140 11.2 7.0}
}
set gravityColumnShapes {
    {386 399 33.3 21.1} {386 399 33.3 21.1} {381 396 30.2 18.9}
    {381 396 30.2 18.9} {363 371 21.8 13.3} {363 371 21.8 13.3}
    {363 371 21.8 13.3} {363 371 21.8 13.3} {353 254 16.4 9.5}
}
set gravityColumnMultiplier 7.0
set gravityBeamShapes {
    {399 140 8.8 6.4} {399 140 8.8 6.4} {399 140 8.8 6.4}
    {399 140 8.8 6.4} {399 140 8.8 6.4} {399 140 8.8 6.4}
    {399 140 8.8 6.4} {399 140 8.8 6.4} {348 127 8.5 5.8}
}
set gravityBeamMultiplier 6.5
# Square tubes at brace ends: {outerWidth thickness}.
set rigidBraceShapes {
    {228.6 14.8} {228.6 14.8} {228.6 14.8} {203.2 14.8} {203.2 14.8}
    {203.2 14.8} {177.8 11.8} {177.8 11.8} {177.8 11.8}
}
# Yield force of EACH truss, not the sum of two BFLP trusses (N).
# Design-force distribution from Run_v4 (DistriFlag=1); edit before research runs.
set braceYieldForces {1274000 1072000 1053000 1015000 950000 852000 715000 532000 296000}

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
# BFLP 严格采用单层案例。stopMaterial 只用于识别旧覆盖文件，不能再切换。
array set bflp {Fpre 30000.0 CkRS 1.0 dFT 3.0 fyS 212.0 fuS 438.0 E 197000.0 hS 0.011 euS 0.4 FSpr 500000.0 stopMaterial ElasticPPGap}
# BFLP2 独立采用旧 Python braces.py + design.py + config.py 的完整定义。
# edLengthDivisor、reservedLengthFactor 固定对应其 l_ed=L/1.8、预留长=0.4*l_ed。
array set bflp2 {Fpre 50000.0 CkRS 1.0 dFT 2.0 fyS 210.0 fuS 570.0 E 200000.0 hS 0.01 euS 0.35 epsilonPlatform 0.001 FSpr 500000.0 edLengthDivisor 1.8 reservedLengthFactor 0.4 enlargeFactor 10.0}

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
set freeVibrationTime 20.0
set residualWindow 5.0
set collapseDriftLimit 0.10
