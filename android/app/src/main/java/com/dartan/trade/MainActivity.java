package com.dartan.trade;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Insets;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.view.View;
import android.view.WindowInsets;
import android.view.inputmethod.EditorInfo;
import android.webkit.CookieManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.URLUtil;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.TextView;
import android.widget.Toast;
import java.net.Inet4Address;
import java.util.concurrent.Executors;

/** Muestra la aplicación que sirve el PC. Todo el análisis y los datos siguen en el PC. */
public class MainActivity extends Activity {
    private static final String ORIGIN = "origin";
    private static final String CRASHED = "crashed";
    private SharedPreferences prefs;
    private WebView web;
    private View setup, offline;
    private Button search;
    private EditText address;
    private TextView message;
    private String origin;
    private boolean failed, crashed;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        setContentView(R.layout.main);
        prefs = getSharedPreferences("dartan", MODE_PRIVATE);
        web = findViewById(R.id.web);
        setup = findViewById(R.id.setup);
        offline = findViewById(R.id.offline);
        search = findViewById(R.id.search);
        address = findViewById(R.id.address);
        message = findViewById(R.id.message);
        respectSystemBars();
        configureWeb();

        search.setOnClickListener(v -> searchPc());
        findViewById(R.id.connect).setOnClickListener(v -> connectTyped());
        address.setOnEditorActionListener((v, action, e) -> {
            if (action != EditorInfo.IME_ACTION_GO) return false;
            connectTyped();
            return true;
        });
        findViewById(R.id.retry).setOnClickListener(v -> open());
        findViewById(R.id.change).setOnClickListener(v -> {
            show(setup);
            searchPc();
        });

        origin = prefs.getString(ORIGIN, null);
        if (origin == null) show(setup);
        else if (crashed = state != null && state.getBoolean(CRASHED)) showOffline(R.string.crashed_title, R.string.crashed_text);
        else if (state == null || web.restoreState(state) == null) open();
        else show(web);
    }

    private void show(View visible) {
        for (View v : new View[] {web, setup, offline}) v.setVisibility(v == visible ? View.VISIBLE : View.GONE);
    }

    private void open() {
        failed = crashed = false;
        show(web);
        web.loadUrl(origin + "/");
    }

    private void connect(String found) {
        origin = found;
        prefs.edit().putString(ORIGIN, found).apply();
        message.setText("");
        open();
        web.clearHistory();
    }

    private void connectTyped() {
        String typed = Address.parse(address.getText().toString());
        if (typed == null) message.setText(R.string.bad_address);
        else connect(typed);
    }

    private void searchPc() {
        String own = wifiAddress();
        if (own == null) {
            message.setText(R.string.no_wifi);
            return;
        }
        message.setText("");
        search.setEnabled(false);
        search.setText(R.string.searching);
        Executors.newSingleThreadExecutor().execute(() -> {
            String found = Finder.find(Address.neighbours(own), Address.PORT);
            runOnUiThread(() -> {
                if (isDestroyed()) return;
                search.setEnabled(true);
                search.setText(R.string.search);
                if (found == null) message.setText(R.string.not_found);
                else {
                    Toast.makeText(this, getString(R.string.found, Uri.parse(found).getHost()), Toast.LENGTH_SHORT).show();
                    connect(found);
                }
            });
        });
    }

    private String wifiAddress() {
        ConnectivityManager cm = getSystemService(ConnectivityManager.class);
        for (Network n : cm.getAllNetworks()) {
            NetworkCapabilities c = cm.getNetworkCapabilities(n);
            LinkProperties l = cm.getLinkProperties(n);
            if (c == null || l == null || !c.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) continue;
            for (LinkAddress a : l.getLinkAddresses()) {
                if (a.getAddress() instanceof Inet4Address && Address.isPrivate(a.getAddress().getHostAddress())) return a.getAddress().getHostAddress();
            }
        }
        return null;
    }

    /** Deja libre la zona de la barra de estado, los gestos y el teclado. */
    private void respectSystemBars() {
        findViewById(R.id.root).setOnApplyWindowInsetsListener((v, insets) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                Insets i = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(i.left, i.top, i.right, i.bottom);
                return WindowInsets.CONSUMED;
            }
            v.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(), insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            return insets.consumeSystemWindowInsets();
        });
    }

    @SuppressLint("SetJavaScriptEnabled") // La interfaz es una aplicación web y solo se carga la del PC elegido.
    private void configureWeb() {
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        web.setBackgroundColor(getColor(R.color.ground));
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                if (Address.sameOrigin(r.getUrl().toString(), origin)) return false;
                if (r.hasGesture()) openOutside(r.getUrl());
                return true;
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame()) showOffline(R.string.offline_title, R.string.offline_text);
            }

            @Override
            public void onReceivedHttpError(WebView v, WebResourceRequest r, WebResourceResponse e) {
                if (r.isForMainFrame() && e.getStatusCode() >= 500) showOffline(R.string.offline_title, R.string.offline_text);
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                CookieManager.getInstance().flush();
            }

            @Override
            public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
                // Tras un fallo se espera a «Reintentar»: volver a cargar sola podría repetirlo sin fin.
                failed = true;
                crashed = d.didCrash();
                recreate();
                return true;
            }
        });
        web.setDownloadListener((url, agent, disposition, type, length) -> {
            if (!Address.sameOrigin(url, origin)) return;
            DownloadManager.Request r = new DownloadManager.Request(Uri.parse(url));
            String cookie = CookieManager.getInstance().getCookie(url);
            if (cookie != null) r.addRequestHeader("Cookie", cookie);
            r.setMimeType(type);
            r.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            String name = URLUtil.guessFileName(url, disposition, type);
            if (Build.VERSION.SDK_INT >= 29) r.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name);
            else r.setDestinationInExternalFilesDir(this, Environment.DIRECTORY_DOWNLOADS, name);
            getSystemService(DownloadManager.class).enqueue(r);
            Toast.makeText(this, R.string.downloading, Toast.LENGTH_LONG).show();
        });
    }

    private void showOffline(int title, int text) {
        failed = true;
        ((TextView) findViewById(R.id.offline_title)).setText(title);
        ((TextView) findViewById(R.id.offline_text)).setText(getString(text, origin));
        show(offline);
    }

    private void openOutside(Uri uri) {
        String scheme = uri.getScheme();
        if (!"https".equals(scheme) && !"http".equals(scheme)) return;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, uri));
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, R.string.no_app, Toast.LENGTH_SHORT).show();
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        out.putBoolean(CRASHED, crashed);
        if (!failed && origin != null) web.saveState(out);
    }

    @Override
    protected void onPause() {
        super.onPause();
        web.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
    }

    @Override
    protected void onDestroy() {
        web.destroy();
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        if (web.getVisibility() == View.VISIBLE && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }
}
