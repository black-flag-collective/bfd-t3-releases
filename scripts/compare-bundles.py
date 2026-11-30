#!/usr/bin/env python3
"""Prove a stamped app is upstream's app: every file matches except the stamp.

Mach-O files are compared without their code signature and the size fields that point at it,\nsince re-signing rewrites only those.
Allowed differences: Info.plist keys the stamp sets, the icon, the update feed's owner and repo,
the removed provisioning profile and signature files. Anything else fails.

usage: compare-bundles.py <upstream.app> <stamped.app>
"""
import hashlib
from pathlib import Path
import plistlib
import struct
import sys

# CFBundleName must stay upstream's: Electron locates its helper apps by it.
STAMPED_PLIST_KEYS = {'CFBundleDisplayName', 'ElectronTeamID', 'CFBundleIconName'}


def files(root):
    found = {}
    for path in root.rglob('*'):
        if path.is_file() and not path.is_symlink():
            relative = path.relative_to(root).as_posix()
            if '/_CodeSignature/' not in f'/{relative}' and not relative.endswith('/CodeResources'):
                found[relative] = path
    return found


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


FAT_MAGICS = {b'\xca\xfe\xba\xbe': ('>', 'iiIII'), b'\xbe\xba\xfe\xca': ('<', 'iiIII'),
              b'\xca\xfe\xba\xbf': ('>', 'iiQQII'), b'\xbf\xba\xfe\xca': ('<', 'iiQQII')}
# Thin magic -> (header size, segment command, offsets of vmsize and filesize, field format)
THIN = {b'\xcf\xfa\xed\xfe': (32, 0x19, 32, 48, 'Q'), b'\xce\xfa\xed\xfe': (28, 0x1, 28, 36, 'I')}
THIN.update({magic[::-1]: layout for magic, layout in tuple(THIN.items())})
LC_CODE_SIGNATURE = 0x1D


def is_macho(path):
    with path.open('rb') as stream:
        magic = stream.read(4)
    return magic in THIN or magic in FAT_MAGICS


def unsigned_slice(data):
    try:
        return _unsigned_slice(data)
    except struct.error:
        return data


def _unsigned_slice(data):
    """A thin Mach-O through its referenced content, with signature fields zeroed.
    Only zero padding between the referenced content and signature is omitted."""
    layout = THIN.get(data[:4])
    if layout is None:
        return data
    _, _, vmsize, filesize, field = layout
    order = '<' if data[:1] in (b'\xcf', b'\xce') else '>'
    width = struct.calcsize(field)
    scanned = _scan_commands(data, order, layout)
    if scanned is None:
        return data
    signature, linkedit, content_end = scanned
    if signature is None:
        return data
    end, signature_size = struct.unpack_from(order + 'II', data, signature + 8)
    if end + signature_size != len(data) or content_end > end or any(data[content_end:end]):
        return data
    out = bytearray(data)
    out[signature + 8:signature + 16] = bytes(8)
    if linkedit is not None:
        out[linkedit + vmsize:linkedit + vmsize + width] = bytes(width)
        out[linkedit + filesize:linkedit + filesize + width] = bytes(width)
    return bytes(out[:content_end])


def _scan_commands(data, order, layout):
    """Walk the load commands: (signature offset, __LINKEDIT offset, end of referenced content).
    None when the command table is malformed."""
    header, segment = layout[0], layout[1]
    ncmds = struct.unpack_from(order + 'I', data, 16)[0]
    offset, signature, linkedit = header, None, None
    content_end = header + struct.unpack_from(order + 'I', data, 20)[0]
    commands_end = content_end
    if len(data) < header or commands_end > len(data) or ncmds > (commands_end - header) // 8:
        return None
    for _ in range(ncmds):
        cmd, size = struct.unpack_from(order + 'II', data, offset)
        if not _command_fits(cmd, size, offset, commands_end, layout):
            return None
        command = data[offset:offset + size]
        if cmd == LC_CODE_SIGNATURE:
            signature = offset
        elif cmd == segment and _is_linkedit(command):
            linkedit = offset
        content_end = max(content_end, _command_end(cmd, command, order, layout))
        offset += size
    if offset != commands_end:
        return None
    return signature, linkedit, content_end


def _command_fits(cmd, size, offset, commands_end, layout):
    header, segment = layout[0], layout[1]
    if size < 8 or offset + size > commands_end:
        return False
    if cmd == LC_CODE_SIGNATURE and size < 16:
        return False
    return not (cmd == segment and size < (72 if header == 32 else 56))


def _is_linkedit(command):
    return command[8:24].rstrip(b'\0') == b'__LINKEDIT'


# Load commands holding one (file offset, size) uint32 pair at byte 8.
OFFSET_SIZE_COMMANDS = (0x3, 0x1e, 0x26, 0x29, 0x2b, 0x2e, 0x80000033, 0x80000034, 0x36, 0x37, 0x38)


def _command_end(cmd, command, order, layout):
    """The end of the file content a load command references; 0 when it references none."""
    header, segment = layout[0], layout[1]
    if cmd == segment:
        return _segment_end(command, order, layout)
    if cmd == 0x2:  # LC_SYMTAB: symbols and string table.
        symoff, count, stroff, strsize = struct.unpack_from(order + 'IIII', command, 8)
        return max(symoff + count * (16 if header == 32 else 12), stroff + strsize)
    if cmd in (0x22, 0x80000022):  # LC_DYLD_INFO[_ONLY].
        pairs = struct.unpack_from(order + '10I', command, 8)
        return max(start + length for start, length in zip(pairs[::2], pairs[1::2]))
    if cmd in OFFSET_SIZE_COMMANDS:
        start, length = struct.unpack_from(order + 'II', command, 8)
        return start + length
    if cmd == 0x31:  # LC_NOTE stores its file offset and size as uint64.
        start, length = struct.unpack_from(order + 'QQ', command, 24)
        return start + length
    if cmd == 0x16:  # LC_TWOLEVEL_HINTS.
        start, count = struct.unpack_from(order + 'II', command, 8)
        return start + count * 4
    if cmd == 0xb:  # LC_DYSYMTAB's six on-disk tables.
        return _dysymtab_end(command, order, header)
    return 0


def _segment_end(command, order, layout):
    """__LINKEDIT holds the signature, so only the other segments mark referenced content."""
    header, _, _, filesize, field = layout
    if _is_linkedit(command):
        return 0
    fileoff = struct.unpack_from(order + field, command, (40 if header == 32 else 32))[0]
    length = struct.unpack_from(order + field, command, filesize)[0]
    return fileoff + length


def _dysymtab_end(command, order, header):
    tables = struct.unpack_from(order + '12I', command, 32)
    # https://github.com/apple-oss-distributions/cctools/blob/main/include/mach-o/loader.h
    module_size = struct.calcsize(order + ('12IQ' if header == 32 else '13I'))
    return max(tables[index * 2] + tables[index * 2 + 1] * record_size
               for index, record_size in enumerate((8, module_size, 4, 4, 8, 8)))


def unsigned_slices(path):
    data = path.read_bytes()
    layout = FAT_MAGICS.get(data[:4])
    if layout is None:
        return [unsigned_slice(data)]
    if len(data) < 8:
        return [data]
    order, record = layout
    record_size = struct.calcsize(order + record)
    count = struct.unpack_from(order + 'I', data, 4)[0]
    slices = [(data[:4], count)]
    ranges = []
    header_end = 8 + record_size * count
    if header_end > len(data):
        return [data]
    for index in range(count):
        # Offsets and sizes move when slices are re-signed; architecture and alignment do not.
        values = struct.unpack_from(order + record, data, 8 + record_size * index)
        cputype, subtype, offset, size, align = values[:5]
        reserved = values[5:]
        if offset < header_end or offset + size > len(data):
            return [data]
        ranges.append((offset, offset + size))
        slices.append((cputype, subtype, align, reserved, unsigned_slice(data[offset:offset + size])))
    cursor = header_end
    for start, end in sorted(ranges):
        # Re-signing can move aligned slices, but cannot add nonzero gap content.
        if start < cursor or any(data[cursor:start]):
            return [data]
        cursor = end
    slices.append(data[cursor:])
    return slices


def main(upstream, stamped):
    left, right = files(upstream), files(stamped)
    # Only the icon the stamp replaced may differ; any other .icns must match upstream.
    icon_file = plistlib.loads((upstream / 'Contents/Info.plist').read_bytes()).get('CFBundleIconFile', '')
    stamped_icon = f"Contents/Resources/{icon_file.removesuffix('.icns')}.icns" if icon_file else None
    problems = [problem for relative in sorted(set(left) | set(right))
                if (problem := _difference(relative, left, right, stamped_icon))]
    print(f'compared {len(left)} upstream files with {len(right)} stamped files')
    for problem in problems:
        print(problem)
    return 1 if problems else 0


def _difference(relative, left, right, stamped_icon):
    """Why one bundle path is not an allowed stamp difference, or None when it is."""
    if relative == 'Contents/embedded.provisionprofile' and relative not in right:
        return None
    if relative not in left or relative not in right:
        return f'only in {"upstream" if relative in left else "stamped"}: {relative}'
    a, b = left[relative], right[relative]
    if relative == 'Contents/Info.plist':
        return _plist_difference(a, b)
    if relative == 'Contents/Resources/app-update.yml':
        return _feed_difference(a, b)
    if relative == stamped_icon or digest(a) == digest(b):
        return None
    if is_macho(a) and is_macho(b) and unsigned_slices(a) == unsigned_slices(b):
        return None
    return f'content differs: {relative}'


def _plist_difference(a, b):
    pa, pb = plistlib.loads(a.read_bytes()), plistlib.loads(b.read_bytes())
    changed = {k for k in set(pa) | set(pb) if pa.get(k) != pb.get(k)}
    if changed - STAMPED_PLIST_KEYS:
        return f'Info.plist keys changed: {sorted(changed - STAMPED_PLIST_KEYS)}'
    return None


def _without_feed_owner(text):
    return [line for line in text.splitlines() if not line.startswith(('owner:', 'repo:'))]


def _feed_difference(a, b):
    if _without_feed_owner(a.read_text()) != _without_feed_owner(b.read_text()):
        return 'app-update.yml changed beyond owner and repo'
    return None


if __name__ == '__main__':
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
