package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.time.*;
public final class AttendanceBoundaryTest {
    static long at(long millis){return Clock.fixed(Instant.ofEpochMilli(millis),ZoneOffset.UTC).instant().getEpochSecond();}
    static void check(String caption,boolean value){if(!value)throw new AssertionError(caption);System.out.println("PASS "+caption);}
    public static void main(String[] args){
        long start=300,stop=330;
        check("one millisecond before opening excluded",!Attendance.within(at(299999),start,stop));
        check("opening instant included",Attendance.within(at(300000),start,stop));
        check("last millisecond included",Attendance.within(at(329999),start,stop));
        check("cutoff instant excluded",!Attendance.within(at(330000),start,stop));
        check("rotation truncated by earlier cutoff",Attendance.nextRotation(304,316)==316);
        check("zero overlap at rotation boundary",Attendance.nextRotation(329,500)==330&&!Attendance.within(330,300,330));
    }
}
