"""Execute every relocated HTTP fd_set operand and compare native semantics.

Requires locally supplied original/candidate, capstone, pefile and unicorn.
Also checks the original stack fallback; no IDM process is launched.
"""
import argparse,struct
import pefile
from capstone import Cs,CS_ARCH_X86,CS_MODE_32
from capstone.x86_const import X86_OP_MEM
from unicorn import Uc,UC_ARCH_X86,UC_MODE_32
from unicorn.x86_const import *

ap=argparse.ArgumentParser();ap.add_argument('--original',required=True);ap.add_argument('--patched',required=True);a=ap.parse_args()
orig=pefile.PE(a.original);patch=pefile.PE(a.patched)
old=orig.get_memory_mapped_image();new=patch.get_memory_mapped_image()
md=Cs(CS_ARCH_X86,CS_MODE_32);md.detail=True;md.skipdata=True
BASE,OWNER,POOL,STACK=0x400000,0x21000000,0x22000000,0x23000000
offsets={0x278:0,0x27c:4,0x47c:0x804,0x480:0x808,0x680:0x1008,0x684:0x100c}
regs={n:globals()['UC_X86_REG_'+n.upper()] for n in ('eax','ebx','ecx','edx','esi','edi','ebp','esp')}
u=Uc(UC_ARCH_X86,UC_MODE_32)
for start,length in ((BASE,(len(new)+4095)&~4095),(OWNER,0x2000),(POOL,0x6a3000),(STACK,0x20000)):
 u.mem_map(start,length)
u.mem_write(BASE,new)
count=0
for ins in md.disasm(orig.sections[0].get_data(),BASE+orig.sections[0].VirtualAddress):
 if not ins.id or not 0x5968b0<=ins.address<0x5a0000:continue
 operands=[o for o in ins.operands if o.type==X86_OP_MEM and o.mem.disp in offsets]
 if not operands:continue
 assert len(operands)==1 and ins.reg_name(operands[0].mem.base)=='esi'
 assert new[ins.address-BASE]==0xe9,hex(ins.address)
 count+=1
 for capacity,indices in ((32,(0,31,32)),(512,(0,127,128,255,256,511))):
  for index in indices:
   mem=operands[0].mem
   oldaddr=OWNER+mem.disp+(index*mem.scale if mem.index else 0)
   newaddr=POOL+0x6a1000+offsets[mem.disp]+(index*mem.scale if mem.index else 0)
   results=[]
   for patched in (False,True):
    u.mem_write(ins.address,new[ins.address-BASE:ins.address-BASE+ins.size] if patched else bytes(ins.bytes))
    u.ctl_remove_cache(ins.address,ins.address+ins.size)
    u.mem_write(OWNER,bytes(0x2000));u.mem_write(POOL+0x6a1000,bytes(0x2000))
    u.mem_write(OWNER+0x274,struct.pack('<I',POOL));u.mem_write(OWNER+0x88c,struct.pack('<I',capacity))
    target=newaddr if patched and capacity==512 else oldaddr
    u.mem_write(target,struct.pack('<I',0x7fffffff))
    for n,r in regs.items():u.reg_write(r,OWNER if n=='esi' else STACK+0x10000 if n=='esp' else index)
    u.reg_write(UC_X86_REG_EFLAGS,0x247)
    u.emu_start(ins.address,ins.address+ins.size,count=100)
    assert u.reg_read(UC_X86_REG_EIP)==ins.address+ins.size
    state={n:u.reg_read(r) for n,r in regs.items()}
    if patched and capacity==512 and ins.mnemonic=='lea':
     dest=ins.reg_name(ins.operands[0].reg);state[dest]-=newaddr-oldaddr
    results.append((state,u.reg_read(UC_X86_REG_EFLAGS),bytes(u.mem_read(target,4))))
   assert results[0]==results[1],(hex(ins.address),ins.mnemonic,ins.op_str,capacity,index,results)
assert count==183,count
print('PASS all 183 fd_set detours: registers, flags, memory and select pointers; indices 0/31/32/127/128/255/256/511; original allocation fallback')

# The 15 slot-side consumers used ADD on an owner pointer loaded from +3208.
# These must resolve to the exact count pointers passed to select above.
count=0
for ins in md.disasm(orig.sections[0].get_data(),BASE+orig.sections[0].VirtualAddress):
 if not ins.id or not 0x58f000<=ins.address<0x593000:continue
 if ins.mnemonic!='add' or len(ins.operands)!=2:continue
 from capstone.x86_const import X86_OP_IMM
 if ins.operands[1].type!=X86_OP_IMM or ins.operands[1].imm not in (0x278,0x47c,0x680):continue
 count+=1;off=ins.operands[1].imm;dest=ins.reg_name(ins.operands[0].reg)
 for capacity in (32,512):
  results=[]
  for patched in (False,True):
   u.mem_write(ins.address,new[ins.address-BASE:ins.address-BASE+ins.size] if patched else bytes(ins.bytes))
   u.ctl_remove_cache(ins.address,ins.address+ins.size)
   u.mem_write(OWNER,bytes(0x2000))
   u.mem_write(OWNER+0x274,struct.pack('<I',POOL));u.mem_write(OWNER+0x88c,struct.pack('<I',capacity))
   for n,r in regs.items():u.reg_write(r,STACK+0x10000 if n=='esp' else 0x12345678)
   u.reg_write(regs[dest],OWNER);u.reg_write(UC_X86_REG_EFLAGS,0x247)
   u.emu_start(ins.address,ins.address+ins.size,count=100)
   assert u.reg_read(UC_X86_REG_EIP)==ins.address+ins.size
   state={n:u.reg_read(r) for n,r in regs.items()}
   if patched and capacity==512:
    assert state[dest]==POOL+0x6a1000+offsets[off]
    state[dest]=OWNER+off
   results.append((state,u.reg_read(UC_X86_REG_EFLAGS)))
  assert results[0]==results[1],(hex(ins.address),capacity,results)
assert count==15,count
print('PASS all 15 slot fd_set consumers: shared select pointers, registers, original ADD flags and allocation fallback')
