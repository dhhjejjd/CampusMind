package campus.event;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import jakarta.servlet.http.HttpServletResponse;
import java.sql.SQLException;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.LongSupplier;
import org.slf4j.LoggerFactory;
import org.springframework.transaction.CannotCreateTransactionException;

/** Read-only snapshots only. Retry a fast transaction-open failure before any response. */
public final class BoardReads {
    @FunctionalInterface public interface Snapshot { void read() throws Exception; }
    public enum Kind { Board, State }
    private final Kind kind;
    private static final long COOLDOWN = 1_000_000_000L;
    private final LongSupplier nanos;
    private final AtomicLong last;

    public BoardReads(Kind kind,LongSupplier nanos) {
        this.kind=kind;
        this.nanos=nanos;
        last=new AtomicLong(nanos.getAsLong()-COOLDOWN);
    }

    public void read(HttpServletResponse response, Snapshot snapshot) throws Exception {
        long start=nanos.getAsLong();
        try {
            snapshot.read();
        } catch (CannotCreateTransactionException failure) {
            long now=nanos.getAsLong(), previous=last.get();
            Throwable root=failure.getMostSpecificCause();
            String state=root instanceof SQLException sql ? sql.getSQLState() : null;
            boolean retry=now-start<250_000_000L && now-previous>=COOLDOWN
                && !response.isCommitted() && !Thread.currentThread().isInterrupted()
                && last.compareAndSet(previous,now);
            LoggerFactory.getLogger(BoardReads.class).warn(
                "{} transaction open failed cause={} state={} retry={}",kind,
                root.getClass().getSimpleName(),
                state!=null && state.matches("[A-Z0-9]{5}") ? state : "unknown",retry);
            if (!retry) throw failure;
            response.setHeader("X-"+kind+"-Retry","1");
            snapshot.read();
        }
    }
}
