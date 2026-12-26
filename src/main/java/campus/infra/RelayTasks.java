package campus.infra;

import java.sql.Connection;
import java.sql.SQLException;

/** Domain work run by the relay. The relay owns the supplied connection and all commit/rollback decisions. */
public interface RelayTasks {
    void initializeAlerts(Connection c) throws Exception;
    void dispatchAlerts();
    void expireOffers(Connection c, int id) throws SQLException;
    boolean retiredVenue(String name);
}
