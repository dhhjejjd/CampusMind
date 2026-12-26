package campus;

import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
 public final class Preparation { public static void serve(jakarta.servlet.http.HttpServletRequest req,jakarta.servlet.http.HttpServletResponse res)throws java.io.IOException { EventPreparation.serve(req,res); } }