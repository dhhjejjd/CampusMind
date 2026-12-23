package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import campus.service.RehearsalSolver.Group;
import campus.service.RehearsalSolver.Plan;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

import static campus.service.RehearsalSolver.solve;
import static org.junit.jupiter.api.Assertions.*;

class RehearsalSolverTest {
    @Test void laterCandidatesMoveOnTiesAndFixedGroupsStay() {
        var pairs = new ArrayList<>(Collections.nCopies(7, new Group(2, false)));
        pairs.set(6, new Group(2, true));
        var original = List.copyOf(pairs);
        assertEquals(new Plan(false, 1, 0, 1, List.of()), solve(pairs, 6, 0));
        assertEquals(new Plan(true, 1, 0, 0, List.of(5)), solve(pairs, 6, 1));
        assertEquals(new Plan(true, 2, 0, 0, List.of(4, 5)), solve(pairs, 5, 4));
        assertEquals(original, pairs);
    }

    @Test void smallestGroupsMoveWithIndicesInOriginalOrder() {
        var groups = List.of(new Group(4, false), new Group(1, true), new Group(3, false),
                             new Group(1, false), new Group(6, false));
        var plan = solve(groups, 3, 5);
        assertEquals(new Plan(true, 2, 0, 0, List.of(2, 3)), plan);
        assertThrows(UnsupportedOperationException.class, () -> plan.moved().clear());
    }

    @Test void shortfallsAreIndependentAndNeverReturnPartialMoves() {
        var groups = List.of(new Group(1, true), new Group(6, true), new Group(2, false));
        assertEquals(new Plan(false, 2, 1, 1, List.of()), solve(groups, 1, 1));
        assertEquals(new Plan(false, 3, 2, 0, List.of()), solve(groups, 0, Integer.MAX_VALUE));
        assertEquals(new Plan(true, 0, 0, 0, List.of()), solve(groups, Integer.MAX_VALUE, 0));
        assertEquals(new Plan(true, 0, 0, 0, List.of()), solve(List.of(), 0, 0));
    }

    @Test void invalidInputIsRejected() {
        assertThrows(IllegalArgumentException.class, () -> solve(List.of(), -1, 0));
        assertThrows(IllegalArgumentException.class, () -> solve(List.of(), 0, -1));
        assertThrows(IllegalArgumentException.class, () -> new Group(0, false));
        assertThrows(IllegalArgumentException.class, () -> new Group(7, true));
    }

    @Test void compareAllSmallAssignments() {
        // Six choices per group: size 1, 2 or 6, each fixed or flexible.
        int checked = 0;
        for (int n = 0, cases = 1; n <= 4; n++, cases *= 6) {
            for (int code = 0; code < cases; code++) {
                List<Group> groups = new ArrayList<>();
                int digits = code;
                for (int i = 0; i < n; i++, digits /= 6) {
                    int size = switch (digits % 3) { case 0 -> 1; case 1 -> 2; default -> 6; };
                    groups.add(new Group(size, digits % 6 >= 3));
                }
                for (int desks = 0; desks <= n; desks++) {
                    for (int extra = 0; extra <= n; extra++) {
                        compare(groups, desks, extra);
                        checked++;
                    }
                }
            }
        }
        assertEquals(36_205, checked);
    }

    private static void compare(List<Group> groups, int desks, int extra) {
        // Independent oracle: enumerate the two-round assignment of each group.
        // Higher bit masks prefer moving later groups at equal cost.
        int best = -1, fewest = Integer.MAX_VALUE, people = Integer.MAX_VALUE;
        for (int mask = 0; mask < (1 << groups.size()); mask++) {
            int count = Integer.bitCount(mask);
            if (groups.size() - count > desks || count > extra) continue;
            int affected = 0;
            boolean valid = true;
            for (int i = 0; i < groups.size(); i++) {
                if ((mask & (1 << i)) == 0) continue;
                if (groups.get(i).fixed()) valid = false;
                affected += groups.get(i).size();
            }
            if (valid && (count < fewest || count == fewest && affected <= people)) {
                best = mask;
                fewest = count;
                people = affected;
            }
        }
        var plan = solve(groups, desks, extra);
        assertEquals(best != -1, plan.feasible());
        List<Integer> expected = new ArrayList<>();
        if (best >= 0) {
            for (int i = 0; i < groups.size(); i++)
                if ((best & (1 << i)) != 0) expected.add(i);
        }
        assertEquals(expected, plan.moved());
    }
}
