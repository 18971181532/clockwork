# hold: the data arrives too soon. Nothing about the clock period fixes this: the
# capture edge is not the problem, the launch edge is. `clockwork analyze` exits 1.
design hold-margin
clock sys period=800

input  a delay=0
cell   u1 type=buf in=(a) out=n delay=15 mindelay=10
flop   f1 d=n q=q clock=sys setup=70 hold=40 clkq=60

cell   u2 type=buf in=(q) out=y delay=50 mindelay=30
output y delay=0
