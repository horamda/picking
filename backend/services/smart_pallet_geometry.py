"""Experimental 2D packing of rectangular footprints; no stability certification."""
from dataclasses import dataclass
from collections import Counter

@dataclass(frozen=True)
class Case:
    id: str
    sku: str
    width: int
    depth: int
    rotate: bool = False

@dataclass(frozen=True)
class Placement:
    case: Case
    x: int
    y: int
    width: int
    depth: int

def positive(v):
    return type(v) is int and v > 0

def overlap(a,b):
    return (a.x < b.x+b.width and b.x < a.x+a.width
            and a.y < b.y+b.depth and b.y < a.y+a.depth)

def validate(cases, placed, remaining, width, depth):
    expected = Counter(cases)
    actual = Counter([p.case for p in placed]+list(remaining))
    if expected != actual:
        raise ValueError("Case conservation failure")
    for i,p in enumerate(placed):
        orientations = {(p.case.width,p.case.depth)}
        if p.case.rotate:
            orientations.add((p.case.depth,p.case.width))
        if (type(p.x) is not int or type(p.y) is not int
            or not positive(p.width) or not positive(p.depth)
            or (p.width,p.depth) not in orientations
            or min(p.x,p.y)<0 or p.x+p.width>width or p.y+p.depth>depth
            or any(overlap(p,q) for q in placed[:i])):
            raise ValueError("Invalid placement")
    return True

def pack_layer(cases,width,depth):
    """All dimensions in integer millimetres. Returns placed and unplaced cases."""
    cases = tuple(cases)
    if not positive(width) or not positive(depth):
        raise ValueError("Invalid pallet dimensions")
    if len(cases)>200:
        raise ValueError("Experimental limit: 200 cases per layer")
    if any(not isinstance(c,Case) or not isinstance(c.id,str) or not c.id.strip()
           or not isinstance(c.sku,str) or not c.sku.strip()
           or not positive(c.width) or not positive(c.depth)
           or type(c.rotate) is not bool for c in cases):
        raise ValueError("Invalid case metadata")
    if len({c.id for c in cases})!=len(cases):
        raise ValueError("Duplicate case ID")
    candidates=[]
    for key in (lambda c:(-c.width*c.depth,c.id),
                lambda c:(-max(c.width,c.depth),-min(c.width,c.depth),c.id),
                lambda c:(-c.width,-c.depth,c.id)):
        placed,remaining=[],[]
        for c in sorted(cases,key=key):
            options=[]
            xs={0}|{p.x+p.width for p in placed}
            ys={0}|{p.y+p.depth for p in placed}
            orientations={(c.width,c.depth)}
            if c.rotate:
                orientations.add((c.depth,c.width))
            for x in sorted(xs):
                for y in sorted(ys):
                    for w,d in sorted(orientations):
                        if x+w>width or y+d>depth:
                            continue
                        p=Placement(c,x,y,w,d)
                        if not any(overlap(p,q) for q in placed):
                            options.append(p)
            if options:
                placed.append(min(options,key=lambda p:(p.y,p.x,p.y+p.depth,p.x+p.width)))
            else:
                remaining.append(c)
        validate(cases,placed,remaining,width,depth)
        candidates.append((placed,remaining))
    placed,remaining=min(candidates,key=lambda pair:(-sum(p.width*p.depth for p in pair[0]),len(pair[1])))
    return {"placed":placed,"remaining":remaining,
            "occupied_area_mm2":sum(p.width*p.depth for p in placed),
            "total_area_mm2":width*depth}
