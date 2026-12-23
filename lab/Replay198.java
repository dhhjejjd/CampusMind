package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.security.MessageDigest;
import java.util.*;

/** Synthetic, offline replay. Inputs are chronological eligibility masks, never student IDs. */
public final class Replay198 {
    private static final long SEED = 20261215198L;
    private static final int SIZE = 1024, WARMUP = 40, BATCHES = 101;
    private static final int A = 1, B = 2, SHORT = 4;
    private static final String[] METHODS = {"fcfs", "wish_split", "mix"};
    private static volatile long sink;

    // One mask per distinct, uncommitted request. A short slot requires an affirmative B vote
    // and explicit separate consent. Closed venues and already-reserved seats provide no capacity.
    record Input(int[] order, int min, int cap, boolean aOpen, boolean bOpen,
                 boolean overlap, int offered, int reserved) {
        Input {
            if (min < 1 || cap < min || offered > 3 || reserved < 0 || reserved > offered)
                throw new IllegalArgumentException();
            for (int mask : order)
                if (mask < 1 || mask > 7 || (mask & SHORT) != 0 && (mask & B) == 0)
                    throw new IllegalArgumentException();
        }
        int a() { return aOpen ? cap : 0; }
        int b() { return bOpen ? cap : 0; }
        int peer() { return offered - reserved; }
    }

    record Seats(int a, int b, int peer) {
        int total() { return a + b + peer; }
        int minutes() { return (a > 0 ? 60 : 0) + (b > 0 ? 60 : 0) + (peer > 0 ? 15 : 0); }
        int[] vector() { return new int[]{a,b,peer,total()}; }
    }

    private static Seats fcfs(Input in) {
        int capA = in.a(), capB = in.b();
        while (true) {
            int a = 0, b = 0, peer = 0;
            for (int mask : in.order) {
                if ((mask & A) != 0 && a < capA && (!in.overlap || b == 0)) a++;
                else if ((mask & B) != 0 && b < capB && (!in.overlap || a == 0)) b++;
                else if ((mask & SHORT) != 0 && peer < in.peer()) peer++;
            }
            boolean failA = a > 0 && a < in.min, failB = b > 0 && b < in.min;
            if (!failA && !failB) return new Seats(a, b, peer);
            if (failA) capA = 0;
            if (failB) capB = 0;
        }
    }

    private static Seats original(Input in) {
        int[] votes = new int[4];
        int open = (in.aOpen ? A : 0) | (in.bOpen ? B : 0);
        for (int mask : in.order) votes[mask & open]++;
        var plan = WishSplit.solve(votes[A], votes[B], votes[A|B], in.min, in.cap, !in.overlap);
        if (plan.reason().equals("split")) return new Seats(plan.acrossA(), plan.acrossB(), 0);
        if (Math.max(plan.singleA(), plan.singleB()) < in.min) return new Seats(0, 0, 0);
        return plan.preferred() == 1 ? new Seats(plan.singleA(), 0, 0) : new Seats(0, plan.singleB(), 0);
    }

    private static Seats mixed(Input in) {
        return mixed(in, A|B|SHORT);
    }

    private static Seats mixed(Input in, int resources) {
        int[] counts = new int[8];
        for (int mask : in.order) counts[mask]++;
        var plan = MixPlanner.solve(counts, in.min, (resources & A) == 0 ? 0 : in.a(),
                (resources & B) == 0 ? 0 : in.b(), (resources & SHORT) == 0 ? 0 : in.peer(), in.overlap);
        return new Seats(plan.a(), plan.b(), plan.peer());
    }

    private static Seats budgeted(Input in, int minutes) {
        // Any feasible solution has a subset consisting of exactly the resources it uses.
        // On that subset the solver can cover at least as many for at most the same cost.
        Seats best = new Seats(0,0,0);
        for (int subset = 0; subset < 8; subset++) {
            Seats candidate = mixed(in, subset);
            if (candidate.minutes() > minutes) continue;
            if (candidate.total() > best.total() ||
                (candidate.total() == best.total() && candidate.minutes() < best.minutes()))
                best = candidate;
        }
        return best;
    }

    private static Seats run(int method, Input in) {
        return switch (method) {
            case 0 -> fcfs(in);
            case 1 -> original(in);
            case 2 -> mixed(in);
            default -> throw new IllegalArgumentException();
        };
    }

    // Independent enumeration: skip a learner, or assign them to exactly one allowed place.
    // Record every feasible headcount triple, not just the maximum.
    private static void enumerate(Input x, int i, int a, int b, int peer, Set<Seats> feasible) {
        if (i == x.order.length) {
            if ((a == 0 || a >= x.min) && (b == 0 || b >= x.min)) feasible.add(new Seats(a,b,peer));
            return;
        }
        int mask = x.order[i];
        enumerate(x,i+1,a,b,peer,feasible);
        if ((mask & A) != 0 && a < x.a() && (!x.overlap || b == 0)) enumerate(x,i+1,a+1,b,peer,feasible);
        if ((mask & B) != 0 && b < x.b() && (!x.overlap || a == 0)) enumerate(x,i+1,a,b+1,peer,feasible);
        if ((mask & SHORT) != 0 && peer < x.peer()) enumerate(x,i+1,a,b,peer+1,feasible);
    }

    private static void check(boolean ok) {
        if (!ok) throw new AssertionError("invalid replay result");
    }

    private static Seats[] verified(Input in) {
        Set<Seats> feasible = new HashSet<>();
        enumerate(in,0,0,0,0,feasible);
        Seats original = original(in);
        int limit = original.minutes();
        Seats capped = budgeted(in, limit);
        Seats[] plans = {fcfs(in), original, mixed(in), capped};
        for (Seats s : plans) check(feasible.contains(s));
        check(capped.minutes() <= limit && capped.total() >= original.total());
        for (Seats s : feasible) {
            check(plans[2].total() >= s.total());
            if (s.peer == 0) check(plans[1].total() >= s.total());
            if (s.minutes() <= limit) {
                check(capped.total() >= s.total());
                if (s.total() == capped.total()) check(capped.minutes() <= s.minutes());
            }
        }
        return plans;
    }

    private static void example(String name, Input in, int expected) {
        Seats[] plans = verified(in);
        check(plans[2].total() == expected);
        System.out.printf("case %s %s %s %s%n", name,
            Arrays.toString(new int[]{in.order.length,in.min,in.a(),in.b(),in.overlap?1:0,in.offered,in.reserved}),
            Arrays.toString(in.order),
            Arrays.deepToString(Arrays.stream(plans,0,METHODS.length).map(Seats::vector).toArray(int[][]::new)));
    }

    private static void examples() {
        int[] yes = {1,1,6,6,3,3};
        example("two_rooms", new Input(yes,2,4,true,true,false,0,0), 6);
        example("room_b_lost", new Input(yes,2,4,true,false,false,0,0), 4);
        example("short_offered", new Input(yes,2,4,true,false,false,2,0), 6);
        example("one_declines", new Input(new int[]{1,1,2,6,3,3},2,4,true,false,false,2,0), 5);
        example("one_reserved", new Input(yes,2,4,true,false,false,2,1), 5);
        example("no_free_short_seats", new Input(yes,2,4,true,false,false,2,2), 4);
        example("overlap", new Input(yes,2,4,true,true,true,0,0), 4);
        example("both_rooms_busy", new Input(yes,2,4,false,false,false,2,0), 2);
        Input scarce = new Input(new int[]{3,3,1,1},2,2,true,true,false,0,0);
        check(fcfs(scarce).total() == 2);
        example("flexible_arrive_first", scarce, 4);
        Input tied = new Input(new int[]{2,2,1,1},2,2,true,true,true,0,0);
        check(fcfs(tied).b == 2 && original(tied).a == 2 && mixed(tied).a == 2);
        example("early_b_loses_tie", tied, 2);
    }

    private static Input[] generate() throws Exception {
        Random random = new Random(SEED);
        Input[] data = new Input[SIZE];
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        for (int i = 0; i < SIZE; i++) {
            int[] order = new int[1 + random.nextInt(8)];
            for (int j = 0; j < order.length; j++) {
                int vote = 1 + random.nextInt(3);
                order[j] = (vote & B) != 0 && random.nextBoolean() ? vote | SHORT : vote;
            }
            int cap = 2 + random.nextInt(4), low = 1 + random.nextInt(cap);
            int offered = random.nextInt(4), reserved = random.nextInt(offered + 1);
            Input x = data[i] = new Input(order,low,cap,random.nextInt(5)!=0,random.nextInt(5)!=0,
                    random.nextInt(4)==0,offered,reserved);
            for (int field : new int[]{order.length,low,x.a(),x.b(),x.overlap?1:0,offered,reserved})
                digest.update((byte)field);
            for (int mask : order) digest.update((byte)mask);
        }
        System.out.println("sha256 " + HexFormat.of().formatHex(digest.digest()));
        return data;
    }

    private static void totals(Input[] data) {
        long[][] totals = new long[3][4];
        long[][] budget = new long[3][8];
        int people = 0;
        boolean printed = false;
        for (int i = 0; i < data.length; i++) {
            Input in = data[i];
            people += in.order.length;
            Seats[] plans = verified(in);
            Seats base = plans[1], capped = plans[3];
            long[] stats = budget[base.minutes()/60];
            stats[0]++;
            stats[1] += base.total();
            stats[2] += capped.total();
            stats[3] += capped.minutes();
            stats[4] += capped.peer();
            int comparison = Integer.compare(capped.total(), base.total());
            stats[6 - comparison]++; // Index 5, 6 or 7: win, tie or loss.
            if (comparison > 0 && !printed) {
                printWitness(i+1, in, plans);
                printed = true;
            }
            for (int j = 0; j < METHODS.length; j++) {
                Seats s = plans[j];
                totals[j][0] += s.total();
                totals[j][1] += s.peer;
                totals[j][2] += s.minutes();
                if (s.total() < plans[2].total()) totals[j][3]++;
            }
        }
        if (!printed) {
            Input witness = new Input(new int[]{1,1,6,6,6},2,2,true,true,false,3,0);
            printWitness(0, witness, verified(witness));
        }
        System.out.println("budget " + Arrays.deepToString(budget));
        System.out.println("requests " + people);
        for (int j = 0; j < METHODS.length; j++)
            System.out.println("total " + METHODS[j] + " " + Arrays.toString(totals[j]));
    }

    private static void printWitness(int index, Input in, Seats[] plans) {
        check(plans[3].total() > plans[1].total());
        System.out.println("witness " + Arrays.deepToString(new int[][] {
            {index,in.min,in.a(),in.b(),in.overlap?1:0,in.offered,in.reserved},
            in.order,plans[1].vector(),plans[3].vector(),{plans[1].minutes(),plans[3].minutes()}
        }));
    }

    private static long measure(Input[] data, int method) {
        long checksum = 0;
        long start = System.nanoTime();
        for (Input in : data) {
            Seats result = run(method, in);
            checksum += 31L * result.a + 17L * result.b + result.peer;
        }
        long elapsed = System.nanoTime() - start;
        sink = checksum;
        return elapsed;
    }

    public static void main(String[] args) throws Exception {
        System.out.println("jvm " + System.getProperty("java.vm.name") + " " + System.getProperty("java.runtime.version"));
        System.out.printf("setup %d %d %d %d %d%n", SEED,SIZE,WARMUP,BATCHES,Runtime.getRuntime().availableProcessors());
        examples();
        Input[] data = generate();
        totals(data);
        long[][] samples = new long[METHODS.length][BATCHES];
        for (int batch = 0; batch < WARMUP + BATCHES; batch++)
            for (int offset = 0; offset < METHODS.length; offset++) {
                int method = (batch + offset) % METHODS.length;
                long ns = measure(data,method);
                if (batch >= WARMUP) samples[method][batch-WARMUP] = ns;
            }
        for (int j = 0; j < METHODS.length; j++)
            System.out.println("ns " + METHODS[j] + " " + Arrays.toString(samples[j]));
    }
}
