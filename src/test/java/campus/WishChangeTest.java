package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import campus.service.MixPlanner.Plan;
import campus.service.WishBudget.Voter;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class WishChangeTest {
    private static List<Voter> queue(int... masks) {
        var result=new ArrayList<Voter>();
        for(int m:masks)result.add(new Voter(m,result.size(),false));
        return result;
    }
    private static WishChange.Trial run(List<Voter> voters,int low,int cap,boolean first,boolean overlap,
                                        int peer,int[] history,long nanos) {
        Plan baseline=WishBudget.compare(voters,low,cap,first,true,peer,overlap,12345,15678).baseline();
        return WishChange.solve(voters,baseline,low,cap,first,overlap,peer,history,nanos);
    }

    @Test void remainingRoomCannotBeReplacedByUnapprovedShortSession() {
        var voters=queue(1,6,6);
        for(long timeout:new long[]{0,Long.MAX_VALUE}) {
            var r=run(voters,1,2,true,false,2,null,timeout).report();
            assertFalse(r.historyKnown());
            assertEquals(60,r.budget());
            assertEquals(0,r.remaining().plan().peer());
            assertEquals(1,r.remaining().plan().covered());
            assertEquals(new Plan(1,0,2,3),r.extended().plan());
            assertEquals(75,r.extended().minutes());
        }
        var none=run(queue(4),1,2,false,false,0,null,Long.MAX_VALUE).report();
        assertEquals(1,none.noShortSeat());
        assertEquals(0,none.missingTime());
        assertEquals(0,none.full());
        var frozen=run(queue(1,2,4),1,2,false,false,2,null,Long.MAX_VALUE).report();
        assertEquals(0,frozen.remaining().plan().covered());
        assertEquals(1,frozen.extended().plan().covered());
    }

    @Test void prefixWithOnlyOneEligibleSwitchAndNoImplicitBToShort() {
        var voters=queue(1,5,1,2);
        for(long time:new long[]{0,Long.MAX_VALUE}) {
            var t=run(voters,1,2,true,false,1,new int[]{0,8,0,0},time);
            assertArrayEquals(new int[]{1,1,0,2},t.before());
            assertArrayEquals(new int[]{1,4,1,0},t.extended().seats());
            assertEquals(1,t.report().extended().moved());
            assertEquals(1,t.report().extended().lost());
            assertEquals(1,t.report().extended().added());
            assertEquals(1,t.report().missingTime());
            assertEquals(time!=0,t.report().exact());
        }
        // With an additional remote-only learner, keeping both A voters is better.
        var next=run(queue(1,5,1,2,4),1,2,true,false,1,null,Long.MAX_VALUE);
        assertArrayEquals(new int[]{1,1,0,0,4},next.extended().seats());
        var none=run(queue(1,1,2,4),1,2,true,false,1,null,Long.MAX_VALUE);
        assertArrayEquals(new int[]{1,1,0,4},none.extended().seats());
        // The a+t prefix is long enough but contains no dual-eligible voter.
        // t=1 is impossible; t=0 should still certify the optimum.
        var single=run(queue(1,1,1,2,4),1,2,true,false,1,null,Long.MAX_VALUE);
        assertTrue(single.report().exact());
        assertArrayEquals(new int[]{1,1,0,0,4},single.extended().seats());
        assertThrows(IllegalArgumentException.class,()->WishChange.solve(queue(2,2),
                new Plan(0,2,0,2),1,1,false,false,2,null,Long.MAX_VALUE));
    }

    @Test void fewerChangesBeforeBurdenAndHistoryOnlyWhenKnown() {
        var voters=queue(5,5,1);
        var low=run(voters,1,2,true,false,1,new int[]{0,5,0},Long.MAX_VALUE);
        var high=run(voters,1,2,true,false,1,new int[]{5,0,0},Long.MAX_VALUE);
        assertArrayEquals(new int[]{1,1,0},low.before());
        assertArrayEquals(new int[]{4,1,1},low.extended().seats());
        assertArrayEquals(new int[]{1,4,1},high.extended().seats());
        assertEquals(1,high.extended().burden());
        assertEquals(2,high.report().extended().changed());
        for(int history:new int[]{0,1}) {
            int[] past=new int[3];
            past[history]=Integer.MAX_VALUE;
            var extreme=run(voters,1,2,true,false,1,past,Long.MAX_VALUE);
            assertEquals(1,extreme.extended().seats()[history]);
            assertEquals(4,extreme.extended().seats()[1-history]);
            assertEquals(1,extreme.extended().burden());
            assertEquals(3,extreme.extended().queue());
        }
        assertThrows(IllegalArgumentException.class,()->run(voters,1,2,true,false,1,new int[]{0},1));
        assertThrows(IllegalArgumentException.class,()->run(voters,1,2,true,false,1,new int[]{1,-1,3},1));
        assertThrows(IllegalArgumentException.class,()->WishChange.solve(queue(4),new Plan(1,0,0,1),
                1,1,true,false,1,null,1));
    }

    @Test void shortagesAndCommittedSeats() {
        var voters=queue(0,1,6,6,2);
        voters.add(new Voter(7,0,true));
        var r=run(voters,2,4,true,false,1,null,Long.MAX_VALUE).report();
        assertEquals(0,r.budget());
        assertEquals(0,r.remaining().minutes());
        assertEquals(15,r.extended().minutes());
        assertEquals(1,r.protectedCount());
        assertEquals(2,r.missingTime());
        assertEquals(1,r.belowMinimum());
        assertEquals(1,r.full());
    }

    // Oracle enumerates each person's choices without consulting Hall bounds, the
    // priority optimizer, or the production scoring helpers. Compare complete tuples.
    private static long[] cost(List<Voter> voters,int[] before,int[] seats,int[] history,int[] rank,
                               int min,int max,boolean first,int peer,int limit) {
        int a=0,p=0,diff=0;
        long burden=0,order=0;
        for(int i=0;i<seats.length;i++) {
            int to=seats[i];
            var v=voters.get(i);
            if(to!=0) {
                if(v.committed()||(v.mask()&to)==0)return null;
                if(to==1)a++;else if(to==4)p++;else return null;
                order+=rank[i];
            }
            if(before[i]!=to) {
                diff++;
                if(before[i]!=0&&history!=null) {
                    long h=history[i];
                    burden+=(h+1)*(h+1)-h*h;
                }
            }
        }
        int minutes=(a>0?60:0)+(p>0?15:0);
        if(minutes>limit||a>max||p>peer||(a>0&&(a<min||!first)))return null;
        return new long[]{-a-p,diff,burden,order,minutes};
    }

    private static int[] ranks(List<Voter> voters) {
        var order=new ArrayList<Integer>();
        for(int i=0;i<voters.size();i++)if(!voters.get(i).committed())order.add(i);
        order.sort(Comparator.comparingLong(i->{
            long t=voters.get(i).since();
            return t==Long.MAX_VALUE?-1:t;
        }));
        int[] rank=new int[voters.size()];
        for(int i=0;i<order.size();i++)rank[order.get(i)]=i;
        return rank;
    }

    // Compare the reconstructed baseline against every eligible allocation with
    // the original seat counts. Older voters are chosen first, then assigned A first.
    private static void baseline(List<Voter> voters,int[] observed,int[] rank,Plan base) {
        int n=voters.size(),best=Integer.MAX_VALUE,actual=-1;
        for(int code=0;code<(int)Math.pow(3,n);code++) {
            int a=0,b=0,score=0,digits=code;
            boolean valid=true,same=true;
            for(int i=0;i<n;i++,digits/=3) {
                int to=digits%3;
                Voter v=voters.get(i);
                if(to!=observed[i])same=false;
                if(to!=0&&(v.committed()||(v.mask()&to)==0)){valid=false;break;}
                if(to==1)a++;
                if(to==2)b++;
                if(!v.committed()){
                    int bit=1<<(n-1-rank[i]);
                    if(to==0)score|=bit<<n;
                    if(to==2)score|=bit;
                }
            }
            if(!valid||a!=base.a()||b!=base.b())continue;
            if(same)actual=score;
            best=Math.min(best,score);
        }
        assertEquals(best,actual);
    }

    @Test void softDeadlineDuringAndAfterSearchDisablesSecondaryClaims() {
        var voters=queue(1,6,6);
        var base=new Plan(1,2,0,3);
        var calls=new java.util.concurrent.atomic.AtomicInteger();
        var exact=WishChange.solve(voters,base,1,2,true,false,2,null,100,calls::incrementAndGet);
        assertTrue(exact.report().exact());
        for(int limit=2;limit<=calls.get();limit++) {
            var clock=new java.util.concurrent.atomic.AtomicInteger();
            final int boundary=limit;
            var fast=WishChange.solve(voters,base,1,2,true,false,2,null,1,
                    ()->clock.incrementAndGet()<boundary?0L:1L);
            assertFalse(fast.report().exact());
            assertEquals(1,fast.remaining().impact().plan().covered());
            assertEquals(3,fast.extended().impact().plan().covered());
        }
    }

    @Test void independentEnumerationForBothBudgetsIncludingForcedTimeout() {
        var random=new Random(259);
        for(int sample=0;sample<2400;sample++) {
            boolean first=random.nextBoolean(),overlap=random.nextBoolean();
            int cap=1+random.nextInt(5),low=1+random.nextInt(cap),peer=random.nextInt(4),n=random.nextInt(8);
            List<Voter> voters=new ArrayList<>();
            int[] history=sample%3==0?null:new int[n];
            int available=0;
            for(int i=0;i<n;i++) {
                int mask=random.nextInt(8);
                boolean locked=random.nextInt(8)==0;
                voters.add(new Voter(mask,random.nextBoolean()?Long.MAX_VALUE:random.nextInt(4),locked));
                if((mask&1)>0&&first&&!locked)available++;
                if(history!=null)history[i]=random.nextInt(12);
            }
            verifyBoth(voters,low,cap,first,overlap,peer,history,available,"sample "+sample);
        }
    }

    @Test void allFourPersonEligibilityCombinationsAndEveryShortCapacity() {
        for(int bits=0;bits<4096;bits++) {
            List<Voter> voters=new ArrayList<>();
            int available=0;
            for(int i=0;i<4;i++) {
                int mask=(bits>>>(3*i))&7;
                voters.add(new Voter(mask,i,false));
                available+=mask&1;
            }
            for(int peer=0;peer<=3;peer++)
                verifyBoth(voters,1,2,true,false,peer,new int[]{0,Integer.MAX_VALUE,1,20},
                        available,"masks "+bits+" peer "+peer);
        }
    }

    private static void verifyBoth(List<Voter> voters,int low,int cap,boolean first,boolean overlap,
                                   int peer,int[] history,int available,String message) {
        int n=voters.size();
        var trial=run(voters,low,cap,first,overlap,peer,history,Long.MAX_VALUE);
        var fast=run(voters,low,cap,first,overlap,peer,history,0);
        assertTrue(trial.report().exact());
        assertFalse(fast.report().exact());
        int budget=available>=low?60:0;
        assertEquals(budget,trial.report().budget());
        int[] before=trial.before(),rank=ranks(voters);
        assertArrayEquals(before,fast.before());
        int a=0,b=0;
        for(int i=0;i<n;i++) {
            if(before[i]==1)a++;
            if(before[i]==2)b++;
            assertEquals(before[i],before[i]&voters.get(i).mask());
            if(voters.get(i).committed())assertEquals(0,before[i]);
        }
        var base=WishBudget.compare(voters,low,cap,first,true,peer,overlap,12345,15678).baseline();
        assertEquals(base.a(),a);
        assertEquals(base.b(),b);
        baseline(voters,before,rank,base);
        var r=trial.report();
        assertEquals(n,r.protectedCount()+r.extended().plan().covered()+r.full()+r.missingTime()+r.noShortSeat()+r.belowMinimum());
        assertTrue(r.full()>=0);
        for(int mode=0;mode<=1;mode++) {
            int limit=budget+15*mode,approved=mode==0?0:peer;
            int[] seats=new int[n];
            long[] best=null;
            for(int code=0;code<(int)Math.pow(3,n);code++) {
                int digits=code;
                for(int i=0;i<n;i++,digits/=3)seats[i]=switch(digits%3){case 1->1;case 2->4;default->0;};
                var candidate=cost(voters,before,seats,history,rank,low,cap,first,approved,limit);
                if(candidate!=null&&(best==null||Arrays.compare(candidate,best)<0))best=candidate;
            }
            var chosen=mode==0?trial.remaining():trial.extended();
            var fallback=mode==0?fast.remaining():fast.extended();
            var actual=cost(voters,before,chosen.seats(),history,rank,low,cap,first,approved,limit);
            var alternative=cost(voters,before,fallback.seats(),history,rank,low,cap,first,approved,limit);
            assertNotNull(alternative);
            assertEquals(best[0],alternative[0]);
            assertArrayEquals(best,actual,message);
            assertArrayEquals(actual,new long[]{-chosen.impact().plan().covered(),chosen.impact().changed(),
                    chosen.burden(),chosen.queue(),chosen.impact().minutes()});
        }
    }

    @Test void cutoffUsesUnlockedParticipantsOnly() {
        List<Voter> voters=new ArrayList<>(Collections.nCopies(50_000,new Voter(1,0,false)));
        voters.add(new Voter(7,0,true));
        assertTrue(run(voters,1,2,true,false,2,null,Long.MAX_VALUE).report().exact());
        voters.add(new Voter(4,0,false));
        var r=run(voters,1,2,true,false,2,null,Long.MAX_VALUE).report();
        assertFalse(r.exact());
        assertEquals(new Plan(2,0,0,2),r.remaining().plan());
        assertEquals(new Plan(2,0,1,3),r.extended().plan());
        assertEquals(1,r.protectedCount());
    }

    @Test void largeSyntheticCasesRetainFeasibleMaximumCoverage() {
        for(int n:new int[]{5000,25000,60000}) {
            List<Voter> voters=new ArrayList<>();
            for(int i=0;i<n;i++)voters.add(new Voter(i%8,((long)i*8191)%n,i%13==0));
            long start=System.nanoTime();
            var r=run(voters,5,5000,true,false,3,null,100_000_000L).report();
            long micros=(System.nanoTime()-start)/1000;
            System.out.printf("WishChange n=%d micros=%d covered=%d coverageGap=0 changesGap=%s%n",
                    n,micros,r.extended().plan().covered(),r.exact()?"0":"unknown");
            if(n>50000*13/12)assertFalse(r.exact());
            var old=WishBudget.outage(voters,5,5000,true,3,12345,15678);
            assertEquals(old.expanded().covered(),r.extended().plan().covered());
            assertEquals(0,r.remaining().plan().peer());
            assertEquals(Math.min(5000,voters.stream().filter(v->!v.committed()&&(v.mask()&1)!=0).count()),
                    r.remaining().plan().a());
        }
    }
}
