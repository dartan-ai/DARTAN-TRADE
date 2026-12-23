package com.dartan.trade;

import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** Busca en la wifi el PC que responde como Dartan Trade. */
final class Finder {
    private Finder() {}

    /** Devuelve el origen del primer PC que responde, o null. Tarda unos segundos: no usar en el hilo principal. */
    static String find(List<String> hosts, int port) {
        AtomicReference<String> found = new AtomicReference<>();
        ExecutorService pool = Executors.newFixedThreadPool(48);
        for (String host : hosts) {
            pool.execute(() -> {
                String origin = "http://" + host + ":" + port;
                if (found.get() == null && answers(origin)) found.compareAndSet(null, origin);
            });
        }
        pool.shutdown();
        try {
            for (int i = 0; i < 300 && found.get() == null; i++) if (pool.awaitTermination(100, TimeUnit.MILLISECONDS)) break;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
        pool.shutdownNow();
        return found.get();
    }

    static boolean answers(String origin) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(origin + "/api/health").openConnection();
            c.setConnectTimeout(2000);
            c.setReadTimeout(3000);
            c.setInstanceFollowRedirects(false);
            if (c.getResponseCode() != 200) return false;
            byte[] buffer = new byte[64];
            try (InputStream in = c.getInputStream()) {
                int n = in.read(buffer);
                return n > 0 && new String(buffer, 0, n, StandardCharsets.UTF_8).replace(" ", "").contains("\"status\":\"ok\"");
            }
        } catch (Exception e) {
            return false;
        } finally {
            if (c != null) c.disconnect();
        }
    }
}
