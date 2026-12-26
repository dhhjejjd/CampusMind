package campus.schedule;

import java.sql.*;
import java.util.Set;
import static campus.infra.Jdbc.rows;
import static campus.infra.Values.number;
import static campus.infra.Values.require;

/** One catalog policy for booking, venue changes and forum scheduling. */
public final class VenueCapacity {
    private VenueCapacity() {}
    // Historical aliases are migration inputs and cannot be re-registered.
    public static final Set<String> RETIRED = Set.of("天文台","礼堂","校园礼堂","东岸步道","东岸入口","艺术楼");
    public static void validateCapacity(Connection c,String place,long capacity)throws SQLException{
        var found=rows(c,"SELECT seats,availability FROM campus_venues WHERE name=?",place);
        require(!RETIRED.contains(place) && !found.isEmpty(),"请选择场馆目录中的场馆");
        require(found.get(0).get("availability").equals("open"),"场馆维护中");
        require(number(found.get(0),"seats")>=capacity,"核定容量低于活动开放容量");
    }
}
