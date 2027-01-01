"""Execute native pool boundary/lifetime paths in an isolated x86 emulator.

Requires pefile and unicorn. Uses a local candidate, never launches IDM.
"""
import argparse
import struct
import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
from unicorn.x86_const import *

ap = argparse.ArgumentParser()
ap.add_argument('--patched', required=True)
args = ap.parse_args()
pe = pefile.PE(args.patched)
image = pe.get_memory_mapped_image()
BASE, STACK, OWNER, POOL, STOP = 0x400000, 0x20000000, 0x21000000, 0x22000000, 0x24000000

def machine(capacity=512):
    u = Uc(UC_ARCH_X86, UC_MODE_32)
    u.mem_map(BASE, (len(image)+4095)&~4095)
    u.mem_write(BASE, image)
    u.mem_map(STACK, 0x20000)
    u.mem_map(OWNER, 0x1000)
    u.mem_map(STOP, 0x1000)
    u.reg_write(UC_X86_REG_ESP, STACK+0x8000)
    u.reg_write(UC_X86_REG_EBP, STACK+0x10000)
    u.mem_write(OWNER+0x1b0, struct.pack('<I', 256))
    u.mem_write(OWNER+0x88c, struct.pack('<I', capacity))
    u.mem_write(OWNER+0x274, struct.pack('<I', POOL))
    return u

def word(u, address):
    return struct.unpack('<I', u.mem_read(address, 4))[0]

for failed in (False, True):
    for caller, ctor in ((0x5cce8d, 0x5bd830), (0x5cd119, 0x58ebb0)):
        u = machine()
        created = []
        for address in (0x6108fa, 0x5bd830, 0x58ebb0):
            u.mem_write(address, b'\xc3')
        def hook(uc, address, size, data):
            if address == 0x6108fa:
                assert word(uc, uc.reg_read(UC_X86_REG_ESP)+4) == 0x6a3000
                uc.reg_write(UC_X86_REG_EAX, 0 if failed else POOL)
            elif address in (0x5bd830, 0x58ebb0):
                assert address == ctor
                created.append(uc.reg_read(UC_X86_REG_ECX))
        u.hook_add(UC_HOOK_CODE, hook)
        u.reg_write(UC_X86_REG_ESI, OWNER)
        u.reg_write(UC_X86_REG_EDX, 0x23000000)
        u.reg_write(UC_X86_REG_EBX, 0x12345678)
        u.mem_write(STACK+0x10004, struct.pack('<I', caller))
        u.emu_start(0x59792e, 0x597934, count=20000)
        assert u.reg_read(UC_X86_REG_EIP) == 0x597934
        assert u.reg_read(UC_X86_REG_ESP) == STACK+0x8000
        assert u.reg_read(UC_X86_REG_EBX) == 0x12345678
        assert word(u, OWNER+0x88c) == (32 if failed else 512)
        assert word(u, OWNER+0x1b0) == 256
        assert word(u, OWNER+0x274) == (0x23000000 if failed else POOL)
        assert created == ([] if failed else [POOL+i*0x3508 for i in range(512)])
print('PASS A/B construction, 512 initialized slots, allocation failure fallback and register preservation')

for capacity in (32, 512):
    u = machine(capacity)
    destroyed, freed = [], []
    base_destroyed = []
    for address in (0x5bd370, 0x610929, 0x5bb9f0):
        u.mem_write(address, b'\xc3')
    def hook(uc, address, size, data):
        if address == 0x5bb9f0:
            assert not destroyed and not freed
            base_destroyed.append(True)
        elif address == 0x5bd370:
            assert base_destroyed == [True]
            destroyed.append(uc.reg_read(UC_X86_REG_ECX))
        elif address == 0x610929:
            freed.append(word(uc, uc.reg_read(UC_X86_REG_ESP)+4))
            assert len(destroyed) == 512
    u.hook_add(UC_HOOK_CODE, hook)
    u.reg_write(UC_X86_REG_EDI, OWNER)
    u.reg_write(UC_X86_REG_EBX, 1)
    u.emu_start(0x5964ad, 0x5964b2, count=10000)
    assert base_destroyed == [True]
    assert u.reg_read(UC_X86_REG_EIP) == 0x5964b2
    assert u.reg_read(UC_X86_REG_ESP) == STACK+0x8000
    assert destroyed == ([] if capacity == 32 else [POOL+i*0x3508 for i in reversed(range(512))])
    assert freed == ([] if capacity == 32 else [POOL])
print('PASS base owner cleanup before reverse element destruction and exactly one heap release; stack fallback is not freed')

sites = [
    (0x596457, UC_X86_REG_ESI, UC_X86_REG_EDI, 0x596473, 0x59645c),
    (0x596536, UC_X86_REG_EAX, UC_X86_REG_EDI, 0x596573, 0x59653b),
    (0x596556, UC_X86_REG_EAX, UC_X86_REG_EDI, 0x596573, 0x59655b),
    (0x5965d8, UC_X86_REG_EBX, UC_X86_REG_ESI, 0x5966b0, 0x5965e1),
]
for capacity in (32, 512):
    for site, index_reg, owner_reg, end, body in sites:
        for index in (capacity-1, capacity, capacity+1):
            u = machine(capacity)
            u.reg_write(owner_reg, OWNER)
            u.reg_write(index_reg, index)
            def stop(uc, address, size, data):
                if address in (end, body):
                    uc.emu_stop()
            u.hook_add(UC_HOOK_CODE, stop)
            u.emu_start(site, STOP, count=20)
            assert u.reg_read(UC_X86_REG_EIP) == (body if index < capacity else end)
    for requested in (1, 32, 64, 128, 256, 512, 1024):
        u = machine(capacity)
        u.reg_write(UC_X86_REG_ESI, OWNER)
        u.reg_write(UC_X86_REG_EAX, requested)
        u.mem_write(STACK+0x8000, struct.pack('<IIIII', 1, 2, 3, 4, STOP))
        u.emu_start(0x5bab7f, STOP, count=30)
        assert u.reg_read(UC_X86_REG_EAX) == min(requested, capacity)
print('PASS all four loop boundaries and connection-count capacity clamp')

# Exercise the complete early-return branch, including register pops; the old
# candidate accidentally branched into the middle of an immediate operand.
for capacity in (32, 512):
    for requested in (1, 32, 64, 128, 256, 512, 1024):
        u=machine(capacity)
        u.reg_write(UC_X86_REG_ESI,OWNER)
        u.reg_write(UC_X86_REG_EAX,requested)
        u.mem_write(STACK+0x8000,struct.pack('<IIIII',1,2,3,4,STOP))
        u.emu_start(0x5baaf3,STOP,count=40)
        assert u.reg_read(UC_X86_REG_EAX)==min(requested,capacity)
        u=machine(capacity)
        u.reg_write(UC_X86_REG_ESI,OWNER)
        u.reg_write(UC_X86_REG_EAX,requested)
        u.emu_start(0x5bab43,0x5bab4d,count=20)
        assert u.reg_read(UC_X86_REG_EAX)==min(requested,capacity)
print('PASS complete early-return and main capacity paths with an independent mutable task count')

# Execute the real row synchronization and insertion code, replacing only
# OS/CRT calls. Verify LVITEM numeric position AND stable lParam mapping.
assert struct.unpack_from('<I',pe.__data__,0x5b75fc)[0]==0x50010001
u=machine()
DIALOG,TASK=0x25000000,0x26000000
u.mem_map(DIALOG,0x4000);u.mem_map(TASK,0x1000)
u.mem_write(DIALOG+0x74,struct.pack('<I',TASK))
u.mem_write(TASK+0x968,struct.pack('<I',OWNER))
u.mem_write(DIALOG+0x20,struct.pack('<I',123))
u.mem_write(0x694808,struct.pack('<I',STOP+0x100))
u.mem_write(0x694804,struct.pack('<I',STOP+0x200))
u.mem_write(STOP+0x100,b'\xc2\x08\x00')
u.mem_write(STOP+0x200,b'\xc2\x10\x00')
for address in (0x63cbe0,0x63f3e8,0x63c500):u.mem_write(address,b'\xc3')
rows=[]
def row_hook(uc,address,size,data):
    sp=uc.reg_read(UC_X86_REG_ESP)
    if address==STOP+0x100:
        assert word(uc,sp+8)==0x499
        uc.reg_write(UC_X86_REG_EAX,456)
    elif address==0x63cbe0:
        dest,value,length=[word(uc,sp+i) for i in (4,8,12)]
        uc.mem_write(dest,bytes([value])*length)
    elif address==0x63f3e8:
        dest,fmt,value=[word(uc,sp+i) for i in (4,8,12)]
        assert bytes(uc.mem_read(fmt,3))==b'%d\0'
        text=str(value).encode();uc.mem_write(dest,text+b'\0')
        uc.reg_write(UC_X86_REG_EAX,len(text))
    elif address==STOP+0x200:
        hwnd,msg,wparam,lparam=[word(uc,sp+i) for i in (4,8,12,16)]
        assert hwnd==456
        if msg==0x1004:result=len(rows)
        elif msg==0x1008:
            assert wparam==len(rows)-1
            rows.pop();result=1
        elif msg==0x1007:
            fields=[word(uc,lparam+i) for i in (0,4,8,20,32)]
            mask,index,subitem,ptr,slot=fields
            assert mask==5 and subitem==0 and index==slot==len(rows)
            label=bytes(uc.mem_read(ptr,8)).split(b'\0')[0].decode()
            assert int(label)==slot+1
            rows.insert(index,(slot,label));result=index
        else:raise AssertionError(hex(msg))
        uc.reg_write(UC_X86_REG_EAX,result)
u.hook_add(UC_HOOK_CODE,row_hook)
for count in (1,2,9,10,24,32,64,99,100,128,256,64,128,32,1,256):
    u.mem_write(OWNER+0x1b0,struct.pack('<I',count))
    u.reg_write(UC_X86_REG_ECX,DIALOG)
    u.reg_write(UC_X86_REG_ESP,STACK+0x8000)
    u.reg_write(UC_X86_REG_ESI,0x11111111)
    u.reg_write(UC_X86_REG_EDI,0x22222222)
    u.reg_write(UC_X86_REG_EBP,0x33333333)
    u.emu_start(0x4a3322,0x4a332c,count=200000)
    assert rows==[(i,str(i+1)) for i in range(count)]
    assert u.reg_read(UC_X86_REG_ESP)==STACK+0x8000
    assert u.reg_read(UC_X86_REG_ECX)==DIALOG
    assert u.reg_read(UC_X86_REG_ESI)==0x11111111
    assert u.reg_read(UC_X86_REG_EDI)==0x22222222
    assert u.reg_read(UC_X86_REG_EBP)==0x33333333
# Missing owner during startup/completion preserves the last real rows.
u.mem_write(TASK+0x968,struct.pack('<I',0))
u.emu_start(0x4a3322,0x4a332c,count=200)
assert len(rows)==256
print('PASS live row counts, growth/shrink, numeric order 1..256, slot mapping and register/stack preservation')

# Execute native option additions and the extended save whitelist.
u=machine();added=[]
u.reg_write(UC_X86_REG_ESI,OWNER)
u.reg_write(UC_X86_REG_EBX,STOP+0x100)
u.mem_write(STOP+0x100,b'\xc2\x10\x00')
u.mem_write(OWNER+0x1a8,struct.pack('<I',456))
def combo_hook(uc,address,size,data):
    if address==STOP+0x100:
        sp=uc.reg_read(UC_X86_REG_ESP)
        assert [word(uc,sp+i) for i in (4,8,12)]==[456,0x143,0]
        p=word(uc,sp+16)
        added.append(bytes(uc.mem_read(p,4)).split(b'\0')[0].decode())
u.hook_add(UC_HOOK_CODE,combo_hook)
u.emu_start(0x5062b2,0x5062b8,count=200)
assert added==['64','128','256']
assert u.reg_read(UC_X86_REG_EAX)==456
assert u.reg_read(UC_X86_REG_ESP)==STACK+0x8000
for value in (32,64,128,256,512,1024):
    u=machine();u.reg_write(UC_X86_REG_EAX,value)
    def save_stop(uc,address,size,data):
        if address in (0x519c0b,0x519c16):uc.emu_stop()
    u.hook_add(UC_HOOK_CODE,save_stop)
    u.emu_start(0x519c06,STOP,count=30)
    assert u.reg_read(UC_X86_REG_EIP)==(0x519c0b if value<=256 else 0x519c16)
print('PASS native 64/128/256 combo additions, save whitelist and 512 rejection')
