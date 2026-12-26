package campus;

import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;


import java.util.*;
import campus.MixPlanner.Plan;

/** Same participants and remaining resources on both sides. No identities or seat assignments leave the solver. */
public final class WishBudget {
    private WishBudget() {}
    private static final int A=1,B=2,SHORT=4;
    public record Voter(int mask, long since, boolean committed) {
        public Voter {
            if(mask<0 || mask>7 || since<0)throw new IllegalArgumentException();
        }
        // Legacy yes ballots predate wait tracking. Tie them first, but never guess their timestamps.
        long priority(){return since==Long.MAX_VALUE?Long.MIN_VALUE:since;}
    }
    public record Result(int limitMinutes,int usedMinutes,Plan plan,int gain,int waiting,
                  long longestWaitSeconds,int protectedCount,String reason) {}
    public record Comparison(Plan baseline,Result equalBudget) {}
    /**
     * Re-price the fallback after removing B, even before a real cancellation.
     * A short talk is an independent resource and is never a free replacement.
     * These figures must stay in the anonymous synthetic rehearsal only.
     */
    public record Outage(Result fixed, Plan expanded, int extraMinutes, int extraCovered,
                  int unmet, int noMatchingTime, int belowQuorum, int seatLimit) {}

    public static Outage outage(List<Voter> all, int low, int cap, boolean a, int peer,
                         long startA, long startB) {
        Result fixed=compare(all,low,cap,a,false,peer,false,startA,startB).equalBudget();
        int[] counts=new int[8];
        int interestedA=0;
        for (Voter v : all) {
            if (v.committed) continue;
            counts[v.mask]++;
            if (a && (v.mask & A)!=0) interestedA++;
        }
        Plan possible=MixPlanner.solve(counts,low,a?cap:0,0,peer,false);
        // Don't recommend a more costly alternative that adds nobody.
        Plan expanded=possible.covered()>fixed.plan.covered()?possible:fixed.plan;
        int extra=expanded.covered()-fixed.plan.covered();
        int unmet=fixed.waiting-extra;
        int noTime=0, quorum=0;
        for (int mask=0;mask<8;mask++) {
            boolean inA=a && (mask & A)!=0;
            boolean online=peer>0 && (mask & SHORT)!=0;
            if (!inA && !online) noTime+=counts[mask];
            else if (inA && interestedA<low && !online) quorum+=counts[mask];
        }
        // With independent A and short slots, all other unmatched voters are
        // capacity-constrained. No individual assignment or identity is exposed.
        return new Outage(fixed,expanded,Math.max(0,minutes(expanded)-fixed.limitMinutes),
                extra,unmet,noTime,quorum,unmet-noTime-quorum);
    }
    private record Choice(Plan plan,long[] selected,long oldestLeft) {}

    public static int minutes(Plan p) {
        return (p.a()>0?60:0)+(p.b()>0?60:0)+(p.peer()>0?15:0);
    }
    private static Plan original(int[] counts,int low,int cap,int open,boolean overlap) {
        int[] group=new int[4];
        for(int i=0;i<8;i++)group[i&open]+=counts[i];
        var old=WishSplit.solve(group[A],group[B],group[A|B],low,cap,!overlap);
        if(old.reason().equals("split"))return new Plan(old.acrossA(),old.acrossB(),0,old.acrossA()+old.acrossB());
        int n=Math.max(old.singleA(),old.singleB());
        if(n<low)return new Plan(0,0,0,0);
        return old.preferred()==1?new Plan(n,0,0,n):new Plan(0,n,0,n);
    }
    private static boolean better(Choice next,Choice best) {
        if(next.plan.covered()!=best.plan.covered())return next.plan.covered()>best.plan.covered();
        if(minutes(next.plan)!=minutes(best.plan))return minutes(next.plan)<minutes(best.plan);
        // Lexicographically serve older requests at equal coverage and teaching cost.
        int order=Arrays.compare(next.selected,best.selected);
        if(order!=0)return order<0;
        if(next.plan.peer()!=best.plan.peer())return next.plan.peer()<best.plan.peer();
        return next.plan.a()>best.plan.a();
    }
    private static Choice select(List<Voter> voters,int resources,int n,int low,int cap,int peer) {
        // The old budget is at most 120 min. All three resources would cost 135,
        // hence each feasible nonempty subset has only one or two resources.
        int x=Integer.lowestOneBit(resources),y=resources^x;
        int minX=x==SHORT?1:low, maxX=x==SHORT?peer:cap;
        int minY=y==0?0:y==SHORT?1:low, maxY=y==0?0:y==SHORT?peer:cap;
        // For exactly n seats, X-only and Y-only need independent quotas.
        // Flexible voters fill any remaining seats. Earliest-first under these
        // disjoint quotas is optimal by exchange, without fixing a premature split.
        int limitX=Math.min(maxX,n-minY),limitY=Math.min(maxY,n-minX);
        int onlyX=0,onlyY=0,used=0;
        long[] selected=new long[n];
        long oldestLeft=Long.MAX_VALUE;
        for(Voter v:voters) {
            int mask=v.mask&resources;
            if(mask==0 || used==n || (mask==x&&onlyX==limitX) || (mask==y&&onlyY==limitY)) {
                oldestLeft=Math.min(oldestLeft,v.priority());
                continue;
            }
            if(mask==x)onlyX++;
            if(mask==y)onlyY++;
            selected[used++]=v.priority();
        }
        if(used!=n)throw new IllegalStateException("人数与可行性核对不一致");
        int left=Math.max(Math.max(minX,onlyX),n-maxY);
        int right=Math.min(Math.min(maxX,n-onlyY),n-minY);
        if(left>right)throw new IllegalStateException("场次下限与可行性核对不一致");
        int seatsX=y==SHORT?right:Math.max(left,Math.min(right,(n+1)/2));
        int seatsY=n-seatsX;
        return new Choice(new Plan(x==A?seatsX:0,x==B?seatsX:y==B?seatsY:0,
                x==SHORT?seatsX:y==SHORT?seatsY:0,n),selected,oldestLeft);
    }
    public static Comparison compare(List<Voter> all,int low,int cap,boolean a,boolean b,int peer,
                              boolean overlap,long firstStart) {
        return compare(all,low,cap,a,b,peer,overlap,firstStart,firstStart);
    }
    public static Comparison compare(List<Voter> all,int low,int cap,boolean a,boolean b,int peer,
                              boolean overlap,long startA,long startB) {
        if(startA<=0||startB<=0||peer<0||peer>3)throw new IllegalArgumentException();
        var voters=all.stream().filter(v->!v.committed).sorted(Comparator.comparingLong(Voter::priority)).toList();
        int[] counts=new int[8];
        for(Voter v:voters)counts[v.mask]++;
        int open=(a?A:0)|(b?B:0);
        Plan old=original(counts,low,cap,open,overlap);
        int limit=minutes(old);
        Choice best=new Choice(new Plan(0,0,0,0),new long[0],voters.isEmpty()?Long.MAX_VALUE:voters.get(0).since);
        for(int subset=1;subset<8;subset++) {
            if((subset&~(open|(peer>0?SHORT:0)))!=0)continue;
            int cost=60*Integer.bitCount(subset&3)+((subset&SHORT)!=0?15:0);
            if(cost>limit)continue;
            var possible=MixPlanner.solve(counts,low,(subset&A)==0?0:cap,(subset&B)==0?0:cap,
                    (subset&SHORT)==0?0:peer,overlap);
            // If a smaller subset attains this coverage, it strictly dominates on cost.
            if(minutes(possible)!=cost)continue;
            Choice next=select(voters,subset,possible.covered(),low,cap,peer);
            if(better(next,best))best=next;
        }
        int gain=best.plan.covered()-old.covered();
        int waiting=voters.size()-best.plan.covered();
        // Measure until the first session actually used by this plan. A short lesson runs at B.
        long start=Math.min(best.plan.a()>0?startA:Long.MAX_VALUE,
                best.plan.b()>0||best.plan.peer()>0?startB:Long.MAX_VALUE);
        long longest=waiting==0?0:start==Long.MAX_VALUE||best.oldestLeft==Long.MIN_VALUE
                ?-1:Math.max(0,start-best.oldestLeft);
        String reason;
        if(voters.isEmpty())reason=all.isEmpty()?"没有有效的肯定投票。":"现有需求已有安排，保留原预约。";
        else if(open==0)reason="两个线下时段均不可用，原方案没有可转用的授课预算。";
        else if(counts[0]==voters.size())reason="候选时间与既有安排冲突，保留原安排。";
        else if(limit==0)reason="可用线下时段未达到开班下限，原方案无授课预算。";
        else if(gain>0)reason="在原授课预算内，已授权的短讲可以增加覆盖。";
        else if(minutes(best.plan)<limit)reason="预计覆盖相同，可以减少授课时间。";
        else if(waiting==0)reason="原方案已覆盖尚无安排的全部意愿。";
        else if(overlap)reason="两场时间重叠，不能同时使用同一场地。";
        else if(peer==0)reason="没有匹配的空闲短讲名额，保留原有时段。";
        else if(limit==60)reason="保留一场线下课后预算不足以加开短讲。";
        else reason="同时满足授课预算、可用时段、授权和容量后，无法再增加覆盖。";
        return new Comparison(old,new Result(limit,minutes(best.plan),best.plan,gain,waiting,longest,
                all.size()-voters.size(),reason));
    }
}
