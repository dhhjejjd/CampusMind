package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import campus.service.WishSplit.Plan;
import org.junit.jupiter.api.Test;

import static campus.service.WishSplit.solve;
import static org.junit.jupiter.api.Assertions.*;

class WishSplitTest {
    @Test void flexibleVotersCannotCountTowardBothQuorums() {
        assertEquals(new Plan(5, 4, 4, 1, 0, 0, 0, "quorum"), solve(1, 1, 3, 3, 5, true));
        assertEquals(new Plan(5, 1, 4, 2, 0, 0, 0, "quorum"), solve(1, 4, 0, 2, 4, true));
        assertEquals(new Plan(5, 5, 5, 1, 0, 0, 0, "no_gain"), solve(0, 0, 5, 2, 5, true));
        assertEquals(new Plan(5, 4, 4, 1, 0, 0, 0, "overlap"), solve(0, 0, 5, 2, 4, false));
    }

    @Test void coverageBeforeBalanceThenPreferA() {
        assertEquals(new Plan(9, 3, 7, 2, 3, 6, 2, "split"), solve(2, 6, 1, 2, 7, true));
        assertEquals(new Plan(9, 6, 7, 2, 5, 4, 2, "split"), solve(2, 3, 4, 2, 7, true));
        int max = Integer.MAX_VALUE;
        assertEquals(new Plan(max, max - 1, max - 1, 1, max / 2 + 1, max / 2, 1, "split"),
                solve(1, 1, max - 2, 1, max, true));
    }

    @Test void invalidInputsAreRejected() {
        assertThrows(IllegalArgumentException.class, () -> solve(-1, 0, 0, 1, 1, true));
        assertThrows(IllegalArgumentException.class, () -> solve(0, 0, 0, 0, 1, true));
        assertThrows(IllegalArgumentException.class, () -> solve(0, 0, 0, 2, 1, true));
        assertThrows(ArithmeticException.class, () -> solve(Integer.MAX_VALUE, 1, 0, 1, 1, true));
    }

    @Test void compareAllSmallAssignments() {
        int checked = 0;
        for (int onlyA = 0; onlyA <= 5; onlyA++)
            for (int onlyB = 0; onlyB <= 5; onlyB++)
                for (int both = 0; both <= 5; both++)
                    for (int capacity = 1; capacity <= 6; capacity++)
                        for (int min = 1; min <= capacity; min++)
                            for (boolean separate : new boolean[]{false, true}) {
                                Plan expected = enumerate(onlyA, onlyB, both, min, capacity, separate);
                                assertEquals(expected, solve(onlyA, onlyB, both, min, capacity, separate),
                                        "onlyA=%d onlyB=%d both=%d min=%d capacity=%d separate=%b"
                                                .formatted(onlyA, onlyB, both, min, capacity, separate));
                                checked++;
                            }
        assertEquals(9_072, checked);
    }

    // Try every admitted count in each exclusive group and every disjoint allocation
    // of the flexible group, including leaving some voters unseated.
    private static Plan enumerate(int onlyA, int onlyB, int both, int min, int capacity, boolean separate) {
        int singleA = 0, singleB = 0, bestA = 0, bestB = 0;
        for (int i = 0; i <= onlyA; i++)
            for (int j = 0; j <= onlyB; j++)
                for (int x = 0; x <= both; x++)
                    for (int y = 0; y <= both - x; y++) {
                        int a = i + x, b = j + y;
                        if (a > capacity || b > capacity) continue;
                        if (b == 0) singleA = Math.max(singleA, a);
                        if (a == 0) singleB = Math.max(singleB, b);
                        if (a < min || b < min) continue;
                        int total = a + b, bestTotal = bestA + bestB;
                        int gap = Math.abs(a - b), bestGap = Math.abs(bestA - bestB);
                        if (total > bestTotal || (total == bestTotal &&
                                (gap < bestGap || (gap == bestGap && a > bestA)))) {
                            bestA = a;
                            bestB = b;
                        }
                    }
        int unique = onlyA + onlyB + both;
        int preferred = singleB > singleA ? 2 : 1;
        int gain = bestA + bestB - Math.max(singleA, singleB);
        if (!separate) return new Plan(unique, singleA, singleB, preferred, 0, 0, 0, "overlap");
        if (bestA == 0) return new Plan(unique, singleA, singleB, preferred, 0, 0, 0, "quorum");
        if (gain <= 0) return new Plan(unique, singleA, singleB, preferred, 0, 0, 0, "no_gain");
        return new Plan(unique, singleA, singleB, preferred, bestA, bestB, gain, "split");
    }
}
