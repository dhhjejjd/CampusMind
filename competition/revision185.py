"""Offline counterexample for a proposed rehearsal feature. Synthetic groups only.
This never imports user information or issues, moves or invalidates a ticket.
"""
from itertools import product
from collections import Counter

# 1 means original session only, 2 later only, 3 either, 0 no eligible alternative.
# An alternative must have a free instructor, a reserved room, verified routes
# and explicit consent from both members. Unknown is not consent.
def propose(availability, seats, extra):
    if min(seats, extra) < 0 or any(m not in (0,1,2,3) for m in availability):
        raise ValueError("invalid domain")
    only_first = availability.count(1)
    only_last = availability.count(2)
    if 0 in availability or only_first > seats or only_last > extra or len(availability)>seats+extra:
        return None
    # With just two slots, fill first-only commitments before the flexible ones.
    keep_both = min(seats-only_first,availability.count(3))
    assignment=[]
    for m in availability:
        shift = m==2 or (m==3 and keep_both==0)
        if m==3 and not shift:
            keep_both-=1
        assignment.append(2 if shift else 1)
    return tuple(assignment)


def verify():
    checked=0
    for size in range(1,6):
        for a in product(range(4),repeat=size):
            feasible=[p for p in product((1,2),repeat=size) if all(m & t for m,t in zip(a,p))]
            for cap in range(6):
                for extra in range(3):
                    chosen=propose(a,cap,extra)
                    best=min((p.count(2) for p in feasible if p.count(1)<=cap and p.count(2)<=extra),default=None)
                    if chosen is not None:
                        assert chosen in feasible and chosen.count(1)<=cap and chosen.count(2)<=extra
                    assert best==(chosen.count(2) if chosen is not None else None)
                    checked+=1
    return checked


if __name__=='__main__':
    # Seven indivisible pairs. Six workstations remain, one additional slot.
    pairs=(3,1,1,1,1,1,1)
    assert propose(pairs,6,0) is None
    assert propose((1,)*7,6,1) is None
    assert propose(pairs,6,1)==(2,1,1,1,1,1,1)
    print("PASS",verify(),"small cases vs enumeration")
    tally=Counter()
    for a in product((1,3), repeat=7):
        plan=propose(a,6,1)
        tally['neither' if plan is None else 'both' if a[-1]==3 else 'planner_only']+=1
    print("Seven pairs, one later slot, compare only moving the last registered pair:",dict(tally))
