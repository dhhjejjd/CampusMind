package campus.venue;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import java.util.ArrayList;
import java.util.List;

/** Two hypothetical rounds. Each intact group occupies one workstation. */
public final class RehearsalSolver {
    private RehearsalSolver() {}

    private static final int MAX_SIZE = 6;

    public record Group(int size, boolean fixed) {
        public Group {
            if (size < 1 || size > MAX_SIZE) throw new IllegalArgumentException("每组需有 1 至 6 人");
        }
    }

    public record Plan(boolean feasible, int shortage, int fixedShortage, int extraShortage, List<Integer> moved) {
        public Plan {
            moved = List.copyOf(moved);
        }
    }

    /**
     * Minimize moved groups, then affected people. Keep earlier groups on ties.
     * Indices are zero-based in input order. A proposal grants no permission to move tickets.
     */
    public static Plan solve(List<Group> groups, int desks, int extra) {
        if (desks < 0 || extra < 0) throw new IllegalArgumentException("工位数量不能为负数");
        int[] keep = new int[MAX_SIZE + 1];
        int fixed = 0;
        for (Group group : groups) {
            if (group.fixed()) fixed++;
            else keep[group.size()]++;
        }

        // At least shortage groups must move. These two conditions suffice because
        // every flexible group can use either round and the workstation cost is uniform.
        int shortage = Math.max(0, groups.size() - desks);
        int fixedShortage = Math.max(0, fixed - desks);
        int extraShortage = Math.max(0, shortage - extra);
        if (fixedShortage > 0 || extraShortage > 0)
            return new Plan(false, shortage, fixedShortage, extraShortage, List.of());
        if (shortage == 0) return new Plan(true, 0, 0, 0, List.of());

        // Swapping a moved larger group with a kept smaller group always lowers
        // the number of people affected. Count the smallest sizes in linear time.
        int remaining = shortage;
        for (int size = 1; size <= MAX_SIZE && remaining > 0; size++) {
            int shift = Math.min(keep[size], remaining);
            keep[size] -= shift;
            remaining -= shift;
        }

        List<Integer> moved = new ArrayList<>(shortage);
        int index = 0;
        for (Group group : groups) {
            if (!group.fixed()) {
                if (keep[group.size()] > 0) keep[group.size()]--;
                else moved.add(index);
            }
            index++;
        }
        return new Plan(true, shortage, 0, 0, moved);
    }
}
