package campus;

import campus.MixPlanner.Plan;
import campus.WishBudget.Voter;
import campus.community.*;
import campus.event.*;
import campus.infra.*;
import campus.infra.Values;
import campus.study.*;
import campus.venue.*;
import campus.web.*;
import java.nio.file.*;
import java.sql.DriverManager;
import java.util.*;
import org.junit.jupiter.api.Test;
import static campus.WishBudget.compare;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;
import static org.junit.jupiter.api.Assertions.*;

class WishBudgetTest {
    private static List<Voter> queue(int... masks){
        List<Voter> result=new ArrayList<>();
        for(int i=0;i<masks.length;i++)result.add(new Voter(masks[i],100+i,false));
        return result;
    }
    @Test void outageRepricesOnlyTheLostRoomAndPartitionsRemainingDemand(){
        var voters=queue(1,1,6,6,3,3);
        voters.add(new Voter(6,5,true));
        var x=WishBudget.outage(voters,2,4,true,2,1000,8000);
        assertEquals(1,x.fixed().protectedCount());
        assertEquals(60,x.fixed().limitMinutes());
        assertEquals(4,x.fixed().plan().covered());
        assertEquals(6,x.expanded().covered());
        assertEquals(15,x.extraMinutes());
        assertEquals(2,x.extraCovered());
        assertEquals(0,x.unmet());
        var constrained=WishBudget.outage(queue(0,1,6,6,2),2,4,true,1,1000,8000);
        assertEquals(0,constrained.fixed().limitMinutes());
        assertEquals(15,constrained.extraMinutes());
        assertEquals(2,constrained.noMatchingTime());
        assertEquals(1,constrained.belowQuorum());
        assertEquals(1,constrained.seatLimit());
        assertEquals(4,constrained.unmet());
    }

    @Test void outageNeverCountsCommittedOrOverstatesNewSeats(){
        var random=new Random(247);
        for(int sample=0;sample<1200;sample++){
            int cap=1+random.nextInt(7),low=1+random.nextInt(cap),peer=random.nextInt(4);
            boolean a=random.nextBoolean();
            List<Voter> voters=new ArrayList<>();
            int[] counts=new int[8];
            for(int i=0;i<12;i++){
                var v=new Voter(random.nextInt(8),100+i,random.nextBoolean());
                voters.add(v);
                if(!v.committed())counts[v.mask()]++;
            }
            var x=WishBudget.outage(voters,low,cap,a,peer,1000,8000);
            assertEquals(MixPlanner.solve(counts,low,a?cap:0,0,peer,false).covered(),x.expanded().covered());
            assertEquals(x.unmet(),x.noMatchingTime()+x.belowQuorum()+x.seatLimit());
            assertTrue(x.seatLimit()>=0);
            assertEquals(voters.size(),x.fixed().protectedCount()+x.expanded().covered()+x.unmet());
            assertEquals(x.extraCovered()>0?15:0,x.extraMinutes());
            assertEquals(x.fixed().plan().covered()+x.extraCovered(),x.expanded().covered());
        }
    }

    @Test void sixFourSixFiveAndTheActualBudget(){
        var queue=queue(1,1,6,6,3,3);
        var both=compare(queue,2,4,true,true,2,false,200);
        assertEquals(new Plan(3,3,0,6),both.baseline());
        assertEquals(120,both.equalBudget().limitMinutes());
        assertEquals(75,both.equalBudget().usedMinutes());
        assertEquals(new Plan(4,0,2,6),both.equalBudget().plan());
        // Closing B changes the original budget too. A + peer now costs 15 min too much.
        var closed=compare(queue,2,4,true,false,2,false,200);
        assertEquals(60,closed.equalBudget().limitMinutes());
        assertEquals(4,closed.equalBudget().plan().covered());
        assertTrue(closed.equalBudget().reason().contains("预算"));
        queue.set(2,new Voter(2,102,false));
        assertEquals(6,compare(queue,2,4,true,true,2,false,200).equalBudget().plan().covered());
        assertEquals(5,MixPlanner.solve(new int[]{0,2,1,2,0,0,1,0},2,4,0,2,false).covered());
        var win=compare(queue(1,1,6,6,6),2,2,true,true,3,false,200).equalBudget();
        assertEquals(1,win.gain());
        assertEquals(75,win.usedMinutes());
        assertEquals(5,win.plan().covered());
    }
    @Test void waitWinsOnlyAfterCoverageAndCost(){
        var people=queue(2,1,1,2);
        Collections.reverse(people);
        var result=compare(people,1,2,true,true,0,true,200).equalBudget();
        assertEquals(new Plan(0,2,0,2),result.plan());
        assertEquals(99,result.longestWaitSeconds());
        assertEquals(2,result.waiting());
        assertEquals(2,compare(queue(2,1,1),1,2,true,true,0,true,200).equalBudget().plan().a());
        var flexible=compare(queue(3,1,1,2,2),2,2,true,true,0,false,200).equalBudget();
        assertEquals(4,flexible.plan().covered());
        assertEquals(96,flexible.longestWaitSeconds());
        var fixed=queue(1,1,0);
        fixed.add(new Voter(7,1,true));
        var preserved=compare(fixed,1,2,true,true,3,false,200).equalBudget();
        assertEquals(1,preserved.protectedCount());
        assertEquals(2,preserved.plan().covered());
        assertEquals(1,preserved.waiting());
        assertEquals(98,preserved.longestWaitSeconds());
    }
    @Test void noFeasiblePlan(){
        assertTrue(compare(queue(),2,2,true,true,1,false,200).equalBudget().reason().contains("投票"));
        assertTrue(compare(queue(6),2,2,true,true,1,false,200).equalBudget().reason().contains("开班"));
        assertTrue(compare(queue(6),2,2,false,false,1,false,200).equalBudget().reason().contains("不可用"));
        var blocked=compare(List.of(new Voter(0,Long.MAX_VALUE,false)),1,2,true,true,0,false,200).equalBudget();
        assertEquals(-1,blocked.longestWaitSeconds());
        assertEquals(0,blocked.plan().covered());
        assertTrue(blocked.reason().contains("冲突"));
        assertThrows(IllegalArgumentException.class,()->new Voter(8,1,false));
    }

    // Independent oracle. Try leaving each voter out or seating them at one of up to three resources.
    private record Feasible(int a,int b,int p,int selected) {
        int total(){return a+b+p;}
        int cost(){return (a>0?60:0)+(b>0?60:0)+(p>0?15:0);}
    }
    private static void enumerate(List<Voter> voters,int index,int a,int b,int p,int selected,
                                  List<Feasible> plans) {
        if(index==voters.size()){
            plans.add(new Feasible(a,b,p,selected));
            return;
        }
        enumerate(voters,index+1,a,b,p,selected,plans);
        var voter=voters.get(index);
        if(voter.committed())return;
        int next=selected|(1<<(voters.size()-1-index));
        if((voter.mask()&1)!=0)enumerate(voters,index+1,a+1,b,p,next,plans);
        if((voter.mask()&2)!=0)enumerate(voters,index+1,a,b+1,p,next,plans);
        if((voter.mask()&4)!=0)enumerate(voters,index+1,a,b,p+1,next,plans);
    }
    @Test void independentlyEnumerateBudgetAndPriority(){
        Random random=new Random(20261215202L);
        var order=Comparator.comparingInt(Feasible::total).thenComparingInt(x->-x.cost())
                .thenComparingInt(Feasible::selected);
        for(int round=0;round<2500;round++){
            var voters=queue(random.ints(7,0,8).toArray());
            if(random.nextBoolean())voters.set(0,new Voter(7,100,true));
            int low=1+random.nextInt(3),cap=low+random.nextInt(3),peer=random.nextInt(4);
            boolean a=random.nextBoolean(),b=random.nextBoolean(),overlap=random.nextBoolean();
            var options=new ArrayList<Feasible>();
            enumerate(voters,0,0,0,0,0,options);
            options.removeIf(x->x.a>(a?cap:0)||x.b>(b?cap:0)||x.p>peer||
                    (x.a>0&&x.a<low)||(x.b>0&&x.b<low)||(overlap&&x.a>0&&x.b>0));
            var original=options.stream().filter(x->x.p==0).max(order).orElseThrow();
            var best=options.stream().filter(x->x.cost()<=original.cost()).max(order).orElseThrow();
            var result=compare(voters,low,cap,a,b,peer,overlap,200).equalBudget();
            assertEquals(original.cost(),result.limitMinutes());
            assertEquals(best.cost(),result.usedMinutes());
            assertEquals(best.total()-original.total(),result.gain());
            var plan=result.plan();
            assertTrue(options.contains(new Feasible(plan.a(),plan.b(),plan.peer(),best.selected)));
            long longest=0;
            for(int i=0;i<voters.size();i++)if(!voters.get(i).committed()&&(best.selected&(1<<(6-i)))==0){
                longest=200-voters.get(i).since(); break;
            }
            assertEquals(best.total()==0&&result.waiting()>0?-1:longest,result.longestWaitSeconds());
        }
    }

    @Test void onlyEligibleIndependentConsentGroupsCanReleaseTheSummary(){
        var votes=new ArrayList<Map<String,Object>>();
        for(int i=0;i<10;i++)
            votes.add(new HashMap<>(Map.of("student","v"+i,"second_ok",1,"willing",1)));
        // Five full hours + five short-only windows used to look like five non-consenting users.
        assertFalse(WishMix.mayDescribe(votes,Set.of(),3));
        for(int i=5;i<10;i++)votes.get(i).put("willing",0);
        assertTrue(WishMix.mayDescribe(votes,Set.of(),2));
        assertFalse(WishMix.mayDescribe(votes,Set.of(),1));
        assertFalse(WishMix.mayDescribe(votes,Set.of("v5"),2));
        assertFalse(WishMix.mayDescribe(votes,Set.of("v1"),2));
        votes.get(5).put("second_ok",0);
        assertFalse(WishMix.mayDescribe(votes,Set.of(),2));
    }

    @Test void waitingUsesFirstSelectedStartAndPrioritizesLegacyBallotsWithoutInventingTimes(){
        assertEquals(900,compare(queue(1,2),1,1,false,true,0,false,300,1000).equalBudget().longestWaitSeconds());
        assertEquals(899,compare(queue(2,1),1,1,true,true,0,true,300,1000).equalBudget().longestWaitSeconds());
        assertEquals(899,compare(queue(6,2),1,1,true,true,1,false,300,1000).equalBudget().longestWaitSeconds());
        assertEquals(-1,compare(queue(1),2,2,true,true,0,false,300,1000).equalBudget().longestWaitSeconds());
        var people=List.of(new Voter(1,100,false),new Voter(2,Long.MAX_VALUE,false));
        var result=compare(people,1,1,true,true,0,true,300,1000).equalBudget();
        assertEquals(1,result.plan().b());
        assertEquals(900,result.longestWaitSeconds());
        assertEquals(-1,compare(people,1,1,true,false,0,true,300,1000).equalBudget().longestWaitSeconds());
    }

    @Test void realTablesProtectOffersAndConsecutiveYes()throws Exception{
        try(var c=DriverManager.getConnection("jdbc:h2:mem:;MODE=MySQL;DATABASE_TO_LOWER=TRUE")){
            change(c,"CREATE TABLE events(id INT PRIMARY KEY,place VARCHAR(100),starts BIGINT,ends BIGINT,phase VARCHAR(12))");
            change(c,"CREATE TABLE tickets(event_id INT,student VARCHAR(64),state VARCHAR(12),expires BIGINT)");
            for(String file:List.of("wishes.sql","study-help.sql")){
                String sql=Files.readString(Path.of("src/main/webapp/WEB-INF",file));
                for(String statement:sql.split(";"))if(!statement.isBlank())change(c,statement);
            }
            String id=UUID.randomUUID().toString();
            change(c,"INSERT INTO campus_wish VALUES(?,'s','t','k',1,2,1000,5000,900,NULL,NULL,0,100)",id);
            change(c,"INSERT INTO wish_vote VALUES(?,'s',1,'yes')",id);
            WishMix.track(c,id,"s");
            change(c,"UPDATE wish_wait SET since_at=123");
            change(c,"INSERT INTO wish_vote VALUES(?,'s',2,'yes')",id);
            WishMix.track(c,id,"s");
            change(c,"UPDATE wish_vote SET answer='no' WHERE slot_no=1");
            WishMix.track(c,id,"s");
            assertEquals(123,Values.number(rows(c,"SELECT since_at FROM wish_wait").get(0),"since_at"));
            change(c,"INSERT INTO events VALUES(1,'west',700,1000,'live')");
            change(c,"INSERT INTO tickets VALUES(1,'s','offered',800)");
            assertEquals(Set.of("s"),WishMix.busy(c,id,1000,3600,799,"east"));
            assertTrue(WishMix.busy(c,id,1000,3600,799,"west").isEmpty());
            assertTrue(WishMix.busy(c,id,1000,3600,800,"east").isEmpty());
            change(c,"INSERT INTO demand_class VALUES(1,'boundary','digest',100)");
            assertEquals(Set.of("s"),WishMix.committed(c,id,"boundary",799));
            assertTrue(WishMix.committed(c,id,"boundary",800).isEmpty());
            change(c,"INSERT INTO peer_skill VALUES('k','mentor','boundary','approved',100,NULL)");
            change(c,"INSERT INTO peer_slot VALUES('x','k',9000,2,0)");
            change(c,"INSERT INTO peer_booking VALUES('p','x','s','r','held',900,780)");
            assertEquals(Set.of("s"),WishMix.committed(c,id,"boundary",899));
            assertTrue(WishMix.committed(c,id,"boundary",900).isEmpty());
            change(c,"UPDATE peer_booking SET state='accepted'");
            assertEquals(Set.of("s"),WishMix.committed(c,id,"boundary",900));
            assertTrue(WishMix.committed(c,id,"travel",900).isEmpty());
            assertTrue(WishMix.committed(c,id,"boundary",9900).isEmpty());
            change(c,"UPDATE wish_vote SET answer='maybe'");
            WishMix.track(c,id,"s");
            assertTrue(rows(c,"SELECT * FROM wish_wait").isEmpty());
        }
    }
}
