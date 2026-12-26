# Bounded configurable headless session — engineering result

**Decision: retain research CLI; no algorithm or formal gate adoption.** Source parent 1539a464e5d7218ab176d332f5c5da67addbdd2b, prereg 3497edbdc1fa3a0f49dcc27304f9e1070e6489bd, exact run freeze 143fb9bb15a18d746381b96546618541882659f8, each verified remote before execution. No previous research or production code changed. Main fcbde6610abfccebcaf9d721c39286f4e956f990 unchanged.

Usage: follow exact read-only bounded command in README; append `--a-goal-q64 8 --b-final-q64 6 --ticks 3` to the new runner. Not a standalone installed CLI; it requires the stated /src mount and runtime. Caller-owned goals, fixed geometry and fixed public budget. B first waypoint +2 q64. The other admitted configurations are proven bounded by static reasoning, not additional empirical runs.

| Actual tick | Chosen A/B | actual q64 xA,xB,vA,vB |
|---|---|---|
|1|0,+1|0,20,0,64|
|2|+2,+1|4,22,128,64|
|3|0,+1|4,24,0,64|

11 JSON records, 2 mount W9, 6 precommits, 3 actual solver calls, 6 fresh W9 consumed (4 when next selecting, 2 at terminal). Every own packet/prior/action/tick and raw float result independently matched. All forecasts UNKNOWN; B NO_RETURN not clearance. A at own x4 < goal8 and v0; B at own x6 = goal6, v64 q64 = 1 m/s, cursor1. Both goal_at_rest false, BUDGET_STOP, no appended action/step. Terminal log references already produced packets, not an additional observation. Invalid --ticks 0 exited2 with no project imports or mount/step. Actual exit0, 1.075385972s wall, 0.880386921s internal, RSS36800KiB; preflight exit0 .155308248s, invalid .127645773s, original bytes3227. Limits retained.

Three native Dot independent static and raw reviews: authority confirms own-only input, same-cut actions, fixed public termination, no duplicate or extra action; math confirms integer geometry envelope (A relative [-6,12], B [-12,12], gap [16,30] q64, bounded speed/beam), physical values and terminal; critic confirms parser, full count, raw and costs, scope. Gemini unavailable in cloud, not counted as review. Crucial counterpoint: the observed three-step physical trajectory is identical to the previous positive prefix. Only configurable budget/goal API and true terminal distinction are new, not evidence of changed policy behavior in this particular session, improved learning, formal isolation, restart persistence, safety or generalization. Other valid configurations unexecuted. Existing negative run preserved in shared-loop evidence, not rerun.

Do not extend this fixture by repeated permutations for score. Next valuable work must address an actual I1/R or I2 capability gap, with decision-changing evidence and no formal authority bypass. Evaluate direct use of existing native/G5 components and previous R15 persistence/active query results rather than another envelope/runner abstraction. No DB/P1/J2/GPU/hold change, First Mind & First Genesis not accepted.

Raw original SHA256 (separate backup commit; synthetic project evidence only):
c86180829ebcf58a66226261764bf2a15df77ace2caaf3a675d47c65275c7351  actual.log
1912da71c195dd9a78aa824b6d7ea1adae7bdc4001f89ba98bd61d52bd1ba4f7  execution.txt
b85831f859a449f31cb002f285d7607ca743605d332ecf77fca7e8782dfc5804  freeze.txt
f18d9a6205e90aa3c9a42f440cd0b03f69279e430bee2101c8c6624ff11bbfc1  invalid.log
398f846344a51ce37da4a0b61f8918c567c54fdfa86dceb6fbb8b19b911f460f  preflight.log
e4bf21376e6a3e5bcd7bc683ae23fafad3ff69b182e386fd16031eb65c5f72cf  source_hashes.txt
