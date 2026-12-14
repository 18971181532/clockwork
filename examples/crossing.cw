# two-clocks: a fast domain, a slow domain, and a path between them.
#
# There is no declared relationship between `fast` and `slow`, so the crossing is
# reported and not timed. Pretending it has a slack would be inventing a constraint
# the file never stated.
design two-clocks
clock fast period=600
clock slow period=2400

input  a delay=50
cell   c1 type=buf in=(a) out=n1 delay=70
flop   f1 d=n1 q=q1 clock=fast setup=40 hold=15 clkq=60

cell   c2 type=and in=(q1,a) out=n2 delay=80
flop   f2 d=n2 q=q2 clock=slow setup=80 hold=30 clkq=90

cell   c3 type=or in=(q2,q1) out=y delay=90
output y delay=40 clock=fast
