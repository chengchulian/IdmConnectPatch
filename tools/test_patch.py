"""Exercise the real patcher CLI using a local, hash-verified original."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile

ap = argparse.ArgumentParser()
ap.add_argument('--exe', required=True)
ap.add_argument('--original', required=True)
args = ap.parse_args()
exe = str(Path(args.exe).resolve())
original = Path(args.original).read_bytes()
original_hash = hashlib.sha256(original).hexdigest().upper()
assert original_hash == 'FDF7E1E59FC6948549F89E9BA3FD3968716B4954B5560F0FBCEC5104836825B4'
root = Path(__file__).resolve().parents[1]
metadata = (root/'src/IdmConnectPatch/PatchData.g.cs').read_text(encoding='utf-8-sig')
patched_hash = re.search(r'PatchedSha256 = "([A-F0-9]+)"', metadata)[1]

def run(*params, ok=True):
    result = subprocess.run([exe, *map(str, params)], capture_output=True)
    assert (result.returncode == 0) == ok, (params, result.stdout, result.stderr)
    return result

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()

with tempfile.TemporaryDirectory(prefix='idm-patch-check-') as directory:
    work = Path(directory)
    source, target = work/'original.exe', work/'patched.exe'
    source.write_bytes(original)
    run('--exe', source, '--output', target)
    assert sha(source) == original_hash and sha(target) == patched_hash
    assert not Path(str(target)+'.IdmConnectPatch.bak').exists()
    run('--exe', target, '--apply')
    assert sha(target) == patched_hash
    run('--exe', target, '--restore')
    assert sha(target) == original_hash
    run('--exe', target, '--apply')
    backup = Path(str(target)+'.IdmConnectPatch.bak')
    assert sha(backup) == original_hash and sha(target) == patched_hash
    run('--exe', target, '--restore')
    assert sha(target) == original_hash
    print('PASS original apply, idempotence, backup, restore without/with backup')

    legacy = bytearray(original)
    text = (root/'src/IdmConnectPatch/LegacyPatchData.g.cs').read_text(encoding='utf-8-sig')
    for off, before, after in re.findall(r'new\((\d+), Convert.FromHexString\("([A-F0-9]*)"\), Convert.FromHexString\("([A-F0-9]*)"\)\)', text):
        offset = int(off)
        a, b = bytes.fromhex(before), bytes.fromhex(after)
        assert legacy[offset:offset+len(a)] == a
        legacy[offset:offset+len(a)] = b
    old = work/'legacy.exe'
    old.write_bytes(legacy)
    run('--exe', old, '--apply')
    assert sha(old) == patched_hash
    assert sha(Path(str(old)+'.IdmConnectPatch.bak')) == original_hash
    run('--exe', old, '--restore')
    assert sha(old) == original_hash
    old.write_bytes(legacy)
    run('--exe', old, '--restore')
    assert sha(old) == original_hash
    print('PASS legacy upgrade and restore')

    unknown = work/'unknown.exe'
    corrupt = bytearray(original)
    corrupt[0x1000] ^= 1
    unknown.write_bytes(corrupt)
    target.write_bytes(b'preserve existing output')
    run('--exe', unknown, '--output', target, ok=False)
    assert target.read_bytes() == b'preserve existing output'
    run('--exe', unknown, '--apply', ok=False)
    run('--exe', unknown, '--restore', ok=False)
    assert unknown.read_bytes() == corrupt
    run('--exe', source, '--output', source, ok=False)
    assert sha(source) == original_hash
    run('--threads', '512', ok=False)
    print('PASS unknown hash rejection, output preservation, same-path rejection, invalid tier')

print('All CLI checks passed.')
