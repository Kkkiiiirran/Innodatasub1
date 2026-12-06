import sys
f, a_m, b_m, blk = sys.argv[1:5]
s = open(f, encoding="utf-8").read()
a = s.index(a_m)
b = s.index(b_m) if b_m != "END" else len(s)
s = s[:a] + open(blk, encoding="utf-8").read() + s[b:]
open(f, "w", encoding="utf-8").write(s)
print("spliced", a, b)
