package campus.service;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.MixPlanner.Plan;
import campus.service.WishBudget.Voter;
import java.util.*;

/**
 * An owner's what-if only: lose B, keep A if available, allow a separately approved
 * short explanation at B. Confirmed arrangements and their capacity are already
 * removed from the pool. No per-person assignment is sent to the client.
 */
public final class WishChange {
    private WishChange() {}
    private static final int A=1, B=2, P=4;
    private static final int SORT_LIMIT=50_000;

    public record Impact(Plan plan, int minutes, int changed, int moved, int lost, int added) {}
    public record Report(Impact remaining, Impact extended, int budget, int protectedCount,
                  int missingTime, int noShortSeat, int belowMinimum, int full, boolean historyKnown, boolean exact) {}

    // Internal witnesses for verifying individual eligibility. Never serialize a Trial or Option.
    public record Trial(int[] before, Option remaining, Option extended, Report report) {}
    public record Option(int[] seats, Impact impact, long burden, long queue) {
        // All competing witnesses already have maximum coverage within their own budget.
        boolean better(Option other) {
            if(impact.changed!=other.impact.changed)return impact.changed<other.impact.changed;
            if(burden!=other.burden)return burden<other.burden;
            if(queue!=other.queue)return queue<other.queue;
            return impact.minutes<other.impact.minutes;
        }
    }
    private record Row(int index, int mask, long priority, long penalty) {}

    // Fixed headcounts on two resources. Select the oldest feasible set using the two
    // singleton quotas and the total quota, then place the flexible voters in order.
    private static int[] fill(List<Row> rows,int n,int other,int a,int b) {
        int[] seats=new int[n];
        int flex=0,left=a,right=b;
        for(Row row:rows) {
            int mask=row.mask&(A|other);
            if(flex==left+right)break;
            if(mask==A && left>0){seats[row.index]=A;left--;}
            if(mask==other && right>0){seats[row.index]=other;right--;}
            if(mask==(A|other)){seats[row.index]=mask;flex++;}
        }
        if(flex!=left+right)throw new IllegalArgumentException("无法还原该分场人数");
        for(Row row:rows)if(seats[row.index]==(A|other)) {
            seats[row.index]=left>0?A:other;
            if(left>0)left--;
        }
        return seats;
    }

    private static Option evaluate(List<Row> rows,int[] before,int[] seats,Plan plan) {
        int moved=0,lost=0,added=0,rank=0,a=0,p=0;
        long burden=0,queue=0;
        for(Row row:rows) {
            int old=before[row.index],to=seats[row.index];
            if((to&row.mask)!=to)throw new IllegalStateException("未允许的候选时段");
            if(to==A)a++;
            if(to==P)p++;
            if(to!=0)queue+=rank;
            rank++;
            if(old==to)continue;
            if(old==0)added++;
            else {
                burden+=row.penalty;
                if(to==0)lost++;else moved++;
            }
        }
        if(plan.a()!=a||plan.peer()!=p||plan.covered()!=a+p)throw new IllegalStateException("受助人数不匹配");
        return new Option(seats,new Impact(plan,WishBudget.minutes(plan),moved+lost+added,moved,lost,added),burden,queue);
    }

    private static Option fallback(List<Row> rows,int[] before,Plan plan) {
        return evaluate(rows,before,fill(rows,before.length,P,plan.a(),plan.peer()),plan);
    }

    /**
     * For a fixed a,p an optimum can seat the cheapest a eligible A voters not sent
     * online (exchange two voters). Sort by the additional cost over being left out.
     * If t of the first a+t instead go online, choose the cheapest t switches inside
     * that prefix and the cheapest p-t admissions outside it. These choices are
     * independent. If the prefix lacks t dual-eligible people, no allocation can
     * have this t. Conversely, any feasible P list induces a t by scanning until
     * a non-P room seats are filled. Its cheapest A completion is exactly this
     * prefix minus those t people. Thus at least one t works for feasible a,p.
     * Enumerating t=0..p and p=0..3 suffices, including a=0 (choose t=0).
     */
    private static final class Order {
        final List<Row> inRoom,remote,switches;

        Order(List<Row> rows,int[] before) {
            // Stable sorts preserve priority, then the caller's stable row order.
            // A vs waiting: incumbent A (-1,-penalty), B (0,0), newcomer (+1,0).
            inRoom=rows.stream().filter(r->(r.mask&A)!=0).sorted(Comparator
                    .comparingInt((Row r)->before[r.index]==A?-1:before[r.index]==B?0:1)
                    .thenComparingLong(r->before[r.index]==A?-r.penalty:0)).toList();
            // P vs waiting: previous A and B (0,0), newcomer (+1,0).
            remote=rows.stream().filter(r->(r.mask&P)!=0)
                    .sorted(Comparator.comparingInt(r->before[r.index]==0?1:0)).toList();
            // P instead of A: only an incumbent A pays an extra change.
            switches=remote.stream().filter(r->(r.mask&A)!=0).sorted(Comparator
                    .comparingInt((Row r)->before[r.index]==A?1:0)
                    .thenComparingLong(r->before[r.index]==A?r.penalty:0)).toList();
        }

        int[] allocate(int n,int a,int p,int t) {
            if(a+t>inRoom.size()||p>remote.size())return null;
            int[] seats=new int[n];
            for(int i=0;i<a+t;i++)seats[inRoom.get(i).index]=A;
            // Only voters with both A and P can switch, and the two selections
            // are disjoint. An ineligible voter can never count toward t.
            int inside=t,outside=p-t;
            for(Row r:switches) {
                if(inside==0)break;
                if(seats[r.index]==A){seats[r.index]=P;inside--;}
            }
            for(Row r:remote) {
                if(outside==0)break;
                if(seats[r.index]==0){seats[r.index]=P;outside--;}
            }
            return inside==0&&outside==0?seats:null;
        }
    }

    /**
     * Baseline is WishBudget's feasible A/B split on the same proposal, before B is
     * removed. Penalties require a complete, aligned and verified prior-loss vector.
     * No such durable history is inferred from a wait timestamp or a simulation.
     */
    public static Trial solve(List<Voter> voters,Plan baseline,int low,int capacity,boolean first,
                       boolean overlap,int peer,int[] losses,long nanos) {
        return solve(voters,baseline,low,capacity,first,overlap,peer,losses,nanos,System::nanoTime);
    }
    public static Trial solve(List<Voter> voters,Plan baseline,int low,int capacity,boolean first,
                       boolean overlap,int peer,int[] losses,long nanos,java.util.function.LongSupplier clock) {
        long start=clock.getAsLong();
        int n=voters.size(),cap=first?capacity:0;
        if(low<1||capacity<low||capacity>5000||peer<0||peer>3||nanos<0
                ||(losses!=null&&losses.length!=n)||baseline.peer()!=0
                ||baseline.a()<0||baseline.b()<0||baseline.a()>cap||baseline.b()>capacity
                ||baseline.covered()!=baseline.a()+baseline.b()||(overlap&&baseline.a()>0&&baseline.b()>0)
                ||(baseline.a()>0&&baseline.a()<low)||(baseline.b()>0&&baseline.b()<low))
            throw new IllegalArgumentException("请核对分场基准和排期条件");
        List<Row> rows=new ArrayList<>();
        int[] counts=new int[8];
        int interested=0;
        for(int i=0;i<n;i++) {
            if(losses!=null&&losses[i]<0)throw new IllegalArgumentException("缺少让位记录");
            Voter v=voters.get(i);
            if(v.committed())continue;
            rows.add(new Row(i,v.mask(),v.priority(),losses==null?0:2L*losses[i]+1));
            counts[v.mask()]++;
            if(first&&(v.mask()&A)!=0)interested++;
        }
        rows.sort(Comparator.comparingLong(Row::priority));
        int[] before=fill(rows,n,B,baseline.a(),baseline.b());
        Plan room=MixPlanner.solve(counts,low,cap,0,0,false);
        int budget=WishBudget.minutes(room);
        Plan both=MixPlanner.solve(counts,low,cap,0,peer,false);
        // Always retain a feasible, maximum-coverage witness, even on interruption.
        // In this specific comparison A's remaining time cannot be converted to a short session.
        Option remaining=fallback(rows,before,room);
        Option extended=fallback(rows,before,both);
        if(remaining.impact.plan.covered()==both.covered()&&remaining.better(extended))extended=remaining;
        boolean exact=rows.size()<=SORT_LIMIT&&clock.getAsLong()-start<nanos;
        if(exact) {
            Order order=new Order(rows,before);
            search:
            for(int target:new int[]{0,1}) {
                int best=target==0?room.covered():both.covered();
                boolean witnessed=false;
                for(int p=0;p<=Math.min(target==0?0:peer,best);p++) {
                    int a=best-p;
                    if(a>cap||(a>0&&a<low))continue;
                    Plan plan=new Plan(a,0,p,best);
                    if(WishBudget.minutes(plan)>budget+target*15)continue;
                    for(int t=0;t<=p;t++) {
                        if(clock.getAsLong()-start>=nanos){exact=false;break search;}
                        int[] seats=order.allocate(n,a,p,t);
                        if(seats==null)continue;
                        Option next=evaluate(rows,before,seats,plan);
                        witnessed=true;
                        if(target==0&&next.better(remaining))remaining=next;
                        if(best==both.covered()&&next.better(extended))extended=next;
                    }
                }
                // The count-only solver proves that at least one split exists at
                // this coverage. Never certify secondary costs without a witness.
                if(!witnessed){exact=false;break;}
            }
        }
        int unavailable=0,noShortSeat=0,below=0;
        for(Row row:rows) {
            if((row.mask&P)!=0) {
                if(peer==0&&(!first||(row.mask&A)==0||interested<low))noShortSeat++;
            } else if(!first||(row.mask&A)==0)unavailable++;
            else if(interested<low)below++;
        }
        int full=rows.size()-both.covered()-unavailable-noShortSeat-below;
        exact=exact&&clock.getAsLong()-start<nanos;
        var report=new Report(remaining.impact,extended.impact,budget,n-rows.size(),
                unavailable,noShortSeat,below,full,losses!=null,exact);
        return new Trial(before,remaining,extended,report);
    }
}
