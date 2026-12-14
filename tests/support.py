"""Designs with hand-computed answers, shared by the tests.

Every number asserted in the test suite below was worked out with a pencil first and
then compared with the tool, not the other way round.
"""

from __future__ import annotations

from clockwork import netlist

# The reference design. Hand computation, period 900 ps, uncertainty 50 ps:
#   launches: a=100, b=100, f1.q=70, f2.q=70
#   n1 = max(100,100)+120 = 220      n2 = 220+60 = 280      f1.d required = 810
#   n3 = max(70,100)+80 = 180        z  = 70+40 = 110       f2.d required = 810
#   y  required = 900 (an output answers to the period, not to a flop)
#   slack: 530, 630, 790;  the shortest closing period is 280+90 = 370
SMALL = """
design small
clock sys period=900
input a delay=100
input b delay=100
output z delay=0
cell u1 type=and in=(a,b) out=n1 delay=120
cell u2 type=buf in=(n1) out=n2 delay=60
flop f1 d=n2 q=q1 clock=sys setup=90 hold=25 clkq=70
cell u3 type=or in=(q1,b) out=n3 delay=80
flop f2 d=n3 q=q2 clock=sys setup=90 hold=25 clkq=70
cell u4 type=buf in=(q2) out=z delay=40
"""

# One input, one buffer, one flop: the smallest design that has a path.
TINY = """
design tiny
clock sys period=500
input a delay=10
cell u1 type=buf in=(a) out=n delay=40
flop f1 d=n q=q clock=sys setup=50 hold=20 clkq=60
output y delay=0
cell u2 type=buf in=(q) out=y delay=30
"""

# Hold is violated and no period can fix it: the data arrives 30 ps before hold asks.
HOLD_BAD = """
design hold-bad
clock sys period=800
input a delay=0
cell u1 type=buf in=(a) out=n delay=10 mindelay=10
flop f1 d=n q=q clock=sys setup=70 hold=40 clkq=60
cell u2 type=buf in=(q) out=y delay=50
output y delay=0
"""

# Two clocks and no declared relationship: f2.d and y cross, f1.d does not.
CROSSING = """
design crossing
clock fast period=600
clock slow period=2400
input a delay=50
cell c1 type=buf in=(a) out=n1 delay=70
flop f1 d=n1 q=q1 clock=fast setup=40 hold=15 clkq=60
cell c2 type=and in=(q1,a) out=n2 delay=80
flop f2 d=n2 q=q2 clock=slow setup=80 hold=30 clkq=90
cell c3 type=or in=(q2,q1) out=y delay=90
output y delay=40 clock=fast
"""

# Two paths reconverging on `join`, both 90 ps, reached from b and from a in that
# declaration order, which is what makes the tie interesting: the analyzer takes pin 0.
TIE = """
design tie
clock sys period=1000
input b delay=0
input a delay=0
cell p1 type=buf in=(a) out=x delay=50
cell p2 type=buf in=(b) out=w delay=50
cell join type=or in=(x,w) out=y delay=40
output y delay=0
"""

LOOP = """
design loop
clock sys period=1000
input en delay=0
output out delay=0
cell n1 type=nand in=(en,fb) out=x delay=40
cell n2 type=not in=(x) out=fb delay=40
cell n3 type=buf in=(x) out=out delay=30
"""


def parse(text: str) -> netlist.Design:
    return netlist.parse(text)
