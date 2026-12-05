import binascii
import unittest

from experiments.hook import crc,interpret


class HookTest(unittest.TestCase):
    def test_standard_vector(self):
        self.assertEqual(crc(b"123456789"),0xcbf43926)

    def test_warn_and_unknown(self):
        self.assertTrue(interpret(b"1 10 30 x",binascii.crc32).startswith(b"1 warn"))
        self.assertTrue(interpret(b"1 10 31 x",binascii.crc32).startswith(b"1 unknown"))
        self.assertTrue(interpret(b"1 104 1 x",binascii.crc32).startswith(b"1 unknown"))

    def test_invalid_inputs(self):
        for request in (b"",b"x 1 1 x",b"1 -1 0 x",b"1 9 y x"):
            self.assertEqual(interpret(request,binascii.crc32),b"invalid\n")
