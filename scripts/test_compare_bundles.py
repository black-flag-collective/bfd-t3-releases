import contextlib
import importlib.util
import io
from pathlib import Path
import plistlib
import struct
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('compare_bundles', Path(__file__).with_name('compare-bundles.py'))
compare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare)


def binary(signature_offset=128, payload=b'code\0', signature=b'signature'):
    data = bytearray(signature_offset + len(signature))
    data[:4] = b'\xcf\xfa\xed\xfe'
    struct.pack_into('<II', data, 16, 2, 40)
    struct.pack_into('<IIIIII', data, 32, 2, 24, 0, 0, 80, len(payload))
    struct.pack_into('<IIII', data, 56, 0x1d, 16, signature_offset, len(signature))
    data[80:80 + len(payload)] = payload
    data[signature_offset:] = signature
    return bytes(data)


class SignatureComparisonTests(unittest.TestCase):
    def test_moved_signature_ignores_only_unreferenced_zero_padding(self):
        original = binary()
        moved = binary(144, signature=b'resigned')
        self.assertEqual(compare.unsigned_slice(original), compare.unsigned_slice(moved))
        self.assertNotEqual(compare.unsigned_slice(original), compare.unsigned_slice(binary(144, b'codE\0')))
        self.assertNotEqual(compare.unsigned_slice(original), compare.unsigned_slice(binary(144, b'code')))
        changed_padding = bytearray(moved)
        changed_padding[100] = 1
        self.assertNotEqual(compare.unsigned_slice(original), compare.unsigned_slice(bytes(changed_padding)))


    def test_trailing_bytes_after_signature_are_compared(self):
        original = binary()
        self.assertNotEqual(compare.unsigned_slice(original), compare.unsigned_slice(original + b'changed'))
        self.assertNotEqual(compare.unsigned_slice(original), compare.unsigned_slice(original + bytes(16)))

    def test_dysymtab_module_sizes_and_segment_field_widths(self):
        for header, segment_size, segment_cmd, field, module_size in (
                (32, 72, 0x19, 'Q', 56), (28, 56, 1, 'I', 52)):
            with self.subTest(header=header):
                data = bytearray(336)
                data[:4] = b'\xcf\xfa\xed\xfe' if header == 32 else b'\xce\xfa\xed\xfe'
                struct.pack_into('<II', data, 16, 3, segment_size + 96)
                struct.pack_into('<II16s', data, header, segment_cmd, segment_size, b'__LINKEDIT')
                fileoff = header + (40 if header == 32 else 32)
                struct.pack_into('<' + field, data, fileoff, 224)
                dysymtab = header + segment_size
                struct.pack_into('<II', data, dysymtab, 0xb, 80)
                struct.pack_into('<II', data, dysymtab + 40, 224, 1)
                struct.pack_into('<IIII', data, dysymtab + 80, 0x1d, 16, 320, 16)
                normalized = compare.unsigned_slice(bytes(data))
                self.assertEqual(len(normalized), 224 + module_size)
                self.assertEqual(struct.unpack_from('<' + field, normalized, fileoff)[0], 224)

    def test_big_endian_slices_normalize_signature_changes(self):
        for header, magic in ((28, b'\xfe\xed\xfa\xce'), (32, b'\xfe\xed\xfa\xcf')):
            with self.subTest(header=header):
                data = bytearray(144)
                data[:4] = magic
                struct.pack_into('>II', data, 16, 2, 40)
                struct.pack_into('>IIIIII', data, header, 2, 24, 0, 0, 96, 4)
                struct.pack_into('>IIII', data, header + 24, 0x1d, 16, 128, 16)
                data[96:100] = b'code'
                changed = bytearray(data)
                changed[128:] = b'x' * 16
                self.assertEqual(compare.unsigned_slice(bytes(data)), compare.unsigned_slice(bytes(changed)))
                changed[96] = 1
                self.assertNotEqual(compare.unsigned_slice(bytes(data)), compare.unsigned_slice(bytes(changed)))

    def test_fat_metadata_and_padding_are_not_discarded(self):
        def fat(second_offset=256, first=None):
            first = first or binary()
            second = binary()
            data = bytearray(second_offset + len(second))
            struct.pack_into('>II', data, 0, 0xcafebabe, 2)
            struct.pack_into('>iiIII', data, 8, 7, 3, 64, len(first), 4)
            struct.pack_into('>iiIII', data, 28, 12, 0, second_offset, len(second), 4)
            data[64:64 + len(first)] = first
            data[second_offset:] = second
            return bytes(data)
        def normalized(data):
            with tempfile.TemporaryDirectory() as root:
                path = Path(root) / 'fat'
                path.write_bytes(data)
                return compare.unsigned_slices(path)
        original = fat()
        self.assertEqual(normalized(original), normalized(fat(272, binary(144, signature=b'resigned'))))
        for position in (50, 220, 24):
            changed = bytearray(original)
            changed[position] ^= 1
            self.assertNotEqual(normalized(original), normalized(bytes(changed)))

    def test_fat64_slices_and_reserved_metadata(self):
        for order, magic in (('>', b'\xca\xfe\xba\xbf'), ('<', b'\xbf\xba\xfe\xca')):
            with self.subTest(order=order), tempfile.TemporaryDirectory() as root:
                def normalized(signature, reserved=0):
                    thin = binary(signature=signature)
                    data = bytearray(64 + len(thin))
                    data[:4] = magic
                    struct.pack_into(order + 'IiiQQII', data, 4, 1, 7, 3, 64, len(thin), 4, reserved)
                    data[64:] = thin
                    path = Path(root) / 'fat64'
                    path.write_bytes(data)
                    self.assertTrue(compare.is_macho(path))
                    return compare.unsigned_slices(path)
                self.assertEqual(normalized(b'original'), normalized(b'resigned'))
                self.assertNotEqual(normalized(b'original'), normalized(b'original', 1))

    def test_malformed_magic_prefixed_files_compare_as_raw_bytes(self):
        cases = [b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe']
        invalid_command = bytearray(binary())
        struct.pack_into('<I', invalid_command, 36, 0)
        cases.append(bytes(invalid_command))
        for data in cases:
            with self.subTest(data=data[:4]), tempfile.TemporaryDirectory() as root:
                path = Path(root) / 'malformed'
                path.write_bytes(data)
                self.assertEqual(compare.unsigned_slices(path), [data])

    def test_note_and_symseg_payloads_outside_segments_are_retained(self):
        for cmd, size in ((0x31, 40), (0x3, 16)):
            with self.subTest(command=cmd):
                data = bytearray(272)
                data[:4] = b'\xcf\xfa\xed\xfe'
                struct.pack_into('<II', data, 16, 2, size + 16)
                if cmd == 0x31:
                    struct.pack_into('<II16sQQ', data, 32, cmd, size, b'owner', 200, 4)
                else:
                    struct.pack_into('<IIII', data, 32, cmd, size, 200, 4)
                struct.pack_into('<IIII', data, 32 + size, 0x1d, 16, 256, 16)
                self.assertEqual(len(compare.unsigned_slice(bytes(data))), 204)
                data[200:204] = b'data'
                resigned = bytearray(data)
                resigned[256:] = b'x' * 16
                self.assertEqual(compare.unsigned_slice(bytes(data)), compare.unsigned_slice(bytes(resigned)))
                changed = bytearray(data)
                changed[201] = 1
                self.assertNotEqual(compare.unsigned_slice(bytes(data)), compare.unsigned_slice(bytes(changed)))


    def test_segment_dyld_info_and_hints_each_extend_referenced_content(self):
        # 64-bit header, then __TEXT, LC_DYLD_INFO_ONLY, LC_TWOLEVEL_HINTS and the signature.
        for dyld_start, hints_start, expected in ((100, 100, 200), (200, 100, 208), (200, 208, 216)):
            with self.subTest(expected=expected):
                data = bytearray(240)
                data[:4] = b'\xcf\xfa\xed\xfe'
                struct.pack_into('<II', data, 16, 4, 152)
                struct.pack_into('<II16sQQQQIIII', data, 32, 0x19, 72, b'__TEXT', 0, 0, 0, 200, 0, 0, 0, 0)
                struct.pack_into('<II10I', data, 104, 0x80000022, 48, dyld_start, 8, *([0] * 8))
                struct.pack_into('<IIII', data, 152, 0x16, 16, hints_start, 2)
                struct.pack_into('<IIII', data, 168, 0x1d, 16, 224, 16)
                normalized = compare.unsigned_slice(bytes(data))
                self.assertEqual(len(normalized), expected)
                resigned = bytearray(data)
                resigned[224:] = b'x' * 16
                self.assertEqual(normalized, compare.unsigned_slice(bytes(resigned)))

    def test_unusable_thin_headers_compare_as_raw_bytes(self):
        too_many_commands = bytearray(binary())
        struct.pack_into('<I', too_many_commands, 16, 100)
        short_command_table = bytearray(binary())
        struct.pack_into('<I', short_command_table, 20, 48)
        small_segment = bytearray(64)
        small_segment[:4] = b'\xcf\xfa\xed\xfe'
        struct.pack_into('<IIII', small_segment, 16, 1, 16, 0, 0)
        struct.pack_into('<II', small_segment, 32, 0x19, 16)
        short_signature = bytearray(64)
        short_signature[:4] = b'\xcf\xfa\xed\xfe'
        struct.pack_into('<IIII', short_signature, 16, 1, 8, 0, 0)
        struct.pack_into('<II', short_signature, 32, 0x1d, 8)
        unsigned = bytearray(64)
        unsigned[:4] = b'\xcf\xfa\xed\xfe'
        struct.pack_into('<IIII', unsigned, 16, 1, 16, 0, 0)
        struct.pack_into('<IIII', unsigned, 32, 0x3, 16, 0, 0)
        cases = (b'not a Mach-O', too_many_commands, short_command_table, small_segment, short_signature, unsigned)
        for data in cases:
            with self.subTest(data=bytes(data[:24])):
                self.assertEqual(compare.unsigned_slice(bytes(data)), bytes(data))


class BundleComparisonTests(unittest.TestCase):
    def bundles(self, root, stamped_plist, feed, extra=None):
        upstream, stamped = Path(root) / 'upstream.app', Path(root) / 'stamped.app'
        plist = {'CFBundleIconFile': 'icon', 'CFBundleDisplayName': 'T3 Code', 'CFBundleName': 'T3 Code'}
        upstream_files = {
            'Contents/Info.plist': plistlib.dumps(plist),
            'Contents/Resources/icon.icns': b'upstream icon',
            'Contents/Resources/app-update.yml': b'owner: pingdotgg\nrepo: t3code\nprovider: github\n',
            'Contents/embedded.provisionprofile': b'profile',
            'Contents/_CodeSignature/CodeResources': b'upstream seal',
            'Contents/Resources/app.asar': b'same',
            'Contents/MacOS/T3 Code': binary(),
        }
        stamped_files = dict(upstream_files)
        del stamped_files['Contents/embedded.provisionprofile']
        stamped_files.update({
            'Contents/Info.plist': plistlib.dumps({**plist, **stamped_plist}),
            'Contents/Resources/icon.icns': b'stamped icon',
            'Contents/Resources/app-update.yml': feed,
            'Contents/_CodeSignature/CodeResources': b'stamped seal',
            'Contents/MacOS/T3 Code': binary(144, signature=b'resigned'),
            **(extra or {}),
        })
        for base, contents in ((upstream, upstream_files), (stamped, stamped_files)):
            for relative, data in contents.items():
                (base / relative).parent.mkdir(parents=True, exist_ok=True)
                (base / relative).write_bytes(data)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = compare.main(upstream, stamped)
        return status, output.getvalue().splitlines()

    def test_only_the_stamp_may_differ(self):
        with tempfile.TemporaryDirectory() as root:
            status, lines = self.bundles(root, {'CFBundleDisplayName': 'BFD Agora'},
                                         b'owner: black-flag-collective\nrepo: bfd-t3-releases\nprovider: github\n')
        self.assertEqual(status, 0)
        self.assertEqual(lines, ['compared 6 upstream files with 5 stamped files'])

    def test_every_other_difference_is_reported(self):
        with tempfile.TemporaryDirectory() as root:
            status, lines = self.bundles(
                root, {'CFBundleName': 'BFD Agora'}, b'owner: pingdotgg\nrepo: t3code\nprovider: s3\n',
                {'Contents/Resources/app.asar': b'changed', 'Contents/Resources/extra': b'new'})
        self.assertEqual(status, 1)
        self.assertEqual(lines[1:], [
            "Info.plist keys changed: ['CFBundleName']",
            'app-update.yml changed beyond owner and repo',
            'content differs: Contents/Resources/app.asar',
            'only in stamped: Contents/Resources/extra',
        ])


if __name__ == '__main__':
    unittest.main()
