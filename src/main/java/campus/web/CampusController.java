package campus.web;

import campus.StudentChat;
import campus.StudentIntent;
import campus.WorkAssistant;
import campus.event.EventDesk;
import campus.event.EventHelp;
import campus.event.EventPreparation;
import campus.event.EventReview;
import campus.venue.GuideSearch;
import campus.venue.PrepCanvas;
import campus.venue.RoomMinutes;
import campus.venue.SessionRoom;
import campus.venue.StaffShift;
import campus.community.Buddies;
import campus.community.CampusForum;
import campus.community.PersonalPlan;
import campus.community.PlanAssistant;
import campus.community.StudentResume;
import campus.community.WishFollow;
import campus.community.WishLinks;
import campus.community.Wishes;
import static campus.Api.*;
import static campus.Workflow.*;

import jakarta.servlet.http.*;
import java.io.*;
import java.util.*;
import org.springframework.web.bind.annotation.*;
import org.apache.commons.lang3.StringUtils;
import static campus.Api.*;

@RestController
public class CampusController {
    // Public browser key only. Restrict by referrer and Maps Embed API in Google Cloud.
    @GetMapping("/api/maps/config") Map<String,String> mapConfig(){
        return Map.of("embedKey", System.getenv().getOrDefault("CAMPUS_GOOGLE_MAPS_EMBED_KEY",""));
    }
    @GetMapping("/screen") void screen(HttpServletRequest request,HttpServletResponse response)throws Exception{
        request.getRequestDispatcher("/index.html").forward(request,response);
    }
    @RequestMapping("/compat/buddies") void buddies(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");Buddies.serve(request,response);
    }
    @RequestMapping("/compat/canvas") void prepCanvas(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");PrepCanvas.serve(request,response);
    }
    @RequestMapping("/compat/event-desk") void eventDesk(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");EventDesk.handle(request,response);
    }
    @RequestMapping("/compat/event-review") void eventReview(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");EventReview.serve(request,response);
    }
    @RequestMapping("/compat/forum") void campusForum(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");CampusForum.serve(request,response);
    }
    @RequestMapping("/compat/guides") void guideSearch(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");GuideSearch.serve(request,response);
    }
    @RequestMapping("/compat/help") void eventHelp(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");EventHelp.serve(request,response);
    }
    @RequestMapping("/compat/personal-plan") void personalPlan(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");PersonalPlan.serve(request,response);
    }
    @RequestMapping("/compat/plan-ai") void planAssistant(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");PlanAssistant.serve(request,response);
    }
    @RequestMapping("/compat/preparation") void eventPreparation(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");EventPreparation.serve(request,response);
    }
    @RequestMapping("/compat/room-minutes") void roomMinutes(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");RoomMinutes.serve(request,response);
    }
    @RequestMapping("/compat/room") void sessionRoom(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");SessionRoom.serve(request,response);
    }
    @RequestMapping("/compat/shifts") void staffShift(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");StaffShift.serve(request,response);
    }
    @RequestMapping("/api/agent/chat/stream") void agentChat(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");StudentChat.serve(request,response,true);
    }
    @RequestMapping("/compat/student-chat") void studentChat(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");StudentChat.serve(request,response);
    }
    @RequestMapping("/compat/student-intent") void studentIntent(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");StudentIntent.serve(request,response);
    }
    @RequestMapping("/compat/student-resume") void studentResume(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");StudentResume.serve(request,response);
    }
    @RequestMapping("/compat/wish-follow") void wishFollow(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");WishFollow.serve(request,response);
    }
    @RequestMapping("/compat/wish-links") void wishLinks(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");WishLinks.serve(request,response);
    }
    @RequestMapping("/compat/wishes") void wishes(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");Wishes.serve(request,response);
    }
    @RequestMapping("/compat/work-assistant") void workAssistant(HttpServletRequest request,HttpServletResponse response)throws Exception {
        request.setCharacterEncoding("UTF-8");WorkAssistant.serve(request,response);
    }
}
