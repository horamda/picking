import itertools
import random
import unittest
from backend.services.smart_pallet_shadow import Layer
from backend.services.smart_pallet_exact import benchmark

def brute(layers, h, w):
    n = len(layers)
    if not n:
        return 0
    def feasible(s):
        return (sum(x.height_mm for x in s)<=h and sum(x.weight_g for x in s)<=w
                and all((i==0 or not x.must_be_bottom)
                        and (i==len(s)-1 or (x.complete and s[i+1].family in x.allowed_above))
                        and sum(y.weight_g for y in s[i+1:])<=x.max_above_g
                        for i,x in enumerate(s)))
    best = n
    for order in itertools.permutations(layers):
        for mask in range(1<<(n-1)):
            if mask.bit_count()+1>=best:
                continue
            stacks = [[]]
            for i,x in enumerate(order):
                stacks[-1].append(x)
                if mask & (1<<i):
                    stacks.append([])
            if all(feasible(s) for s in stacks):
                best = len(stacks)
    return best

class ExactTest(unittest.TestCase):
    def test_random_against_oracle(self):
        rng = random.Random(123)
        for case in range(30):
            layers = [Layer(str(i),rng.choice(("a","b")),rng.randint(1,4),
                            rng.randint(1,4),rng.randint(0,10),
                            rng.choice((True,False)),
                            tuple(f for f in ("a","b") if rng.choice((True,False))),
                            rng.randrange(5)==0) for i in range(5)]
            result = benchmark(layers,8,9)
            self.assertTrue(result["optimal"])
            self.assertEqual(result["best_count"],brute(layers,8,9),case)
    def test_empty(self):
        self.assertEqual(benchmark([],1,1)["best_count"],0)
    def test_integer_precision(self):
        h = 2**54
        layers = [Layer("a","a",h,1,1,True,("a",)),
                  Layer("b","a",1,1,1,True,("a",))]
        self.assertEqual(benchmark(layers,h,10)["lower_bound"],2)
    def test_cutoff(self):
        layers = [Layer(str(i),"a",1,1,0,False,()) for i in range(3)]
        self.assertFalse(benchmark(layers,10,10,max_layers=0)["optimal"])
    def test_invalid_limit(self):
        with self.assertRaises(ValueError):
            benchmark([],1,1,max_layers=-1)

if __name__ == "__main__":
    unittest.main()
