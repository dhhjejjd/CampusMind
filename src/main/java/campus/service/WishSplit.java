package campus.service;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
/** Estimate attendance from disjoint groups of willing voters. Each person gets at most one seat. */
public final class WishSplit {
    private WishSplit() {}

    public record Plan(int unique, int singleA, int singleB, int preferred,
                int acrossA, int acrossB, int gain, String reason) {}

    public static Plan solve(int onlyA, int onlyB, int both, int min, int capacity, boolean separate) {
        if (onlyA < 0 || onlyB < 0 || both < 0 || min < 1 || capacity < min)
            throw new IllegalArgumentException("意愿人数不能为负，每场人数上下限需为正且有序");
        int unique = Math.addExact(Math.addExact(onlyA, onlyB), both);
        int singleA = Math.min(capacity, onlyA + both);
        int singleB = Math.min(capacity, onlyB + both);
        int preferred = singleA >= singleB ? 1 : 2;

        // Counts a,b are attainable iff each fits its single-slot limit and a+b <= unique.
        // Seat slot-specific voters first. If both slots need flexible voters, their
        // combined deficit fits by the sum bound. A lone deficit fits by its slot limit.
        int total = (int) Math.min(unique, (long) singleA + singleB);
        int gain = total - Math.max(singleA, singleB);
        // At maximum coverage, intersect min <= a <= singleA with min <= total-a <= singleB.
        // If the interval is empty, either a slot or the total cannot meet quorum.
        int low = Math.max(min, total - singleB);
        int high = Math.min(singleA, total - min);
        if (!separate || low > high || gain == 0) {
            String reason = !separate ? "overlap" : low > high ? "quorum" : "no_gain";
            return new Plan(unique, singleA, singleB, preferred, 0, 0, 0, reason);
        }

        // The nearest feasible integer to half the total minimizes the gap. Round ties toward A.
        int a = Math.max(low, Math.min(high, total - total / 2));
        return new Plan(unique, singleA, singleB, preferred, a, total - a, gain, "split");
    }
}
