import unittest
from backend.services.smart_pallet_geometry import Case, Placement, pack_layer, validate

class GeometryTest(unittest.TestCase):
    def test_four_cases(self):
        cases=[Case(str(i),"SKU",600,500) for i in range(4)]
        r=pack_layer(cases,1200,1000)
        self.assertEqual(len(r["placed"]),4)
        self.assertEqual(r["occupied_area_mm2"],1200000)
    def test_rotation(self):
        c=Case("1","SKU",1000,1200,True)
        self.assertEqual(len(pack_layer([c],1200,1000)["placed"]),1)
    def test_no_rotation(self):
        c=Case("1","SKU",1000,1200)
        self.assertEqual(pack_layer([c],1200,1000)["remaining"],[c])
    def test_overlap(self):
        a,b=Case("1","SKU",500,500),Case("2","SKU",500,500)
        with self.assertRaises(ValueError):
            validate([a,b],[Placement(a,0,0,500,500),Placement(b,1,1,500,500)],[],1200,1000)
    def test_conservation(self):
        a=Case("1","SKU",500,500)
        with self.assertRaises(ValueError):
            validate([a],[],[],1200,1000)
    def test_boundary(self):
        a=Case("1","SKU",500,500)
        with self.assertRaises(ValueError):
            validate([a],[Placement(a,701,0,500,500)],[],1200,1000)
    def test_duplicate(self):
        a=Case("1","SKU",500,500)
        with self.assertRaises(ValueError):
            pack_layer([a,a],1200,1000)
    def test_remainder(self):
        cases=[Case(str(i),"SKU",600,500) for i in range(5)]
        r=pack_layer(cases,1200,1000)
        self.assertEqual(len(r["remaining"]),1)
        self.assertTrue(validate(cases,r["placed"],r["remaining"],1200,1000))
