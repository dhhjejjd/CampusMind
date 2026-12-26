package campus.infra;

import java.rmi.registry.LocateRegistry;

/** Transport adapter for the existing, time-bounded eligibility service. */
public final class EnrollmentCheck {
  private EnrollmentCheck() {}
  public static void requireEligible(String who) throws Exception {
    var registry = LocateRegistry.getRegistry(System.getProperty("campus.rmi","eligibility"),
        Integer.getInteger("campus.rmiPort",1099),new Eligibility.TimedSockets());
    var rules = (Eligibility.Rules) registry.lookup("rules");
    Values.require(rules.eligible(who),"报名资格不符");
  }
}
