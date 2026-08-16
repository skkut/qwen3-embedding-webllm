import re
wat = open("/home/ksara/r2c.wat", encoding="utf-8").read()
lines = wat.split("\n")

ln = lines[800948]
print("line:", repr(ln))

pat1 = re.compile(r"\(func (\$\d+)")
print("pat1 match:", pat1.search(ln))

pat2 = re.compile(r"\(func [^\s]+")
print("pat2 match:", pat2.search(ln))

pat3 = re.compile(r"func")
print("pat3:", pat3.search(ln))
