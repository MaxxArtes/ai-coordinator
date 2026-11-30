"""Short lab-only NumPy/OpenCL comparison on seeded float32 host arrays.

Both paths reuse allocated buffers. GPU timings include two uploads, the kernel,
and a synchronous download. Report one warm-up separately from paired repetitions.
"""
import ctypes as ct
from contextlib import ExitStack
import json
import os
from statistics import median
from time import perf_counter

for setting in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[setting] = "1"

import numpy as np

P, U, I, Z, FLAGS = ct.c_void_p, ct.c_uint32, ct.c_int32, ct.c_size_t, ct.c_uint64
REF = ct.byref
KERNEL = b"""
__kernel void vector(__global const float *a, __global const float *b, __global float *o) {
    size_t i=get_global_id(0); o[i]=a[i]+b[i];
}
__kernel void pixel(__global const float *a, __global const float *b, __global float *o) {
    size_t i=get_global_id(0); o[i]=fmax(a[i],b[i]);
}
__kernel void similarity(__global const float *a, __global const float *b, __global float *o) {
    size_t r=get_global_id(0); float s=0;
    for (int j=0;j<128;j++) s+=a[r*128+j]*b[r*128+j];
    o[r]=s;
}
"""


def check(rc):
    if rc != 0:
        raise RuntimeError(f"OpenCL error {rc}")


def opencl():
    dll = ct.WinDLL("OpenCL.dll", winmode=0x800)
    funcs = {
        "GetPlatformIDs": (I,U,P,P), "GetDeviceIDs": (I,P,FLAGS,U,P,P), "GetDeviceInfo": (I,P,U,Z,P,P),
        "CreateContext": (P,P,U,P,P,P,P), "CreateCommandQueue": (P,P,P,FLAGS,P),
        "CreateProgramWithSource": (P,P,U,P,P,P), "BuildProgram": (I,P,U,P,ct.c_char_p,P,P),
        "CreateKernel": (P,P,ct.c_char_p,P), "CreateBuffer": (P,P,FLAGS,Z,P,P), "SetKernelArg": (I,P,U,Z,P),
        "EnqueueWriteBuffer": (I,P,P,U,Z,Z,P,U,P,P), "EnqueueReadBuffer": (I,P,P,U,Z,Z,P,U,P,P),
        "EnqueueNDRangeKernel": (I,P,P,U,P,P,P,U,P,P),
    }
    for obj in ("Context", "CommandQueue", "Program", "Kernel", "MemObject"):
        funcs["Release"+obj] = (I, P)
    for name, (result, *params) in funcs.items():
        fn = getattr(dll, "cl"+name)
        fn.argtypes, fn.restype = params, result
    return dll


def ids(func, *args):
    count = U()
    rc = func(*args, 0, None, REF(count))
    if rc == -1:  # CL_DEVICE_NOT_FOUND
        return []
    check(rc)
    if not count.value:
        return []
    result = (P * count.value)()
    check(func(*args, count, result, None))
    return list(result)


def seconds(fn):
    start = perf_counter()
    fn()
    return perf_counter() - start


def one_device(dll, device):
    device = P(device)
    err = I()
    label = ct.create_string_buffer(256)
    check(dll.clGetDeviceInfo(device, 0x102B, 256, label, None))
    rng = np.random.default_rng(7351)
    a, b = (rng.random(65536, dtype=np.float32) for _ in range(2))
    results = {}
    with ExitStack() as stack:
        def own(handle, release):
            check(err.value)
            if not handle:
                raise RuntimeError("missing OpenCL handle")
            stack.callback(release, handle)
            return P(handle)

        start = perf_counter()
        ctx = own(dll.clCreateContext(None, 1, REF(device), None, None, REF(err)), dll.clReleaseContext)
        queue = own(dll.clCreateCommandQueue(ctx, device, 0, REF(err)), dll.clReleaseCommandQueue)
        source = ct.c_char_p(KERNEL)
        prog = own(dll.clCreateProgramWithSource(ctx, 1, REF(source), None, REF(err)), dll.clReleaseProgram)
        check(dll.clBuildProgram(prog, 1, REF(device), None, None, None))
        bufs = [own(dll.clCreateBuffer(ctx, flags, a.nbytes, None, REF(err)), dll.clReleaseMemObject)
                for flags in (4, 4, 2)]
        setup_ms = (perf_counter() - start)*1000
        for name in ("vector", "pixel", "similarity"):
            kern = own(dll.clCreateKernel(prog, name.encode(), REF(err)), dll.clReleaseKernel)
            for i, buf in enumerate(bufs):
                check(dll.clSetKernelArg(kern, i, ct.sizeof(P), REF(buf)))
            n = a.size // 128 if name == "similarity" else a.size
            cpu_out, gpu_out = (np.empty(n, np.float32) for _ in range(2))
            size = Z(n)

            def cpu():
                if name == "similarity":
                    np.einsum("ij,ij->i", a.reshape(-1,128), b.reshape(-1,128), out=cpu_out, optimize=False)
                elif name == "pixel":
                    np.maximum(a, b, out=cpu_out)
                else:
                    np.add(a, b, out=cpu_out)

            def gpu():
                for arr, buf in zip((a,b), bufs[:2]):
                    check(dll.clEnqueueWriteBuffer(queue, buf, 1, 0, arr.nbytes, arr.ctypes.data, 0, None, None))
                check(dll.clEnqueueNDRangeKernel(queue, kern, 1, None, REF(size), None, 0, None, None))
                check(dll.clEnqueueReadBuffer(queue, bufs[2], 1, 0, gpu_out.nbytes, gpu_out.ctypes.data,
                                              0, None, None))

            first_gpu_ms = 1000*seconds(gpu)
            cpu()
            np.testing.assert_allclose(gpu_out, cpu_out, rtol=2e-6, atol=2e-6)
            times = {"cpu": [], "gpu": []}
            for i in range(9):
                pair = [("cpu",cpu), ("gpu",gpu)]
                for key, fn in pair if i%2 else reversed(pair):
                    times[key].append(seconds(fn)*1000)
            results[name] = {"n_output": n, "n_input": a.size, "verified": True, "first_gpu_ms": first_gpu_ms,
                             "median_ms": {key:median(vals) for key, vals in times.items()}, "ms":times}
    return {"name":label.value.decode(), "setup_ms":setup_ms, "measurements":results}


if __name__ == "__main__":
    dll = opencl()
    print(json.dumps([one_device(dll, device) for platform in ids(dll.clGetPlatformIDs)
                      for device in ids(dll.clGetDeviceIDs, platform, 4)], indent=2))
