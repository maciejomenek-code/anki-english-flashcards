import unittest

from scripts.build_deck import _decode_modern_media_manifest


def varint(value):
    out = bytearray()
    while value > 0x7f:
        out.append((value & 0x7f) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def length_delimited(field_number, payload):
    return varint((field_number << 3) | 2) + varint(len(payload)) + payload


def media_entry(name, size=3, sha1=b"0" * 20):
    return (
        length_delimited(1, name.encode("utf-8"))
        + varint((2 << 3) | 0) + varint(size)
        + length_delimited(3, sha1)
    )


class ModernMediaManifestTests(unittest.TestCase):
    def test_decodes_ordered_media_entry_names(self):
        manifest = (
            length_delimited(1, media_entry("windward_leeward.jpeg"))
            + length_delimited(1, media_entry("voice.ogg", size=42))
        )
        self.assertEqual(
            _decode_modern_media_manifest(manifest),
            ["windward_leeward.jpeg", "voice.ogg"],
        )

    def test_empty_manifest(self):
        self.assertEqual(_decode_modern_media_manifest(b""), [])

    def test_rejects_entry_without_name(self):
        with self.assertRaises(ValueError):
            _decode_modern_media_manifest(length_delimited(1, b""))


if __name__ == "__main__":
    unittest.main()
