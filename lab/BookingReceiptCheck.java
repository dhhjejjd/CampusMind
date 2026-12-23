package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.sql.*;
/** Read-only reconciliation of one completed duplicate-confirmation test on its isolated H2 database. */
public class BookingReceiptCheck{
    public static void main(String[] args)throws Exception{
        String url=args[0];int event=Integer.parseInt(args[1]);long ticket=Long.parseLong(args[2]);
        try(var c=DriverManager.getConnection(url,"sa","")){
            String sql="SELECT (SELECT COUNT(*) FROM tickets WHERE event_id=? AND id=? AND state='booked'),(SELECT COUNT(*) FROM audit_log WHERE event_id=? AND action='/join'),(SELECT COUNT(*) FROM outbox WHERE event_id=? AND action='/join'),(SELECT COUNT(*) FROM student_chat_booking WHERE event_id=? AND ticket_ref=? AND status='booked')";
            try(var p=c.prepareStatement(sql)){
                p.setInt(1,event);p.setLong(2,ticket);p.setInt(3,event);p.setInt(4,event);p.setInt(5,event);p.setLong(6,ticket);
                try(var r=p.executeQuery()){
                    if(!r.next())throw new AssertionError("no result");
                    for(int i=1;i<=4;i++)if(r.getInt(i)!=1)throw new AssertionError("count "+i+": "+r.getInt(i));
                    System.out.printf("event=%d ticket=%d booked_tickets=1 join_audit=1 join_outbox=1 booked_receipts=1%n",event,ticket);
                }
            }
        }
    }
}
