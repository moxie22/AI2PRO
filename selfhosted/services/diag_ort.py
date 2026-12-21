# onnxruntime 加载失败诊断：输出环境、缺失 DLL、依赖清单
# 放在 services/ 目录（以只读卷挂到容器 C:/app/services），容器内可直接运行，无需重建镜像。
import sys
import os
import struct

print("PYTHON", sys.version.replace("\n", " "))

# 判断是否 servercore：servercore 带 WindowsPowerShell，nanoserver 不带
for marker in (r"C:\Windows\System32\WindowsPowerShell", r"C:\Windows\System32\wbem\wmiprvse.exe"):
    print("MARKER", marker, os.path.exists(marker))

# 直接 import 测试
try:
    import onnxruntime
    print("ORT_OK", onnxruntime.__version__)
except Exception as e:
    print("ORT_FAIL", type(e).__name__, str(e))

# 解析 onnxruntime_pybind11_state.pyd 的 PE 导入表，逐个标出 DLL 是否可找到
p = r"C:\Python312\Lib\site-packages\onnxruntime\capi\onnxruntime_pybind11_state.pyd"
if not os.path.exists(p):
    print("PYD_MISSING", p)
else:
    try:
        d = open(p, "rb").read()
        pe = struct.unpack_from("<I", d, 60)[0]
        coff = pe + 4
        nsec = struct.unpack_from("<H", d, coff + 2)[0]
        optsz = struct.unpack_from("<H", d, coff + 16)[0]
        opt = coff + 20
        magic = struct.unpack_from("<H", d, opt)[0]
        dd = opt + (112 if magic == 0x20B else 96)
        imp_rva = struct.unpack_from("<I", d, dd + 8)[0]
        secs = []
        sec_base = opt + optsz
        for i in range(nsec):
            s = sec_base + 40 * i
            vs, va, rs, rp = struct.unpack_from("<IIII", d, s + 8)
            secs.append((va, max(vs, rs), rp))

        def rva2off(r):
            for va, sz, rp in secs:
                if va <= r < va + sz:
                    return rp + r - va
            return 0

        off = rva2off(imp_rva)
        sys32 = r"C:\Windows\System32"
        capi = os.path.dirname(p)
        print("DEPS:")
        while off:
            oft, ts, fc, nr, ft = struct.unpack_from("<IIIII", d, off)
            if not (oft or nr):
                break
            noff = rva2off(oft or nr)
            name = d[noff:d.index(b"\x00", noff)].decode("ascii", "ignore")
            found = os.path.exists(os.path.join(sys32, name)) or os.path.exists(os.path.join(capi, name))
            print(("OK  " if found else "MISS"), name)
            off += 20
    except Exception as e:
        print("PE_PARSE_FAIL", type(e).__name__, str(e))
