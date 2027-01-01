"""Build the supported native patch from a hash-verified local IDM original.
Requires pefile, capstone, keystone-engine. Does not distribute IDM binaries.
"""
import argparse, hashlib, re, struct
from pathlib import Path
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86_const import X86_OP_MEM, X86_OP_IMM
from keystone import Ks, KS_ARCH_X86, KS_MODE_32

ORIGINAL='FDF7E1E59FC6948549F89E9BA3FD3968716B4954B5560F0FBCEC5104836825B4'
ap=argparse.ArgumentParser(); ap.add_argument('--original',required=True); ap.add_argument('--out',required=True); args=ap.parse_args()
original=Path(args.original).read_bytes(); assert hashlib.sha256(original).hexdigest().upper()==ORIGINAL
p=pefile.PE(data=original); data=bytearray(original); ks=Ks(KS_ARCH_X86,KS_MODE_32)
patch_va=0x400000+p.OPTIONAL_HEADER.SizeOfImage
patch_offset=len(original)
SECTION_SIZE=0x4000
POOL_BYTES=0x6a1000
POOL_ALLOCATION=POOL_BYTES+0x2000
def raw(va): return patch_offset+va-patch_va if va>=patch_va else p.get_offset_from_rva(va-0x400000)
def asm(body,va): return bytes(ks.asm(body,addr=va)[0])
def patch(va,old,new):
 o=raw(va); assert data[o:o+len(old)]==old,(hex(va),data[o:o+len(old)].hex()); assert len(old)==len(new); data[o:o+len(old)]=new
# Retain the verified legacy pool/clamp changes. Its optional MFC null guard is removed.
for off,old,new in re.findall(r'new\((\d+), Convert.FromHexString\("([A-F0-9]+)"\), Convert.FromHexString\("([A-F0-9]+)"\)\)',(Path(__file__).resolve().parents[1]/'src/IdmConnectPatch/LegacyPatchData.g.cs').read_text(encoding='utf-8-sig')):
 o=int(off); a=bytes.fromhex(old); b=bytes.fromhex(new); assert data[o:o+len(a)]==a; data[o:o+len(b)]=b
for va,n in [(0x502e32,22),(0x615de3,5),(0x5baaf3,0x91)]:
 o=raw(va);data[o:o+n]=original[o:o+n]
# New references are relative or object based, preserving existing relocations.
assert patch_offset%p.OPTIONAL_HEADER.FileAlignment==0
header=p.sections[-1].get_file_offset()+40
assert header+40<=p.OPTIONAL_HEADER.SizeOfHeaders
assert data[header:header+40]==bytes(40)
data[header:header+40]=struct.pack('<8sIIIIIIHHI',b'.idmp\0\0\0',SECTION_SIZE,patch_va-0x400000,SECTION_SIZE,patch_offset,0,0,0,0,0x60000020)
struct.pack_into('<H',data,p.FILE_HEADER.get_field_absolute_offset('NumberOfSections'),p.FILE_HEADER.NumberOfSections+1)
struct.pack_into('<I',data,p.OPTIONAL_HEADER.get_field_absolute_offset('SizeOfImage'),p.OPTIONAL_HEADER.SizeOfImage+SECTION_SIZE)
struct.pack_into('<I',data,p.OPTIONAL_HEADER.get_field_absolute_offset('SizeOfCode'),p.OPTIONAL_HEADER.SizeOfCode+SECTION_SIZE)
data.extend(b'\xcc'*SECTION_SIZE)
caves=[[patch_va,SECTION_SIZE]]
used=[]
def place(body):
 for c in caves:
  va,n=c; code=asm(body,va)
  if len(code)<=n:
   patch(va,b'\xcc'*len(code),code); c[0]+=len(code); c[1]-=len(code); used.append((va,len(code))); return va
 raise ValueError('No padding space for '+body)
def detour(va,n,body):
 old=bytes(data[raw(va):raw(va)+n]); dest=place(body); patch(va,old,asm(f'jmp {dest}',va)+b'\x90'*(n-5)); return dest
# +1b0 is the mutable task count. +88c is unused tail padding within
# every original 0x890-byte owner; use it for immutable physical capacity.
for va,n,reg,parent,yes,no in [
 (0x596457,5,'esi','edi',0x596473,0x59645c),
 (0x596536,5,'eax','edi',0x596573,0x59653b),
 (0x596556,5,'eax','edi',0x596573,0x59655b),
 (0x5965d8,9,'ebx','esi',0x5966b0,0x5965e1)]:
 detour(va,n,f'cmp {reg},dword ptr [{parent}+0x88c]; jge {yes}; jmp {no}')
detour(0x5bab7f,5,'cmp eax,dword ptr [esi+0x88c]; jle cap_ok; mov eax,dword ptr [esi+0x88c]; cap_ok: pop edi; pop esi; pop ebp; pop ebx; ret')
detour(0x5baaf3,9,'jmp 0x5bab7f')
detour(0x5bab43,10,'cmp eax,dword ptr [esi+0x88c]; jle main_cap_ok; mov eax,dword ptr [esi+0x88c]; main_cap_ok: jmp 0x5bab4d')
# Reserving 512 slots must not initialize the requested count to 512.
patch(0x693d40,asm('mov dword ptr [esi+0x1b0],512',0x693d40),asm('mov dword ptr [esi+0x1b0],1',0x693d40))
patch(0x5bb859,asm('mov dword ptr [esi+0x1ac],512',0x5bb859),asm('mov dword ptr [esi+0x1ac],32',0x5bb859))
detour(0x59792e,6,f'''pushad; mov dword ptr [esi+0x88c],32;
 push {POOL_ALLOCATION}; call 0x6108fa; add esp,4; test eax,eax; jz pool_done;
 mov dword ptr [esi+0x88c],512; mov ebx,eax; xor esi,esi;
 movzx eax,word ptr [ebp+4]; cmp eax,0xd119; je type_b;
 cmp eax,0xdc39; jne type_ready; type_b: inc esi;
 type_ready: xor edi,edi;
 pool_ctor: imul ecx,edi,0x3508; add ecx,ebx; test esi,esi; jnz ctor_b;
 call 0x5bd830; jmp ctor_next; ctor_b: call 0x58ebb0;
 ctor_next: inc edi; cmp edi,512; jb pool_ctor; mov dword ptr [esp+0x14],ebx;
 pool_done: popad; mov dword ptr [esi+0x274],edx; jmp 0x597934''')
# 596ed0 is a reusable shutdown method, not the C++ destructor. Do not free
# its pool: the owning object's destructor still accesses every slot later.
o=raw(0x596f26);data[o:o+7]=original[o:o+7]
# The base owner destructor still closes file objects embedded in these slots.
# Run it BEFORE element destruction/free, matching the original stack lifetime.
# The trivial A element destructor delegates to B.
release_tail=place('push ebx; call 0x610929; add esp,4; popad; jmp 0x5964b2')
release_loop=place(f'pool_dtor: sub esi,0x3508; mov ecx,esi; call 0x5bd370; dec edi; jnz pool_dtor; jmp {release_tail}')
release=place(f'pushad; mov ebx,dword ptr [edi+0x274]; lea esi,[ebx+0x6a1000]; mov edi,512; jmp {release_loop}')
detour(0x5964ad,5,f'call 0x5bb9f0; cmp dword ptr [edi+0x88c],512; je {release}; jmp 0x5964b2')
# The HTTP owner's three fd_sets originally contain 128 sockets each. Merely
# enlarging the slot pool leaves slots >=128 waiting for select indefinitely.
# Relocate every direct set access (including pointers passed to select) into
# the SAME allocation's tail. Each set holds 512 sockets plus its count.
# Keep the original owner and stack layout, and preserve the 32-slot malloc
# failure path by executing its original memory operand.
fd_ranges=[(0x5968b0,0x596ca9),(0x599950,0x599a80),
 (0x59a5e0,0x59a6b0),(0x59aa20,0x59ab80),(0x59ad62,0x59ad7b),
 (0x59b630,0x59b704),(0x59c2b0,0x59c410),
 (0x59e170,0x59e3c3),(0x59efd0,0x59f040),
 (0x59f9c0,0x59fa30),(0x59fd90,0x59fe40)]
fd_offsets={0x278:0,0x27c:4,0x47c:0x804,0x480:0x808,
 0x680:0x1008,0x684:0x100c}
fd_md=Cs(CS_ARCH_X86,CS_MODE_32);fd_md.detail=True;fd_md.skipdata=True
fd_sites=[];fd_limits=[]
for ins in fd_md.disasm(p.sections[0].get_data(),0x400000+p.sections[0].VirtualAddress):
 if not ins.id or not any(a<=ins.address<z for a,z in fd_ranges):continue
 operands=[o for o in ins.operands if o.type==X86_OP_MEM and o.mem.disp in fd_offsets]
 if operands:
  assert len(operands)==1 and ins.reg_name(operands[0].mem.base)=='esi'
  assert ins.size>=5 and 'esp' not in ins.op_str
  regs={ins.reg_name(r) for group in ins.regs_access() for r in group}
  scratch=next(r for r in ('edx','ecx','eax','ebx','edi','ebp') if r not in regs)
  off=operands[0].mem.disp
  body=ins.mnemonic+' '+ins.op_str
  relocated=body.replace('[esi',f'[{scratch}').replace(hex(off),hex(POOL_BYTES+fd_offsets[off]))
  detour(ins.address,ins.size,f'''pushfd; cmp dword ptr [esi+0x88c],512;
   je fd_heap; popfd; {body}; jmp {ins.address+ins.size};
   fd_heap: popfd; push {scratch}; mov {scratch},dword ptr [esi+0x274];
   {relocated}; pop {scratch}; jmp {ins.address+ins.size}''')
  fd_sites.append(ins.address)
 elif ins.mnemonic=='cmp' and any(o.type==X86_OP_IMM and o.imm==128 for o in ins.operands):
  patch(ins.address,ins.bytes,asm('cmp '+ins.op_str.replace('0x80','0x200'),ins.address))
  fd_limits.append(ins.address)
assert len(fd_sites)==183,(len(fd_sites),[hex(x) for x in fd_sites])
assert len(fd_limits)==30,(len(fd_limits),[hex(x) for x in fd_limits])
print('relocated fd_set accesses',len(fd_sites),'capacity checks',len(fd_limits))
# Slot workers obtain their owner through slot+3208 and form fd_set pointers
# with ADD, rather than the owner's ESI-relative operands above. Both the
# producer (select) and consumers (__WSAFDIsSet) must use the same sets.
# Execute the original ADD first, then retain its flags while redirecting the
# result. No scratch register or slot/owner layout change is needed.
slot_fd_sites=[]
previous=None
for ins in fd_md.disasm(p.sections[0].get_data(),0x400000+p.sections[0].VirtualAddress):
 if (ins.id and 0x58f000<=ins.address<0x593000 and ins.mnemonic=='add'
     and len(ins.operands)==2 and ins.operands[1].type==X86_OP_IMM
     and ins.operands[1].imm in (0x278,0x47c,0x680)):
  reg=ins.reg_name(ins.operands[0].reg);off=ins.operands[1].imm
  assert previous and previous.address+previous.size==ins.address
  assert previous.mnemonic=='mov' and previous.op_str==f'{reg}, dword ptr [esi + 0x3208]'
  detour(ins.address,ins.size,f'''{ins.mnemonic} {ins.op_str}; pushfd;
   cmp dword ptr [{reg}+{0x88c-off}],512; jne slot_fd_done;
   mov {reg},dword ptr [{reg}+{0x274-off}];
   lea {reg},[{reg}+{POOL_BYTES+fd_offsets[off]}];
   slot_fd_done: popfd; jmp {ins.address+ins.size}''')
  slot_fd_sites.append(ins.address)
 previous=ins
assert len(slot_fd_sites)==15,(len(slot_fd_sites),[hex(x) for x in slot_fd_sites])
print('relocated slot fd_set consumers',len(slot_fd_sites))
# Native connection combo: add strings on the stack; EBX already holds SendMessageA.
add_string=place('push eax; mov eax,esp; push eax; push 0; push 0x143; push dword ptr [esi+0x1a8]; call ebx; add esp,4; ret')
body='pushad; '
tail=place(f'mov eax,3552562; call {add_string}; popad; mov eax,dword ptr [esi+0x1a8]; jmp 0x5062b8')
for v in ['64','128']:
 value=int.from_bytes(v.encode().ljust(4,b'\0'),'little')
 body+=f'mov eax,{value}; call {add_string}; '
body+=f'jmp {tail}'
detour(0x5062b2,6,body)
# The options sheet saves only explicitly whitelisted values.
save_tail=place('cmp eax,128; je 0x519c0b; cmp eax,256; je 0x519c0b; jmp 0x519c16')
detour(0x519c06,5,f'cmp eax,32; je 0x519c0b; cmp eax,64; je 0x519c0b; jmp {save_tail}')
# Two graph caches indexed by connection ID were embedded as 32*8-byte arrays.
# Move both into the appended object tail, each with 512 entries.
patch(0x5c803e,asm('push 0xc20',0x5c803e),asm('push 0x2c20',0x5c803e))
md=Cs(CS_ARCH_X86,CS_MODE_32);md.detail=True
img=p.get_memory_mapped_image()
for ins in md.disasm(img[0xa0c90:0xa1038],0x4a0c90):
 if ins.disp in (0x30,0x34,0x130,0x134) and '*8' in ins.op_str:
  newdisp={0x30:0xab8,0x34:0xabc,0x130:0x1ab8,0x134:0x1abc}[ins.disp]
  body=ins.mnemonic+' '+ins.op_str.replace(hex(ins.disp),hex(newdisp))
  code=asm(body,ins.address)
  if len(code)==ins.size: patch(ins.address,ins.bytes,code)
  elif ins.address==0x4a101b:
   # Include the preceding push instead of moving the following absolute IAT
   # call. Its existing base relocation must stay at its original address.
   detour(0x4a101a,5,'push edi; '+body+'; jmp 0x4a101f')
  else:
   # Include following instruction(s) until a five-byte branch fits; preserve them exactly.
   following=list(md.disasm(img[ins.address-0x400000+ins.size:ins.address-0x400000+16],ins.address+ins.size))
   n=ins.size; extra=[]
   for nxt in following:
    if n>=5:break
    assert nxt.mnemonic != 'jmp' and not nxt.mnemonic.startswith('j')
    n+=nxt.size;extra.append(nxt.mnemonic+' '+nxt.op_str)
   detour(ins.address,n,body+'; '+'; '.join(extra)+f'; jmp {ins.address+n}')
detour(0x4a15f8,9,'lea edx,[eax+0x1ab8]; mov esi,512; jmp 0x4a1601')
patch(0x4a1601,asm('mov dword ptr [edx-0x100],ecx',0x4a1601),asm('mov dword ptr [edx-0x1000],ecx',0x4a1601))
patch(0x4a1607,asm('mov dword ptr [edx-0xfc],ecx',0x4a1607),asm('mov dword ptr [edx-0xffc],ecx',0x4a1607))
# Disable lexical sorting and insert at numeric slot index, retaining lParam.
style_offset=0x5b75fc
assert struct.unpack_from('<I',data,style_offset)[0]==0x50010011
struct.pack_into('<I',data,style_offset,0x50010001)
patch(0x4a2d19,asm('mov dword ptr [esp+0x10],0',0x4a2d19),asm('mov dword ptr [esp+0xc],edi',0x4a2d19)+b'\x90'*4)
patch(0x4a2d21,b'\x7d\x10',b'\xeb\x10')
# Start empty; detail updates synchronize to this task's live connection count.
detour(0x4a38ba,5,'jmp 0x4a38ca')
detour(0x4a4ed0,0x24,'xor eax,eax; lea edi,[esi+0x9f8]; mov ecx,128; rep stosd; jmp 0x4a4ef4')
def import_thunk(iat):
 va=caves[0][0]
 return place(f'call {va+5}; pop edx; jmp dword ptr [edx+{iat-va-5}]')
get_item=import_thunk(0x694808)
send_message=import_thunk(0x694804)
sync_rows=place(f'''pushad; mov esi,ecx; mov eax,dword ptr [esi+0x74];
 test eax,eax; jz rows_done; mov eax,dword ptr [eax+0x968];
 test eax,eax; jz rows_done; mov edi,dword ptr [eax+0x1b0];
 test edi,edi; jle rows_done; cmp edi,256; jle rows_count_ok; mov edi,256;
 rows_count_ok: push 0x499; push dword ptr [esi+0x20]; call {get_item};
 test eax,eax; jz rows_done; mov ebp,eax;
 push 0; push 0; push 0x1004; push ebp; call {send_message}; mov ebx,eax;
 rows_resize: cmp ebx,edi; je rows_done; jl rows_grow;
 dec ebx; push 0; push ebx; push 0x1008; push ebp; call {send_message};
 test eax,eax; jz rows_done; jmp rows_resize;
 rows_grow: push ebx; mov ecx,esi; call 0x4a2cd0;
 test eax,eax; js rows_done; inc ebx; jmp rows_resize;
 rows_done: popad; ret''')
detour(0x4a3322,10,f'call {sync_rows}; mov eax,dword ptr [ecx+0x20]; mov ebx,dword ptr [esp+0x88]; jmp 0x4a332c')
# Every base relocation must still refer to the original absolute operand.
# Moving one into padding without moving its relocation breaks ASLR.
for block in p.DIRECTORY_ENTRY_BASERELOC:
 for entry in block.entries:
  if entry.type==3:
   o=p.get_offset_from_rva(entry.rva)
   assert data[o:o+4]==original[o:o+4],f'Overwritten base relocation {entry.rva:#x}'
Path(args.out).write_bytes(data)
print('sha256',hashlib.sha256(data).hexdigest().upper(),'size',len(data),'new caves',used)
