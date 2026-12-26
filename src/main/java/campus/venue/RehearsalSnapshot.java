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

import java.sql.Connection;
import java.util.*;

import static campus.Api.*;
import static campus.Workflow.*;

/** One event, one station per intact team or solo ticket. The roster never leaves this service. */
public final class RehearsalSnapshot {
    private RehearsalSnapshot() {}

    public record Unit(List<Long> tickets, boolean fixed, boolean team) {
        RehearsalSolver.Group group() { return new RehearsalSolver.Group(tickets.size(), fixed); }
    }
    public record Roster(int eventId, long revision, long now, long validUntil, String snapshot,
                  int booked, int arrived, int offered, int waiting, List<Unit> units) {}
    public record Proposal(int index, int size) {}
    // Explicit public projection. No team titles, participants, ticket identifiers or bearer values.
    public record Preview(int eventId, long revision, long now, long validUntil, String snapshot,
                   int booked, int arrived, int offered, int waiting, int groups, int fixed, int teams,
                   int desks, int extra, boolean feasible, int shortage, int fixedShortage, int extraShortage,
                   int movedPeople, int movedGroups, List<Proposal> proposals) {}

    public static final class Changed extends RuntimeException {
        Changed(String message) { super(message); }
    }
    public static Changed conflict(String message) { return new Changed(message); }

    public static Roster read(Connection c, int id, long revision, Identity.User actor, long now) throws Exception {
        allow(actor != null && "club".equals(actor.role()) && actor.uid().equals(actor.effective())
                && actor.scope().isEmpty() && !actor.session().isBlank());
        var events = rows(c,"SELECT owner,phase,revision,starts,ends,capacity FROM events WHERE id=?",id);
        allow(events.size()==1 && actor.uid().equals(events.get(0).get("owner")));
        return current(c,events.get(0),id,revision,now);
    }

    public static Roster current(Connection c, Map<String,Object> event, int id, long revision, long now) throws Exception {
        if (number(event,"revision") != revision || !"live".equals(event.get("phase")) || now >= number(event,"ends"))
            throw conflict("场次已经变化，请返回活动详情刷新。");

        // Include team revisions and individual ticket states. The event revision alone does not change on join.
        var roster = rows(c, """
            SELECT t.id AS ticket_id,t.student,t.state,t.expires,m.team,g.stage,g.revision AS team_rev,
                   CASE WHEN d.uid IS NULL THEN 0 ELSE 1 END AS protected_flag
            FROM tickets t
            LEFT JOIN project_member m ON m.event_id=t.event_id AND m.student=t.student
            LEFT JOIN project_team g ON g.event_id=t.event_id AND g.id=m.team
            LEFT JOIN (
                SELECT DISTINCT a.uid FROM round_member a JOIN round_plan p ON p.plan_id=a.plan_id
                JOIN round_member b ON b.plan_id=a.plan_id AND b.group_no=a.group_no AND b.reply='decline'
                WHERE p.event_id=?
            ) d ON d.uid=t.student
            WHERE t.event_id=? ORDER BY t.id
            """,id,id);
        var members = new LinkedHashMap<String,List<Long>>();
        var pinned = new HashSet<String>();
        var readyTeams = new HashSet<String>();
        var enrolled = new HashSet<String>();
        int booked=0, arrived=0, offered=0, waiting=0;
        long validUntil=Math.min(now+45,number(event,"ends"));
        // A waiting ticket can appear and disappear between two votes. Bind the last destructive
        // mutation as well as the current rows. Read-only activity, resends and duplicate joins do not count.
        var lastRemoval=rows(c,"""
            SELECT COALESCE(MAX(id),0) AS marker FROM outbox
            WHERE event_id=? AND action IN ('/cancel','account_closed','offer_expired','attendance.correct','team-disband')
            """,id).get(0).get("marker");
        var fingerprint = new StringBuilder("rehearsal-v2/").append(id).append('/').append(revision)
                .append('/').append(lastRemoval);
        for (var row : roster) {
            long ticket=number(row,"ticket_id"), expires=number(row,"expires");
            String state=(String)row.get("state"), team=(String)row.get("team");
            if ("offered".equals(state) && expires<=now) continue;
            if (number(row,"protected_flag")==1) pinned.add(team==null?"solo:"+ticket:"team:"+team);
            fingerprint.append('/').append(row.get("protected_flag")).append('/').append(row.get("student"));
            fingerprint.append('|').append(ticket).append(':').append(state).append(':').append(expires)
                    .append(':').append(team).append(':').append(row.get("team_rev")).append(':').append(row.get("stage"));
            switch(state) {
                case "waiting" -> { waiting++; continue; }
                case "offered" -> { offered++; validUntil=Math.min(validUntil,expires); }
                case "in" -> { booked++; arrived++; }
                case "booked" -> booked++;
                default -> throw conflict("票据状态待核对，暂时无法预演。");
            }
            if (team!=null && ("offered".equals(state) ||
                    !Set.of("ready","forming").contains(Objects.toString(row.get("stage"),""))))
                throw conflict("组队信息待核对，暂时无法预演。");
            String key=team==null?"solo:"+ticket:"team:"+team;
            members.computeIfAbsent(key,unused->new ArrayList<>()).add(ticket);
            if (team!=null) enrolled.add(key);
            if ("ready".equals(row.get("stage"))) readyTeams.add(key);
            if (!"booked".equals(state) || team!=null && !"ready".equals(row.get("stage"))) pinned.add(key);
        }

        // Detect inconsistent rosters rather than silently omitting a member with a missing ticket.
        int total=0;
        var expected=rows(c,"""
                SELECT m.team,COUNT(*) AS cnt,g.capacity AS team_cap,
                       SUM(CASE WHEN m.student=g.leader THEN 1 ELSE 0 END) AS leaders
                FROM project_member m JOIN project_team g ON g.id=m.team AND g.event_id=m.event_id
                WHERE m.event_id=? GROUP BY m.team,g.capacity
                """,id);
        if(expected.size()!=enrolled.size())throw conflict("组队数据已变化，请重新核对。");
        for (var group:expected) {
            var actual=members.get("team:"+group.get("team"));
            if (actual==null || actual.size()!=number(group,"cnt") || actual.size()>6
                    || number(group,"leaders")!=1 || number(group,"team_cap")<actual.size()
                    || number(group,"team_cap")<2 || number(group,"team_cap")>6
                    || actual.size()<2 && readyTeams.contains("team:"+group.get("team")))
                throw conflict("成员与报名记录不一致，请先核对组队。");
            total+=actual.size();
        }
        if (total > booked || booked+offered>number(event,"capacity"))
            throw conflict("已占名额与报名信息不一致，请先核对。");
        var units=new ArrayList<Unit>();
        members.forEach((k,v)->units.add(new Unit(List.copyOf(v),pinned.contains(k),enrolled.contains(k))));
        return new Roster(id,revision,now,validUntil,Identity.sha(fingerprint.toString()),
                booked,arrived,offered,waiting,List.copyOf(units));
    }

    public static Preview preview(Roster roster, int desks, int extra) {
        var units=roster.units();
        var calculation=RehearsalSolver.solve(units.stream().map(Unit::group).toList(),desks,extra);
        var moves=calculation.moved().stream().map(i->new Proposal(i+1,units.get(i).tickets().size())).toList();
        return new Preview(roster.eventId(),roster.revision(),roster.now(),roster.validUntil(),roster.snapshot(),
                roster.booked(),roster.arrived(),roster.offered(),roster.waiting(),units.size(),
                (int)units.stream().filter(Unit::fixed).count(), (int)units.stream().filter(Unit::team).count(),
                desks,extra,calculation.feasible(),calculation.shortage(),calculation.fixedShortage(),
                calculation.extraShortage(),moves.stream().mapToInt(Proposal::size).sum(),moves.size(),moves);
    }
}
