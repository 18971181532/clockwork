# ring: a gate feeding its own input. There is no arrival time for this, because
# there is no first time. The loader refuses it and prints the loop.
design ring
clock sys period=1000

input  en delay=0
output out delay=0

cell n1 type=nand in=(en,fb) out=x delay=40
cell n2 type=not  in=(x) out=fb delay=40
cell n3 type=buf  in=(x) out=out delay=30
