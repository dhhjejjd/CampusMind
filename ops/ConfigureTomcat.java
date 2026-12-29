import java.nio.file.Path;
import javax.xml.parsers.DocumentBuilderFactory;
import javax.xml.transform.TransformerFactory;
import javax.xml.transform.dom.DOMSource;
import javax.xml.transform.stream.StreamResult;
import org.w3c.dom.Element;

/** Configure the external container. Spring Boot only configures its embedded connector. */
class ConfigureTomcat {
    public static void main(String[] args) throws Exception {
        if (Runtime.version().feature() < 21) throw new IllegalStateException("Requires JDK 21+");
        var file = Path.of(args[0]).toFile();
        var factory = DocumentBuilderFactory.newInstance();
        factory.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
        var doc = factory.newDocumentBuilder().parse(file);
        var connectors = doc.getElementsByTagName("Connector");
        Element http = null;
        for (int n = 0; n < connectors.getLength(); ++n) {
            var connector = (Element) connectors.item(n);
            if (!"8080".equals(connector.getAttribute("port"))) continue;
            if (http != null || connector.hasAttribute("executor")) {
                throw new IllegalStateException("Ambiguous HTTP connector or external executor");
            }
            http = connector;
        }
        if (http == null) throw new IllegalStateException("No HTTP connector on 8080");
        http.setAttribute("useVirtualThreads", "true");
        TransformerFactory.newInstance().newTransformer().transform(new DOMSource(doc), new StreamResult(file));
    }
}
