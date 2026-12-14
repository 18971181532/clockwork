# alu-slice: a one-bit adder, muxed with a registered bypass, and registered again.
#
# At this period the mux path fails and the sum path passes, which is the point of a
# per-endpoint report: "the design fails" hides which endpoint fails and by how much.
# `clockwork fmax` says what period it would need.
design alu-slice uncertainty=60
clock sys period=560

input  a0 delay=120
input  b0 delay=120
input  cin delay=150
input  sel delay=90
output y0 delay=100

cell x1 type=xor in=(a0,b0) out=s0 delay=90 mindelay=60
cell x2 type=xor in=(s0,cin) out=sum0 delay=85 mindelay=55

cell a1 type=and in=(a0,b0) out=c0 delay=70 mindelay=45
cell a2 type=and in=(s0,cin) out=c1 delay=75 mindelay=50
cell o1 type=or  in=(c0,c1) out=carry delay=65 mindelay=40

flop f0 d=sum0 q=q0 clock=sys setup=110 hold=30 clkq=85
cell m1 type=mux in=(q0,carry,sel) out=mux0 delay=95 mindelay=70
flop f1 d=mux0 q=q1 clock=sys setup=110 hold=30 clkq=85
cell ob type=buf in=(q1) out=y0 delay=55 mindelay=35
