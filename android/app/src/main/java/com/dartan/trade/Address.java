package com.dartan.trade;

import java.net.URI;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Direcciones del PC. HTTP solo se admite con direcciones privadas, que no salen a Internet. */
final class Address {
    static final int PORT = 55055;

    private Address() {}

    /** Convierte lo que escribe la persona en un origen como http://192.168.1.20:55055, o null si no vale. */
    static String parse(String raw) {
        String text = raw == null ? "" : raw.trim().toLowerCase(Locale.ROOT);
        if (text.isEmpty()) return null;
        if (!text.contains("://")) text = "http://" + text;
        URI uri;
        try {
            uri = new URI(text);
        } catch (Exception e) {
            return null;
        }
        String host = uri.getHost();
        if (host == null || uri.getUserInfo() != null || uri.getPort() > 65535) return null;
        if ("https".equals(uri.getScheme())) return "https://" + host + (uri.getPort() > 0 ? ":" + uri.getPort() : "");
        if (!"http".equals(uri.getScheme()) || !isPrivate(host)) return null;
        return "http://" + host + ":" + (uri.getPort() > 0 ? uri.getPort() : PORT);
    }

    static boolean isPrivate(String host) {
        int[] p = octets(host);
        if (p == null) return false;
        return p[0] == 10
                || (p[0] == 172 && p[1] >= 16 && p[1] <= 31)
                || (p[0] == 192 && p[1] == 168)
                || (p[0] == 100 && p[1] >= 64 && p[1] <= 127); // redes privadas como Tailscale
    }

    /** Las otras 253 direcciones de la misma red /24, empezando por las más cercanas a la propia. */
    static List<String> neighbours(String own) {
        List<String> all = new ArrayList<>();
        int[] p = octets(own);
        if (p == null || !isPrivate(own)) return all;
        String prefix = p[0] + "." + p[1] + "." + p[2] + ".";
        for (int d = 1; d < 254; d++) {
            if (p[3] - d >= 1) all.add(prefix + (p[3] - d));
            if (p[3] + d <= 254) all.add(prefix + (p[3] + d));
        }
        return all;
    }

    /** Compara el origen exacto: http://pc:55055.otro.com no es http://pc:55055. */
    static boolean sameOrigin(String url, String origin) {
        return url != null && origin != null && (url.equals(origin) || url.startsWith(origin + "/"));
    }

    private static int[] octets(String host) {
        String[] parts = host.split("\\.", -1);
        if (parts.length != 4) return null;
        int[] out = new int[4];
        for (int i = 0; i < 4; i++) {
            if (!parts[i].matches("0|[1-9]\\d{0,2}")) return null;
            out[i] = Integer.parseInt(parts[i]);
            if (out[i] > 255) return null;
        }
        return out;
    }
}
