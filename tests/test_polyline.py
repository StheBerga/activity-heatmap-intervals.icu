import unittest

from src.sync_intervals import encode_polyline, extract_coordinates


class PolylineTests(unittest.TestCase):
    def test_google_reference_example(self):
        coords = [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]
        self.assertEqual(encode_polyline(coords), "_p~iF~ps|U_ulLnnqC_mqNvxq\x60@")

    def test_extract_coordinates_skips_invalid_points(self):
        data = {"latlngs": [[45.0, 9.0], None, ["bad", 9.0], [46.0, 10.0]]}
        self.assertEqual(extract_coordinates(data), [(45.0, 9.0), (46.0, 10.0)])


if __name__ == "__main__":
    unittest.main()
