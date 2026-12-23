package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import jakarta.servlet.http.HttpServletResponse;
import java.lang.reflect.Proxy;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
import org.springframework.transaction.CannotCreateTransactionException;

class BoardReadsTest {
    private final AtomicLong clock=new AtomicLong();
    private final BoardReads reads=new BoardReads(BoardReads.Kind.Board,clock::get);
    private final AtomicInteger attempts=new AtomicInteger();
    private boolean committed;
    private String header="X-Board-Retry";
    private int flags;
    private final HttpServletResponse res=(HttpServletResponse) Proxy.newProxyInstance(
        getClass().getClassLoader(), new Class<?>[]{HttpServletResponse.class}, (p,m,args)->{
            if (m.getName().equals("isCommitted")) return committed;
            if (m.getName().equals("setHeader")) {
                assertArrayEquals(new Object[]{header,"1"},args);
                flags++;
                return null;
            }
            throw new AssertionError(m.getName());
        });
    private void failOpen(){
        attempts.incrementAndGet();
        throw new CannotCreateTransactionException("open");
    }
    @Test void recoverOnceAndThrottle() throws Exception {
        reads.read(res,()->{if(attempts.get()==0) failOpen(); attempts.incrementAndGet();});
        assertEquals(2,attempts.get());
        assertThrows(CannotCreateTransactionException.class,()->reads.read(res,this::failOpen));
        assertEquals(3,attempts.get());
        assertEquals(1,flags);
        clock.set(1_000_000_000L);
        assertThrows(CannotCreateTransactionException.class,()->reads.read(res,this::failOpen));
        assertEquals(5,attempts.get());
        assertEquals(2,flags);
    }
    @Test void stateHasSeparateBudgetAndNoRecoveryOnInterrupt() throws Exception {
        BoardReads state=new BoardReads(BoardReads.Kind.State,clock::get);
        assertThrows(CannotCreateTransactionException.class,()->reads.read(res,this::failOpen));
        header="X-State-Retry";
        try {
            Thread.currentThread().interrupt();
            assertThrows(CannotCreateTransactionException.class,()->state.read(res,this::failOpen));
            assertTrue(Thread.currentThread().isInterrupted());
        } finally { Thread.interrupted(); }
        assertEquals(1,flags);
        assertThrows(CannotCreateTransactionException.class,()->state.read(res,this::failOpen));
        assertEquals(2,flags);
        assertEquals(5,attempts.get());
    }
    @Test void slowCommittedOrDifferentFailureDoesNotRetry() {
        assertThrows(CannotCreateTransactionException.class,()->reads.read(res,()->{
            clock.addAndGet(250_000_000L);failOpen();
        }));
        committed=true;
        assertThrows(CannotCreateTransactionException.class,()->reads.read(res,this::failOpen));
        committed=false;
        assertThrows(IllegalStateException.class,()->reads.read(res,()->{throw new IllegalStateException();}));
        assertEquals(2,attempts.get());
        assertEquals(0,flags);
    }
}
