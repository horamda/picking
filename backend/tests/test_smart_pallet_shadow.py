import unittest
from backend.services.smart_pallet_shadow import Layer, optimize, valid

class SmartPalletTest(unittest.TestCase):
    def test_compatible(self):
        a = Layer("a","glass",200,20000,30000,True,("pet",),True)
        b = Layer("b","pet",200,10000,0,False,())
        self.assertEqual(optimize([b,a],400,30000),[[a,b]])
    def test_incompatible(self):
        a = Layer("a","glass",200,20000,30000,True,(),True)
        b = Layer("b","pet",200,10000,0,False,())
        self.assertEqual(len(optimize([a,b],400,30000)),2)
    def test_compression(self):
        a = Layer("a","glass",200,20000,9999,True,("pet",),True)
        b = Layer("b","pet",200,10000,0,False,())
        self.assertFalse(valid([a,b],400,30000))
        self.assertEqual(len(optimize([a,b],400,30000)),2)
    def test_duplicate(self):
        a = Layer("a","glass",200,20000,0,True,())
        with self.assertRaises(ValueError):
            optimize([a,a],400,40000)
    def test_oversize(self):
        a = Layer("a","glass",200,20000,0,True,())
        with self.assertRaises(ValueError):
            optimize([a],199,40000)

if __name__ == "__main__":
    unittest.main()
