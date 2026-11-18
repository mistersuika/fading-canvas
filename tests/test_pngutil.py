import struct
import unittest
import zlib

from fading_canvas.pngutil import encode_png


class PngUtilTests(unittest.TestCase):
    def test_encodes_valid_png(self):
        rgb = bytes([10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120])
        data = encode_png(2, 2, rgb)
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertTrue(data.endswith(b"IEND") or data[-8:-4] == b"IEND")
        # IHDR width/height
        length = struct.unpack(">I", data[8:12])[0]
        self.assertEqual(length, 13)
        self.assertEqual(data[12:16], b"IHDR")
        width, height, bit, color = struct.unpack(">IIBB", data[16:26])
        self.assertEqual((width, height, bit, color), (2, 2, 8, 2))

    def test_compressed_pixels_round_trip(self):
        rgb = bytes([255, 0, 0, 0, 255, 0, 0, 0, 255, 10, 10, 10])
        data = encode_png(2, 2, rgb)
        # Find IDAT and inflate
        pos = 8
        idat = b""
        while pos < len(data):
            length = struct.unpack(">I", data[pos : pos + 4])[0]
            tag = data[pos + 4 : pos + 8]
            chunk = data[pos + 8 : pos + 8 + length]
            pos = pos + 12 + length
            if tag == b"IDAT":
                idat += chunk
        raw = zlib.decompress(idat)
        # filter byte 0 on each row, then RGB
        self.assertEqual(raw[0], 0)
        self.assertEqual(raw[1:7], rgb[0:6])
        self.assertEqual(raw[7], 0)
        self.assertEqual(raw[8:14], rgb[6:12])

    def test_rejects_bad_length(self):
        with self.assertRaises(ValueError):
            encode_png(2, 2, b"short")
        with self.assertRaises(ValueError):
            encode_png(0, 2, b"")


if __name__ == "__main__":
    unittest.main()
