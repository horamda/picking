"""Experimental read-only layer planner. Not a physical safety certification."""
from collections import Counter
from dataclasses import dataclass

@dataclass(frozen=True)
class Layer:
    id: str
    family: str
    height_mm: int
    weight_g: int
    max_above_g: int
    complete: bool
    allowed_above: tuple
    must_be_bottom: bool = False

def valid(stack, height, weight):
    if sum(x.height_mm for x in stack) > height or sum(x.weight_g for x in stack) > weight:
        return False
    for i, layer in enumerate(stack):
        if layer.must_be_bottom and i:
            return False
        above = stack[i+1:]
        if above and (not layer.complete or above[0].family not in layer.allowed_above):
            return False
        if sum(x.weight_g for x in above) > layer.max_above_g:
            return False
    return True

def optimize(layers, height_mm, weight_g):
    """Pack prevalidated layers, bottom to top; limits exclude empty pallet.
    No inference of geometry, strength or compatibility. Never mutates input.
    """
    layers = tuple(layers)
    if any(type(v) is not int or v <= 0 for v in (height_mm, weight_g)):
        raise ValueError("Invalid limits")
    if any(not isinstance(x, Layer) or not isinstance(x.id, str) or not x.id.strip() for x in layers):
        raise ValueError('Each layer requires a nonempty string ID')
    if len({x.id for x in layers}) != len(layers):
        raise ValueError("Duplicate layer ID")
    for x in layers:
        if (not isinstance(x.family, str) or not x.family.strip() or type(x.complete) is not bool
            or type(x.must_be_bottom) is not bool
            or any(type(v) is not int or v <= 0 for v in (x.height_mm, x.weight_g))
            or type(x.max_above_g) is not int or x.max_above_g < 0
            or not isinstance(x.allowed_above, tuple)
            or any(not isinstance(f, str) or not f.strip() for f in x.allowed_above)
            or not valid([x], height_mm, weight_g)):
            raise ValueError("Invalid or oversized layer: " + x.id)
    keys = (
        lambda x: (not x.must_be_bottom, not x.complete, -x.max_above_g, -x.weight_g, x.id),
        lambda x: (not x.must_be_bottom, not x.complete, -x.height_mm, -x.max_above_g, x.id),
        lambda x: (not x.must_be_bottom, not x.complete, x.family, -x.max_above_g, x.id),
    )
    candidates = []
    for key in keys:
        for best_fit in (False, True):
            stacks = []
            for layer in sorted(layers, key=key):
                options = [i for i,s in enumerate(stacks) if valid(s+[layer], height_mm, weight_g)]
                if options:
                    i = min(options, key=lambda i: height_mm-sum(x.height_mm for x in stacks[i])-layer.height_mm) if best_fit else options[0]
                    stacks[i].append(layer)
                else:
                    stacks.append([layer])
            candidates.append(stacks)
    def score(stacks):
        return (len(stacks), sum(len({x.family for x in s}) for s in stacks),
                tuple(tuple(x.id for x in s) for s in stacks))
    result = min(candidates, key=score)
    if Counter(x.id for s in result for x in s) != Counter(x.id for x in layers) or not all(valid(s,height_mm,weight_g) for s in result):
        raise RuntimeError("Invalid candidate")
    return result
