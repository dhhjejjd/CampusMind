package campus.infra;

/** Cache observations shared by the query layer and the transport worker. */
public interface EventCache {
    boolean missing(int id, boolean guest);
    void absent(int id, boolean guest);
    void invalidate(int id);
    void count(String outcome);
    void delivered();
}
