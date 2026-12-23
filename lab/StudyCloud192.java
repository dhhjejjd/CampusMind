package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
/** Optional live probe with three author-written synthetic questions. No user data. */
public class StudyCloud192 {
    public static void main(String[] args) {
        if(args.length!=1 || !"--synthetic-only".equals(args[0]) ||
            !"deepseek".equals(CloudGateway.provider) || !CloudGateway.configured()) {
            System.out.println("SKIP explicit opt-in and configured DeepSeek required");
            return;
        }
        int ok=0;
        String[][] samples={
            {"boundary","课程结束和下一次值班开始都刚好是十五点，首尾相接算重叠吗？"},
            {"containment","数学课在实验课的时间段里面，完全包含也算冲突吗？"},
            {"travel","上课和会议没有重叠，但下课后我担心走路赶不到另一栋楼。"}
        };
        for(var sample:samples){
            var result=HelpDiagnosis.analyze(sample[1],true);
            boolean passed="cloud".equals(result.get("mode")) && sample[0].equals(result.get("topic"));
            System.out.println(sample[0]+" mode="+result.get("mode")+" topic="+result.get("topic")+" matched="+passed);
            if(passed)ok++;
        }
        System.out.println("live synthetic matches "+ok+"/"+samples.length);
        if(ok!=samples.length)System.exit(2);
    }
}
