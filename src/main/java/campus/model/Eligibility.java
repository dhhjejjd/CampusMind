package campus.model;


import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.service.*;
import java.rmi.*;
import java.net.*;
import java.io.*;

import java.rmi.registry.*;
import java.rmi.server.*;
public class Eligibility {
  public interface Rules extends Remote { boolean eligible(String student) throws RemoteException; }
  public boolean eligible(String student) throws Exception {
    try(var c=Api.db("replica");var p=Api.query(c,"SELECT eligible FROM identities WHERE uid=? AND status='active'",student);
        var rs=p.executeQuery()){
      return rs.next()&&rs.getInt(1)==1;
    }
  }
  public static final class TimedSockets implements RMIClientSocketFactory, Serializable {
    private static final long serialVersionUID=1L;
    public Socket createSocket(String host,int port) throws IOException {
      Socket socket=new Socket();
      try{socket.connect(new InetSocketAddress(host,port),2500);socket.setSoTimeout(3500);return socket;}
      catch(IOException ex){socket.close();throw ex;}
    }
    public int hashCode(){return 31;}
    public boolean equals(Object other){return other instanceof TimedSockets;}
  }
  public static void main(String[] args) throws Exception {
    System.setProperty("java.rmi.server.hostname",System.getProperty("campus.rmi","eligibility"));
    var config = new com.zaxxer.hikari.HikariConfig();
    config.setJdbcUrl(System.getProperty("campus.identityJdbc","jdbc:mysql://primary:3306/campus?allowPublicKeyRetrieval=true"));
    config.setUsername(System.getProperty("campus.identityUser","app"));
    config.setPassword(System.getenv("CAMPUS_DB_PASSWORD"));config.setMaximumPoolSize(4);
    var pool=new com.zaxxer.hikari.HikariDataSource(config);
    Runtime.getRuntime().addShutdownHook(new Thread(pool::close));
    Rules rules = student -> {
      try(var c=pool.getConnection();var p=c.prepareStatement("SELECT eligible FROM identities WHERE uid=? AND status='active'")){
        p.setString(1,student);try(var rs=p.executeQuery()){return rs.next()&&rs.getInt(1)==1;}
      }catch(java.sql.SQLException ex){throw new RemoteException("Identity store unavailable",ex);}
    };
    var client=new TimedSockets();
    var address=InetAddress.getByName("127.0.0.1".equals(System.getProperty("campus.rmi"))?"127.0.0.1":"0.0.0.0");
    RMIServerSocketFactory bind=port->new ServerSocket(port,50,address);
    Registry registry = args.length>0 && args[0].equals("--rebind")?LocateRegistry.getRegistry("127.0.0.1",Integer.getInteger("campus.rmiPort",1099)):LocateRegistry.createRegistry(Integer.getInteger("campus.rmiPort",1099),client,bind);
    registry.rebind("rules", UnicastRemoteObject.exportObject(rules,Integer.getInteger("campus.rmiServicePort",1100),client,bind));
    Thread.currentThread().join();
  }
}
