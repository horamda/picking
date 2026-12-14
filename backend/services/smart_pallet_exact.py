"""Small-instance exact benchmark; not a production planner."""
from functools import lru_cache
from math import ceil
from .smart_pallet_shadow import optimize, valid

def benchmark(layers, height_mm, weight_g, max_layers=12):
    layers = tuple(layers)
    heuristic = optimize(layers, height_mm, weight_g)
    n = len(layers)
    lower = max(ceil(sum(x.height_mm for x in layers)/height_mm),
                ceil(sum(x.weight_g for x in layers)/weight_g),
                sum(x.must_be_bottom for x in layers))
    result = dict(heuristic_count=len(heuristic), lower_bound=lower,
                  best_count=len(heuristic), optimal=len(heuristic)==lower,
                  stacks=heuristic)
    if result["optimal"] or n > min(max_layers, 12):
        return result
    # For a given subset and top layer, future feasibility depends only on
    # remaining compression allowance, total height/weight and top compatibility.
    states = {}
    feasible = {}
    for i,x in enumerate(layers):
        states[(1<<i,i)] = (x.max_above_g,(i,))
    for mask in range(1,1<<n):
        for top in range(n):
            state = states.get((mask,top))
            if state is None:
                continue
            allowance, order = state
            feasible.setdefault(mask,order)
            for j,x in enumerate(layers):
                if mask & (1<<j) or x.weight_g > allowance:
                    continue
                candidate = order+(j,)
                if not valid([layers[k] for k in candidate],height_mm,weight_g):
                    continue
                remaining = min(allowance-x.weight_g,x.max_above_g)
                key = (mask|(1<<j),j)
                if key not in states or remaining > states[key][0]:
                    states[key] = (remaining,candidate)
    @lru_cache(None)
    def partition(mask):
        if not mask:
            return ()
        anchor = mask & -mask
        subset = mask
        best = None
        while subset:
            if subset & anchor and subset in feasible:
                candidate = (feasible[subset],)+partition(mask^subset)
                if best is None or len(candidate)<len(best):
                    best = candidate
            subset = (subset-1)&mask
        return best
    stacks = [[layers[i] for i in order] for order in partition((1<<n)-1)]
    result.update(best_count=len(stacks),optimal=True,stacks=stacks)
    return result
