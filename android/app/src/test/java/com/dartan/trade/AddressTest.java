package com.dartan.trade;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.util.List;
import org.junit.Test;

public class AddressTest {
    @Test
    public void completesWhatThePersonTypes() {
        assertEquals("http://192.168.1.20:55055", Address.parse(" 192.168.1.20 "));
        assertEquals("http://192.168.1.20:55055", Address.parse("http://192.168.1.20:55055/"));
        assertEquals("http://10.0.0.5:8080", Address.parse("10.0.0.5:8080"));
        assertEquals("https://dartan.example", Address.parse("https://dartan.example/login"));
    }

    @Test
    public void rejectsPublicOrBrokenAddresses() {
        for (String bad : new String[] {null, "", "hola", "8.8.8.8", "http://example.com", "192.168.1", "192.168.1.300", "http://a@192.168.1.2", "ftp://192.168.1.2", "javascript:alert(1)", "172.32.0.1"})
            assertNull(String.valueOf(bad), Address.parse(bad));
    }

    @Test
    public void comparesTheExactOrigin() {
        String pc = "http://192.168.1.2:55055";
        assertTrue(Address.sameOrigin(pc + "/login", pc));
        assertFalse(Address.sameOrigin("http://192.168.1.2:55055.malo.example/", pc));
        assertFalse(Address.sameOrigin("http://192.168.1.2:55055@malo.example/", pc));
        assertFalse(Address.sameOrigin("http://192.168.1.20:55055/", pc));
    }

    @Test
    public void listsTheRestOfTheNetworkOnce() {
        List<String> all = Address.neighbours("192.168.1.20");
        assertEquals(253, all.size());
        assertEquals(253, all.stream().distinct().count());
        assertFalse(all.contains("192.168.1.20"));
        assertTrue(Address.neighbours("8.8.8.8").isEmpty());
    }

    @Test
    public void findsOnlyTheServerThatAnswersAsDartan() throws Exception {
        try (ServerSocket dartan = serve("{\"status\":\"ok\"}"); ServerSocket other = serve("hola")) {
            assertEquals("http://127.0.0.1:" + dartan.getLocalPort(), Finder.find(List.of("127.0.0.1"), dartan.getLocalPort()));
            assertNull(Finder.find(List.of("127.0.0.1"), other.getLocalPort()));
        }
    }

    private static ServerSocket serve(String body) throws Exception {
        ServerSocket server = new ServerSocket(0, 5, InetAddress.getByName("127.0.0.1"));
        Thread t = new Thread(() -> {
            while (!server.isClosed()) {
                try (Socket s = server.accept()) {
                    s.getInputStream().read(new byte[2048]);
                    s.getOutputStream().write(("HTTP/1.1 200 OK\r\nContent-Length: " + body.length() + "\r\nConnection: close\r\n\r\n" + body).getBytes());
                } catch (Exception e) {
                    return;
                }
            }
        });
        t.setDaemon(true);
        t.start();
        return server;
    }
}
