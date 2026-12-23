package campus.service;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
/** Exact headcounts for two classes and one independently staffed short session. */
public final class MixPlanner {
    private MixPlanner() {}

    public record Plan(int a, int b, int peer, int covered) {}

    private static final int A = 1, B = 2, PEER = 4;

    /**
     * Each person belongs to exactly one group, indexed by the union of their allowed choices.
     * Zero capacity disables a resource. Only A and B share the minimum size and overlap rule.
     * No loop depends on the number of people or class seats.
     */
    public static Plan solve(int[] counts, int low, int capA, int capB, int capPeer, boolean overlap) {
        if (counts == null || counts.length != 8 || low < 1 || capA < 0 || capB < 0 || capPeer < 0 || capPeer > 3)
            throw new IllegalArgumentException("需要八组人数、正的成班下限、非负容量，短讲最多三人");

        // Hall's condition, with one vertex per requested seat. All seats of a resource
        // have identical neighbors, so it suffices to check the seven unions of resources.
        long[] neighbors = new long[8];
        for (int group = 0; group < 8; group++) {
            if (counts[group] < 0) throw new IllegalArgumentException("人数不能为负");
            for (int subset = 1; subset < 8; subset++)
                if ((group & subset) != 0) neighbors[subset] += counts[group];
        }

        Plan best = new Plan(0, 0, 0, 0);
        for (int p = 0; p <= capPeer && p <= neighbors[PEER]; p++) {
            // With p fixed, the other six inequalities bound just a, b and a+b.
            long limitA = Math.min(capA, Math.min(neighbors[A], neighbors[A | PEER] - p));
            long limitB = Math.min(capB, Math.min(neighbors[B], neighbors[B | PEER] - p));
            long limitSum = Math.min(neighbors[A | B], neighbors[A | B | PEER] - p);
            for (int open = 0; open <= (A | B); open++) {
                if (overlap && open == (A | B)) continue;
                long minA = (open & A) == 0 ? 0 : low, maxA = (open & A) == 0 ? 0 : limitA;
                long minB = (open & B) == 0 ? 0 : low, maxB = (open & B) == 0 ? 0 : limitB;
                long total = Math.min(limitSum, maxA + maxB);
                if (minA > maxA || minB > maxB || total < minA + minB) continue;

                // For this maximum total, b = total - a. The nearest feasible integer
                // to half the total minimizes the imbalance, rounding ties toward A.
                long left = Math.max(minA, total - maxB);
                long right = Math.min(maxA, total - minB);
                long a = Math.max(left, Math.min(right, (total + 1) / 2));
                Plan candidate = new Plan((int) a, (int) (total - a), p, Math.toIntExact(total + p));
                if (better(candidate, best)) best = candidate;
            }
        }
        return best;
    }

    private static boolean better(Plan next, Plan best) {
        if (next.covered != best.covered) return next.covered > best.covered;
        if (next.peer != best.peer) return next.peer < best.peer;
        int gap = Math.abs(next.a - next.b), oldGap = Math.abs(best.a - best.b);
        return gap != oldGap ? gap < oldGap : next.a > best.a;
    }
}
