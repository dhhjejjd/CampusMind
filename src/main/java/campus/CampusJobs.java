package campus;

import campus.booking.Workflow;
import campus.infra.Jdbc;
import campus.infra.RelayTasks;
import campus.schedule.VenueCapacity;
import java.sql.Connection;
import java.sql.SQLException;

@org.springframework.stereotype.Component
public final class CampusJobs implements RelayTasks {
    private final Jdbc database;
    public CampusJobs(Jdbc database) { this.database = database; }

    @Override public void initializeAlerts(Connection c) throws Exception { AssistantAlerts.init(c); }
    @Override public void dispatchAlerts() { AssistantAlerts.tick(database); }
    @Override public void expireOffers(Connection c, int id) throws SQLException {
        Workflow.expire(c, Workflow.event(c, id));
    }
    @Override public boolean retiredVenue(String name) { return VenueCapacity.RETIRED.contains(name); }
}
