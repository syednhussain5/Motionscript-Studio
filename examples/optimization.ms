# Every optimization in one program. Compare the IR and Optimized IR tabs.
CREATE CIRCLE BALL AT (50, 100) RADIUS 20

# Constant folding
MOVE BALL TO (100 + 150, 50 * 2) IN 2 SECONDS

# Redundant state elimination: BLUE is never visible
COLOR BALL BLUE
COLOR BALL RED

# A move to the current position is only a pause, and joins the next WAIT
MOVE BALL TO (250, 100) IN 500 MS
WAIT 500 MS

# A loop that runs once does not need loop instructions
REPEAT 1 TIMES
  MOVE BALL TO (250, 200) IN 1 SECOND
END
