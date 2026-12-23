package campus.config; 

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.model.*;
import campus.service.*;
public final class Preparation { public static void serve(jakarta.servlet.http.HttpServletRequest req,jakarta.servlet.http.HttpServletResponse res)throws java.io.IOException { EventPreparation.serve(req,res); } }