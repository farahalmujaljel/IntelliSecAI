# Visual interpretation of 2.5 km true-colour chips (clearest 2023 Q3 scene), one interpreter (internal_qa, not independent).
# D=active dune field visible in buffer, S=sand sheet (sandy, no dune forms), G=gravel/rocky/bare soil plain,
# K=sabkha/salt flat, U=urban/industrial/interchange, F=farmland/fenced plots
L={
"ahsa_salwa":"s0004 U s0008 F s0013 F s0018 U s0023 U s0027 U s0032 D s0037 D s0042 D s0047 D s0051 D s0056 D s0061 D s0066 D s0070 D s0075 D s0080 D s0085 D s0090 D s0094 S s0099 S s0104 U s0109 U s0114 S s0118 S s0123 S s0128 S s0133 S s0137 S s0142 U s0147 K s0152 U",
"ahsa_riyadh":"s0001 U s0011 G s0021 U s0032 G s0042 G s0052 G s0062 G s0073 U s0083 S s0093 S s0103 G s0114 G s0124 S s0134 G s0144 S s0155 S s0165 S s0175 D s0185 D s0196 D s0206 D s0216 S s0226 G s0237 G s0247 G s0257 G s0267 G s0278 U s0288 U s0298 U s0308 U s0319 U",
"abqaiq_salasil":"s0001 U s0002 U s0004 U s0005 U s0007 D s0008 F s0010 D s0011 D s0013 F s0014 F s0016 D s0017 F s0019 F s0020 F s0021 D s0023 U s0024 U s0026 U s0027 F s0029 S s0030 D s0032 D s0033 D s0035 D s0036 U s0038 U s0039 D s0041 D s0042 D s0043 F s0045 U s0046 U",
"batha_haradh":"s0002 U s0010 G s0019 G s0027 S s0035 S s0043 D s0051 D s0059 D s0068 D s0076 D s0084 D s0092 D s0100 D s0108 D s0117 D s0125 D s0133 D s0141 D s0149 D s0157 D s0165 S s0174 S s0182 S s0190 S s0198 D s0206 D s0214 K s0223 K s0231 K s0239 K s0247 K s0255 U"}
LABELS={}
for c,s in L.items():
    t=s.split()
    for a,b in zip(t[::2],t[1::2]): LABELS[f"{c}-{a}"]=b
if __name__=="__main__":
    import json, collections
    for c in L:
        picks=json.load(open(f"vis_{c}.json")); assert set(picks)=={k for k in LABELS if k.startswith(c)}, c
        print(c, len(picks), collections.Counter(LABELS[p] for p in picks))
