package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import campus.service.MixPlanner.Plan;
import java.time.Duration;
import java.util.*;
import org.junit.jupiter.api.Test;

import static campus.service.MixPlanner.solve;
import static org.junit.jupiter.api.Assertions.*;

class MixPlannerTest {
    @Test void sixFourSixFive() {
        // Two A-only, two B-only who also accept short help, two who can take either class.
        int[] counts = {0, 2, 0, 2, 0, 0, 2, 0};
        assertEquals(new Plan(3, 3, 0, 6), solve(counts, 3, 4, 4, 0, false));
        assertEquals(new Plan(4, 0, 0, 4), solve(counts, 3, 4, 0, 0, false));
        assertEquals(new Plan(4, 0, 2, 6), solve(counts, 3, 4, 0, 2, false));
        counts[6]--;
        counts[2]++; // Declines online help, keeps the right to attend B.
        assertEquals(new Plan(4, 0, 1, 5), solve(counts, 3, 4, 0, 2, false));
        assertEquals(new Plan(3, 3, 0, 6), solve(counts, 3, 4, 4, 2, false));
    }

    @Test void limitsAndPriorities() {
        // A and short help compete for the same two people. The B group cannot fill either.
        int[] restricted = {99, 0, 6, 0, 0, 2, 0, 0};
        assertEquals(new Plan(2, 3, 0, 5), solve(restricted, 2, 4, 3, 2, false));
        assertEquals(new Plan(0, 3, 2, 5), solve(restricted, 3, 4, 3, 2, false));
        assertEquals(new Plan(0, 3, 2, 5), solve(restricted, 2, 4, 3, 2, true));
        int[] flexible = {0, 0, 0, 0, 0, 0, 0, 7};
        assertEquals(new Plan(4, 3, 0, 7), solve(flexible, 3, 7, 7, 3, false));
        assertEquals(new Plan(4, 0, 3, 7), solve(flexible, 4, 4, 4, 3, false));
        assertEquals(new Plan(0, 0, 3, 3), solve(flexible, 5, 4, 4, 3, true));
        assertEquals(new Plan(0, 0, 0, 0), solve(flexible, 5, 4, 4, 0, false));
    }

    @Test void invalidInputAndLargePopulations() {
        for (int[] bad : new int[][]{null, new int[7], new int[9], {-1,0,0,0,0,0,0,0}, {0,0,0,0,0,0,0,-1}})
            assertThrows(IllegalArgumentException.class, () -> solve(bad, 1, 1, 1, 1, false));
        for (int[] v : new int[][]{{0,1,1,1}, {1,-1,1,1}, {1,1,-1,1}, {1,1,1,-1}, {1,1,1,4}})
            assertThrows(IllegalArgumentException.class, () -> solve(new int[8], v[0], v[1], v[2], v[3], false));

        int max = Integer.MAX_VALUE;
        int[] huge = {max, max, max, max, max, max, max, max};
        int[] flexible = {max, 0, 0, 0, 0, 0, 0, max};
        assertTimeoutPreemptively(Duration.ofSeconds(3), () -> {
            assertEquals(new Plan(max / 2 + 1, max / 2, 0, max), solve(flexible, 1, max, max, 3, false));
            assertEquals(new Plan(max, 0, 0, max), solve(flexible, max, max, max, 3, false));
            assertEquals(new Plan(100, 200, 3, 303), solve(huge, 100, 100, 200, 3, false));
            assertThrows(ArithmeticException.class, () -> solve(huge, 1, max, max, 3, false));
            assertThrows(ArithmeticException.class, () -> solve(huge, 1, max, 0, 1, true));
        });
    }

    // Independent oracle: place each person in one permitted resource or leave them unassigned.
    // For fixed coverage and peer count, maximizing the smaller class is equivalent to balance.
    private static final Comparator<Plan> ORDER = Comparator.comparingInt(Plan::covered)
        .thenComparingInt(p -> -p.peer()).thenComparingInt(p -> Math.min(p.a(), p.b()))
        .thenComparingInt(Plan::a).reversed();

    private static void place(int[] people, int i, int a, int b, int p, Set<Plan> outcomes) {
        if (i == people.length) {
            outcomes.add(new Plan(a, b, p, a + b + p));
            return;
        }
        place(people, i + 1, a, b, p, outcomes);
        if ((people[i] & 1) != 0) place(people, i + 1, a + 1, b, p, outcomes);
        if ((people[i] & 2) != 0) place(people, i + 1, a, b + 1, p, outcomes);
        if ((people[i] & 4) != 0) place(people, i + 1, a, b, p + 1, outcomes);
    }

    @Test void everyMultisetOfSixPeopleAndSmallResources() {
        // C(6+8-1,6) multisets, including zero-mask padding for all smaller eligible cohorts.
        assertEquals(1_716 * 3 * 4 * 4 * 4 * 2, cohorts(new int[6], 0, 0));
    }

    private static int cohorts(int[] people, int index, int firstMask) {
        if (index == people.length) return compare(people);
        int checked = 0;
        for (int mask = firstMask; mask < 8; mask++) {
            people[index] = mask;
            checked += cohorts(people, index + 1, mask);
        }
        return checked;
    }

    private static int compare(int[] people) {
        var outcomes = new TreeSet<>(ORDER);
        place(people, 0, 0, 0, 0, outcomes);
        int[] counts = new int[8];
        for (int person : people) counts[person]++;
        int checked = 0;
        for (int low = 1; low <= 3; low++)
            for (int ca = 0; ca <= 3; ca++)
                for (int cb = 0; cb <= 3; cb++)
                    for (int cp = 0; cp <= 3; cp++)
                        for (boolean overlap : new boolean[]{false, true}) {
                            Plan actual = solve(counts, low, ca, cb, cp, overlap);
                            for (Plan expected : outcomes) {
                                int a = expected.a(), b = expected.b();
                                if (a > ca || b > cb || expected.peer() > cp) continue;
                                if ((a > 0 && a < low) || (b > 0 && b < low)) continue;
                                if (overlap && a > 0 && b > 0) continue;
                                if (!expected.equals(actual))
                                    fail("people=%s low=%d capacities=%d,%d,%d overlap=%s expected=%s actual=%s"
                                        .formatted(Arrays.toString(people), low, ca, cb, cp, overlap, expected, actual));
                                checked++;
                                break;
                            }
                        }
        return checked;
    }
}
