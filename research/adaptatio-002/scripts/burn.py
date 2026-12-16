"""CPU burner: busy loop of units*ITERS iterations (one CPU)."""
import sys
units, iters = float(sys.argv[1]), int(sys.argv[2])
x = 0
for i in range(int(units * iters)):
    x += i * i
