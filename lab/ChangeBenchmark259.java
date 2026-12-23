package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.util.*;
public final class ChangeBenchmark259 {
    public static void main(String[] args) {
        System.out.printf("runtime=%s logicalProcessors=%d heapMiB=%d%n",Runtime.version(),
                Runtime.getRuntime().availableProcessors(),Runtime.getRuntime().maxMemory()/1048576);
        for(int n:new int[]{5000,25000,60000}) {
            List<WishBudget.Voter> voters=new ArrayList<>();
            for(int i=0;i<n;i++)voters.add(new WishBudget.Voter(i%8,((long)i*8191)%n,i%13==0));
            long[] times=new long[40];
            int exact=0,served=-1,minChanges=n,maxChanges=0;
            var baseline=WishBudget.outage(voters,5,5000,true,3,12345,15678);
            for(int k=-5;k<times.length;k++) {
                long start=System.nanoTime();
                var b=WishBudget.compare(voters,5,5000,true,true,3,false,12345,15678);
                var r=WishChange.solve(voters,b.baseline(),5,5000,true,false,3,null,100_000_000L).report();
                long elapsed=System.nanoTime()-start;
                if(r.remaining().plan().peer()!=0||r.extended().plan().covered()!=baseline.expanded().covered())
                    throw new AssertionError("coverage mismatch");
                if(k>=0){
                    times[k]=elapsed/1000;
                    if(r.exact())exact++;
                    served=r.extended().plan().covered();
                    maxChanges=Math.max(maxChanges,r.extended().changed());
                    minChanges=Math.min(minChanges,r.extended().changed());
                }
            }
            Arrays.sort(times);
            System.out.printf("n=%d runs=40 warmup=5 p50us=%d p95us=%d maxus=%d fullOptimization=%d covered=%d changesRange=%d-%d coverageGap=0%n",
                    n,times[19],times[37],times[39],exact,served,minChanges,maxChanges);
        }
    }
}
