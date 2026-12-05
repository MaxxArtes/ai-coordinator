"""Quota notification fixture without a real provider or authorization effects."""
import binascii
import sys


def table():
    out=[]
    for i in range(256):
        for _ in range(8):
            i=(i>>1)^(0xedb88320 if i&1 else 0)
        out.append(i)
    return tuple(out)


TABLE=table()


def crc(payload):
    x=0xffffffff
    for b in payload:
        x=TABLE[(x^b)&255]^(x>>8)
    return x^0xffffffff


def interpret(line, digest):
    fields=line.rstrip(b"\r\n").split(b" ",3)
    if len(fields)!=4:
        return b"invalid\n"
    key,remaining,age,payload=fields
    if (len(key)>16 or len(remaining)>5 or len(age)>5 or not key.isdigit()
            or not remaining.isdigit() or not age.isdigit()):
        return b"invalid\n"
    used,delay=int(remaining),int(age)
    status=b"unknown" if delay>30 or used>100 else b"warn" if used<=10 else b"ok"
    return key+b" "+status+b" "+f"{digest(payload):08x}".encode()+b"\n"


if __name__=="__main__":
    digest=crc if "--pure" in sys.argv else binascii.crc32
    for row in sys.stdin.buffer:
        sys.stdout.buffer.write(interpret(row,digest))
        sys.stdout.buffer.flush()
