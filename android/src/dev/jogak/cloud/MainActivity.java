package dev.jogak.cloud;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipDescription;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.location.LocationManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PersistableBundle;
import android.os.PowerManager;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.webkit.ConsoleMessage;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.io.ByteArrayInputStream;
import java.util.Locale;

/** Local UI only. Dashboard requests and native credential access never share a bridge. */
public final class MainActivity extends Activity {
    private static final int PAPER = 0xfff4f8ff;
    private static final int WIFI_FOREGROUND = 401, WIFI_BACKGROUND = 402;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private WebView web;
    private TextView message;
    private AlertDialog dialog;
    private String loaded;
    private boolean resumed;
    private boolean continueWifiConsent;
    private boolean returnToPower;
    private boolean failed;
    private String preferred;
    private Button connectionButton, stopButton, archiveButton;
    private ArchiveDialog archives;
    @Override protected void onActivityResult(int request, int result, Intent data) {
        if (archives != null && archives.result(request,result,data)) return;
        super.onActivityResult(request,result,data);
    }

    private void languageFromDashboard(WebView view) {
        if (view != web || loaded == null || !loaded.equals(view.getUrl())) return;
        view.evaluateJavascript("document.documentElement.lang", value -> {
            if (isFinishing() || isDestroyed()) return;
            if ("\"ko\"".equals(value)) preferred="ko";
            else if ("\"en\"".equals(value)) preferred="en";
            else return;
            connectionButton.setText(t("접속 정보","Connections"));
            stopButton.setText(t("모두 종료","Stop all"));
            archiveButton.setText(t("백업·복원","Backup"));
            offerPowerSetup();
        });
    }

    private String t(String ko, String en) {
        Locale locale = getResources().getConfiguration().getLocales().get(0);
        return "ko".equals(preferred == null ? locale.getLanguage() : preferred) ? ko : en;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private Button action(LinearLayout bar, String title, int color, Runnable click) {
        Button button = new Button(this, null, android.R.attr.borderlessButtonStyle);
        button.setAllCaps(false);
        button.setText(title);
        button.setTextColor(color);
        button.setTextSize(14);
        button.setTypeface(Typeface.DEFAULT_BOLD);
        button.setOnClickListener(v -> click.run());
        bar.addView(button, new LinearLayout.LayoutParams(0, dp(52), 1));
        return button;
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(PAPER);
        root.setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        if (Build.VERSION.SDK_INT >= 30) getWindow().setDecorFitsSystemWindows(false);
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            v.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                         insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            return insets;
        });
        FrameLayout pages = new FrameLayout(this);
        root.addView(pages, new LinearLayout.LayoutParams(-1, 0, 1));
        web = new WebView(this);
        pages.addView(web);
        message = new TextView(this);
        message.setBackgroundColor(PAPER);
        message.setTextColor(0xff285abd);
        message.setPadding(dp(24), 0, dp(24), 0);
        message.setGravity(Gravity.CENTER);
        message.setOnClickListener(v -> { if (failed) startDashboard(); });
        pages.addView(message);

        LinearLayout bar = new LinearLayout(this);
        bar.setBackgroundColor(0xffffffff);
        connectionButton = action(bar, t("접속 정보", "Connections"), 0xff2457c7, this::chooseService);
        archives = new ArchiveDialog(this);
        archiveButton = action(bar, t("백업·복원","Backup"), 0xff2457c7,
            () -> archives.open(t("ko","en").equals("ko")));
        stopButton = action(bar, t("모두 종료", "Stop all"), 0xffb33039, this::confirmStop);
        root.addView(bar, new LinearLayout.LayoutParams(-1, -2));
        setContentView(root);
        startDashboard();
    }

    private void startDashboard() {
        failed = false;
        loaded = null;
        message.setVisibility(View.VISIBLE);
        message.setText(t("대시보드를 준비하고 있습니다…", "Starting the dashboard…"));
        try {
            startForegroundService(new Intent(this, CloudService.class));
            ui.removeCallbacks(timeout);
            ui.postDelayed(timeout, 30000);
            if (resumed) poll();
        } catch (RuntimeException ex) {
            showRetry();
        }
    }

    private final Runnable timeout = () -> {
        if (message.getVisibility() == View.VISIBLE) showRetry();
    };
    private final Runnable update = this::poll;

    private void showRetry() {
        failed = true;
        message.setText(t("대시보드에 연결하지 못했습니다. 눌러서 다시 시도하세요.",
                          "Dashboard unavailable. Tap to retry."));
        message.setVisibility(View.VISIBLE);
    }

    private void poll() {
        ui.removeCallbacks(update);
        if (!resumed || failed || isFinishing()) return;
        String url = CloudService.url;
        if (url != null && !url.equals(loaded)) {
            if (!loopback(url) || !Uri.parse(url).getEncodedPath().matches("/[a-f0-9]{64}/")) {
                showRetry();
                return;
            }
            loaded = url;
            showPage(web, url, true);
        } else if (loaded != null && url == null) {
            web.stopLoading();
            showRetry();
            return;
        }
        ui.postDelayed(update, loaded == null ? 200 : 1500);
    }

    private static boolean loopback(String url) {
        Uri u = Uri.parse(url);
        return "http".equals(u.getScheme()) && u.getPort() > 0 && u.getPort() <= 65535
            && ("127.0.0.1:" + u.getPort()).equals(u.getEncodedAuthority())
            && u.getEncodedPath() != null && u.getQuery() == null && u.getFragment() == null;
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void showPage(WebView view, String url, boolean dashboard) {
        view.setSaveEnabled(false);
        view.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        view.setBackgroundColor(PAPER);
        view.setOnLongClickListener(v -> true);
        WebSettings settings = view.getSettings();
        settings.setJavaScriptEnabled(dashboard);
        settings.setDomStorageEnabled(dashboard);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        view.setWebChromeClient(new WebChromeClient() {
            @Override public void onReceivedTitle(WebView view, String title) {
                if (dashboard) languageFromDashboard(view);
            }
            @Override public boolean onConsoleMessage(ConsoleMessage ignored) { return true; }
        });
        view.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                String target = r.getUrl().toString();
                if (target.equals(url)) return false;
                if (dashboard && r.isForMainFrame() && r.hasGesture() && !r.isRedirect()) {
                    previewNginx(target);
                }
                return true;
            }

            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                String target = r.getUrl().toString();
                if ((!dashboard || url.equals(CloudService.url)) && target.startsWith(url)) {
                    String path = target.substring(url.length());
                    if (path.isEmpty() && "GET".equals(r.getMethod())) return null;
                    if (dashboard && !r.isForMainFrame()) {
                        if ("GET".equals(r.getMethod()) && path.equals("status")) return null;
                        if ("POST".equals(r.getMethod())
                            && path.matches("studio/(open|poll|input|interrupt|close|list|read|write|delete|mkdir|rename|install|compose|probe|key)|(start|stop)/(nginx|redis|postgres|mysql)|boot/(on|off)|recovery/(network|ssh|watchdog|updates|browsers)/(on|off)|power/(mode|wake|trial)/(on|off)|wifi/(on|off|disable|invite/(view|control)|revoke)|share/(nginx|redis|postgres|mysql)/(on|off)")) return null;
                    }
                }
                return new WebResourceResponse("text/plain", "UTF-8", new ByteArrayInputStream(new byte[0]));
            }

            @Override public void onPageCommitVisible(WebView v, String current) {
                if (dashboard && url.equals(current) && url.equals(loaded) && !failed) {
                    ui.removeCallbacks(timeout);
                    message.setVisibility(View.GONE);
                    languageFromDashboard(v);
                }
            }

            @Override public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError error) {
                if (dashboard && r.isForMainFrame() && url.equals(loaded)) showRetry();
            }
        });
        view.loadUrl(url);
    }

    private String info(String name) {
        try { return CloudService.connectionInfo(name)
              .replace("User · 계정", t("계정","User"))
              .replace("Password · 비밀번호", t("비밀번호","Password")); }
        catch (Exception unavailable) { return null; }
    }

    private void previewNginx(String url) {
        if (!loopback(url) || !"/".equals(Uri.parse(url).getEncodedPath())) return;
        if (!url.equals(info("nginx"))) return;
        WebView preview = new WebView(this);
        dialog = new AlertDialog.Builder(this).setTitle("nginx").setView(preview)
            .setPositiveButton(t("닫기", "Close"), null).create();
        dialog.setOnDismissListener(d -> preview.destroy());
        dialog.show();
        showPage(preview, url, false);
    }

    private void chooseService() {
        String[] names = {"nginx", "redis", "postgres", "mysql"};
        String[] labels = {"nginx", "Redis", "PostgreSQL", "MySQL", wifiPermissionTitle(), powerTitle()};
        dialog = new AlertDialog.Builder(this).setTitle(t("접속 정보", "Connections"))
            .setItems(labels, (d, index) -> {
                if (index < names.length) showInfo(labels[index], info(names[index]));
                else if (index == names.length) wifiIdentification();
                else powerSetup();
            })
            .setNegativeButton(t("취소", "Cancel"), null).show();
    }

    private String powerTitle() {
        return t("24시간 서버 모드", "24-hour server mode");
    }

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused) offerPowerSetup();
    }

    private void offerPowerSetup() {
        if (!resumed || isFinishing() || !hasWindowFocus() || message.getVisibility() != View.GONE
                || (dialog != null && dialog.isShowing())) return;
        SharedPreferences prefs = getSharedPreferences("settings", MODE_PRIVATE);
        if (prefs.getBoolean("powerSetupSeen", false)) return;
        if (!prefs.getBoolean("powerMode", false)) powerSetup();
        prefs.edit().putBoolean("powerSetupSeen", true).apply();
    }

    private void powerSetup() {
        SharedPreferences prefs = getSharedPreferences("settings", MODE_PRIVATE);
        if (!prefs.getBoolean("powerMode", false)) {
            dialog = new AlertDialog.Builder(this).setTitle(powerTitle())
                .setMessage(t(
                    "화면을 꺼도 서버를 계속 쓰고 싶으세요? 전원이 연결되지 않은 상태에서 배터리가 10% 이하가 되면 nginx, Redis, PostgreSQL, MySQL을 멈춥니다. 전원을 연결하면 실행 중이던 서비스를 다시 시작합니다.\n\nAndroid 배터리 최적화 예외와 CPU 절전 방지는 각각 선택 사항입니다. 배터리가 더 빨리 닳을 수 있으며, Android가 여전히 앱을 중단할 수 있습니다.\n\n나중에도 접속 정보 → 24시간 서버 모드에서 설정할 수 있습니다.",
                    "Want to keep serving with the screen off? At 10% battery or less while unplugged, JogakCloud pauses nginx, Redis, PostgreSQL and MySQL. Plug in to resume the services that were running.\n\nA battery optimization exemption and keeping the CPU awake are separate options. They can drain the battery faster. Android can still stop the app.\n\nRevisit this under Connections → 24-hour server mode."))
                .setNegativeButton(t("나중에", "Not now"), null)
                .setPositiveButton(t("모드 켜기", "Enable mode"), (d, i) -> setPower("mode", true)).show();
            return;
        }
        boolean exempt = getSystemService(PowerManager.class).isIgnoringBatteryOptimizations(getPackageName());
        boolean wake = prefs.getBoolean("powerWake", false);
        String[] options = {
            exempt ? t("최적화 예외 적용됨 · 관리", "Exempt · Manage optimization")
                   : t("배터리 최적화 예외 요청", "Request battery exemption"),
            t("앱 배터리 설정", "App battery settings"),
            t("삼성 · 자동 절전 예외 앱", "Samsung · Never sleeping apps"),
            wake ? t("CPU 절전 방지 끄기", "Let the CPU sleep") : t("CPU 절전 방지 켜기", "Keep CPU awake"),
            t("서버 모드 끄기", "Disable server mode")
        };
        dialog = new AlertDialog.Builder(this).setTitle(powerTitle() + t(" · 켜짐", " · On"))
            .setItems(options, (d, index) -> {
                if (index == 0) batteryExemption(exempt);
                else if (index == 1) openPowerSettings(appDetails());
                else if (index == 2) samsungBatteryGuide();
                else if (index == 3 && wake) setPower("wake", false);
                else if (index == 3) confirmPowerChange(true);
                else confirmPowerChange(false);
            })
            .setNegativeButton(t("닫기", "Close"), null).show();
    }

    private void setPower(String option, boolean enable) {
        CloudService service = CloudService.current();
        if (service == null || !service.setting(new String[]{"power", option, enable ? "on" : "off"}, null, null)) {
            Toast.makeText(this, t("설정을 변경하지 못했습니다. 잠시 후 다시 시도하세요.",
                "Could not change this setting. Try again shortly."), Toast.LENGTH_LONG).show();
        } else if (enable || "wake".equals(option)) {
            powerSetup();
        } else {
            Toast.makeText(this, t("24시간 서버 모드를 껐습니다.", "24-hour server mode is off."), Toast.LENGTH_SHORT).show();
        }
    }

    private void confirmPowerChange(boolean wake) {
        dialog = new AlertDialog.Builder(this).setTitle(powerTitle())
            .setMessage(wake ? t(
                "화면이 꺼져도 CPU가 절전 상태로 들어가지 않도록 요청합니다. 배터리 소모와 발열이 크게 늘 수 있습니다. CPU 절전 방지를 켤까요?",
                "Keep the CPU awake when the screen is off? This can significantly increase battery use and heat.")
                : t("서버 모드를 끄면 10% 배터리 보호와 CPU 절전 방지가 꺼지고 진행 중인 시험이 취소됩니다. 전원이 연결되지 않아도 일시 중지된 서비스가 다시 시작됩니다. Android에서 직접 변경한 배터리 설정은 유지됩니다.",
                    "Disabling this mode turns off the 10% battery safeguard and CPU wake lock, cancels any active test and resumes paused services even on battery. Android battery settings you changed stay in effect."))
            .setNegativeButton(t("취소", "Cancel"), (d, i) -> powerSetup())
            .setPositiveButton(wake ? t("켜기", "Enable") : t("끄기", "Disable"),
                (d, i) -> setPower(wake ? "wake" : "mode", wake)).show();
    }

    private Intent appDetails() {
        return new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", getPackageName(), null));
    }

    // Android controls exemptions. Opening the system prompt always requires a separate tap.
    private void batteryExemption(boolean exempt) {
        Intent list = new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS);
        if (exempt) {
            openPowerSettings(list, appDetails());
            return;
        }
        dialog = new AlertDialog.Builder(this).setTitle(t("배터리 최적화 예외", "Battery optimization exemption"))
            .setMessage(t(
                "화면이 꺼져 있을 때 Android가 서버의 네트워크 사용을 제한할 수 있습니다. 예외를 허용하면 배터리 사용량이 늘어날 수 있습니다. 확인 창 대신 목록이 열리면 JogakCloud를 선택하세요.",
                "Android may restrict server network access while the screen is off. An exemption can increase battery use. If a list opens instead of a prompt, select JogakCloud."))
            .setNegativeButton(t("취소", "Cancel"), (d, i) -> powerSetup())
            .setPositiveButton(t("예외 요청", "Request exemption"), (d, i) ->
                openPowerSettings(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                    Uri.fromParts("package", getPackageName(), null)), list, appDetails())).show();
    }

    private void samsungBatteryGuide() {
        dialog = new AlertDialog.Builder(this).setTitle(t("삼성 · 자동 절전 예외 앱", "Samsung · Never sleeping apps"))
            .setMessage(t(
                "설정 → 배터리 → 백그라운드 앱 사용 제한 → 자동 절전 예외 앱에서 +를 눌러 JogakCloud를 추가하세요. 일부 기기에서는 디바이스 케어 아래에 배터리 메뉴가 있습니다.",
                "In Settings → Battery → Background usage limits → Never sleeping apps, tap + and add JogakCloud. On some phones, Battery is under Device care."))
            .setNegativeButton(t("돌아가기", "Back"), (d, i) -> powerSetup())
            .setPositiveButton(t("배터리 설정", "Battery settings"), (d, i) ->
                openPowerSettings(new Intent(Intent.ACTION_POWER_USAGE_SUMMARY))).show();
    }

    private void openPowerSettings(Intent... links) {
        for (int i = 0; i <= links.length; i++) {
            try {
                startActivity(i < links.length ? links[i] : new Intent(Settings.ACTION_SETTINGS));
                returnToPower = true;
                return;
            } catch (android.content.ActivityNotFoundException | SecurityException unavailable) {
                // Some vendors omit the targeted Settings activity.
            }
        }
        Toast.makeText(this, t("Android 설정을 직접 열어 주세요.", "Open Android Settings manually."), Toast.LENGTH_LONG).show();
    }

    private String wifiPermissionTitle() {
        return t("Wi-Fi 식별 권한", "Wi-Fi identification");
    }

    private void openWifiSettings(boolean location) {
        Intent intent = location ? new Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS)
            : appDetails();
        try {
            startActivity(intent);
        } catch (android.content.ActivityNotFoundException | SecurityException unavailable) {
            Toast.makeText(this, t("Android 설정을 직접 열어 주세요.", "Open Android Settings manually."), Toast.LENGTH_LONG).show();
        }
    }

    // Only the native Connections menu and a successful permission request can reach this flow.
    private void wifiIdentification() {
        String why = t(
            "JogakCloud는 백그라운드에서도 위치 권한으로 Wi-Fi 공유기를 식별해 사용자가 켜 둔 대시보드 공유와 SSH만 자동 복구합니다. Wi-Fi 식별 정보는 해시만 저장하며 GPS 좌표는 읽지 않습니다. 거절해도 폰 안의 서버는 사용할 수 있습니다.",
            "JogakCloud uses location permission in the background to recognize your Wi-Fi access point and resume only dashboard sharing or SSH you enabled. It stores only a hash of the Wi-Fi identity and never reads GPS coordinates. Local services work if you decline.");
        String guide = t("앱으로 돌아와 대시보드 설정에서 원하는 자동 복구 항목을 켜세요.",
            "Return to dashboard settings in the app and enable the recovery options you want.");
        AlertDialog.Builder prompt = new AlertDialog.Builder(this).setTitle(wifiPermissionTitle())
            .setNegativeButton(t("나중에", "Not now"), null);
        String step;
        if (WifiTrust.permitted(this)) {
            step = t("Wi-Fi 식별 권한이 있습니다. ", "Wi-Fi identification is permitted. ") + guide;
            prompt.setNegativeButton(t("닫기", "Close"), null);
        } else if (!getSystemService(LocationManager.class).isLocationEnabled()) {
            step = t("Android 위치 기능을 켠 다음 앱으로 돌아와 접속 정보 → Wi-Fi 식별 권한을 다시 누르세요.",
                "Turn on device location, then return to Connections → Wi-Fi identification in the app.");
            prompt.setPositiveButton(t("위치 설정", "Location settings"), (d, i) -> openWifiSettings(true));
        } else if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) {
            step = t("먼저 앱 사용 중 위치 권한을 허용하세요. 선택할 수 있으면 ‘정확한 위치’를 고르세요. 다음 단계에서 백그라운드 권한을 별도로 안내합니다.",
                "First allow location while using the app. Select Precise if available. Background access is a separate step.");
            prompt.setPositiveButton(t("계속", "Continue"), (d, i) -> requestPermissions(new String[]{
                Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.ACCESS_FINE_LOCATION}, WIFI_FOREGROUND))
                .setNeutralButton(t("앱 설정", "App settings"), (d, i) -> openWifiSettings(false));
        } else if (Build.VERSION.SDK_INT >= 30) {
            step = t("앱 설정에서 권한 → 위치 → 항상 허용을 선택하세요. ‘정확한 위치 사용’이 있으면 켜세요. ",
                "In App settings, choose Permissions → Location → Allow all the time. Enable Use precise location if available. ") + guide;
            prompt.setPositiveButton(t("앱 설정", "App settings"), (d, i) -> openWifiSettings(false));
        } else {
            step = t("백그라운드에서도 공유기를 식별하려면 위치 권한을 ‘항상 허용’으로 변경하세요.",
                "Choose Allow all the time to recognize your access point in the background.");
            prompt.setPositiveButton(t("계속", "Continue"), (d, i) -> requestPermissions(
                new String[]{Manifest.permission.ACCESS_BACKGROUND_LOCATION}, WIFI_BACKGROUND))
                .setNeutralButton(t("앱 설정", "App settings"), (d, i) -> openWifiSettings(false));
        }
        dialog = prompt.setMessage(why + "\n\n" + step).show();
    }

    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(request, permissions, results);
        if (request != WIFI_FOREGROUND && request != WIFI_BACKGROUND) return;
        String needed = request == WIFI_FOREGROUND ? Manifest.permission.ACCESS_FINE_LOCATION
            : Manifest.permission.ACCESS_BACKGROUND_LOCATION;
        if (results.length == 0 || checkSelfPermission(needed) != PackageManager.PERMISSION_GRANTED) {
            Toast.makeText(this, t("로컬 서버는 계속 사용할 수 있습니다. 권한은 앱 설정에서 변경할 수 있습니다.",
                "Local services still work. You can change permissions in App settings."), Toast.LENGTH_LONG).show();
        } else if (resumed) {
            wifiIdentification();
        } else {
            continueWifiConsent = true;
        }
    }

    private void showInfo(String title, String text) {
        if (text == null || text.isEmpty()) {
            Toast.makeText(this, t("서비스를 먼저 시작하세요.", "Start this service first."), Toast.LENGTH_SHORT).show();
            return;
        }
        AlertDialog.Builder details = new AlertDialog.Builder(this).setTitle(title).setMessage(text)
            .setNegativeButton(t("닫기", "Close"), null)
            .setPositiveButton(t("전체 복사", "Copy all"), (d, i) -> copy(text));
        String password = text.substring(text.lastIndexOf('\n') + 1);
        if (password.matches("[a-f0-9]{64}")) {
            details.setNeutralButton(t("비밀번호 복사", "Copy password"), (d, i) -> copy(password));
        }
        dialog = details.create();
        dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        dialog.show();
        TextView content = dialog.findViewById(android.R.id.message);
        if (content != null) {
            content.setTypeface(Typeface.MONOSPACE);
            content.setTextSize(14);
            content.setSaveEnabled(false);
            content.setImportantForContentCapture(View.IMPORTANT_FOR_CONTENT_CAPTURE_NO);
        }
    }

    private void copy(String text) {
        ClipData clip = ClipData.newPlainText("JogakCloud", text);
        PersistableBundle extras = new PersistableBundle();
        extras.putBoolean(ClipDescription.EXTRA_IS_SENSITIVE, true);
        clip.getDescription().setExtras(extras);
        getSystemService(ClipboardManager.class).setPrimaryClip(clip);
        if (Build.VERSION.SDK_INT < 33) {
            Toast.makeText(this, t("접속 정보를 복사했습니다.", "Connection details copied."), Toast.LENGTH_SHORT).show();
        }
    }

    private void confirmStop() {
        dialog = new AlertDialog.Builder(this).setTitle(t("모두 종료", "Stop all"))
            .setMessage(t("JogakCloud에서 실행 중인 서비스와 대시보드를 모두 종료할까요?",
                          "Stop all JogakCloud services and the dashboard?"))
            .setNegativeButton(t("취소", "Cancel"), null)
            .setPositiveButton(t("종료", "Stop"), (d, i) -> {
                startService(new Intent(this, CloudService.class).setAction(CloudService.STOP));
                finish();
            }).show();
    }

    @Override protected void onResume() {
        super.onResume();
        resumed = true;
        web.onResume();
        poll();
        if (continueWifiConsent) {
            continueWifiConsent = false;
            wifiIdentification();
        } else if (returnToPower) {
            returnToPower = false;
            powerSetup();
        }
    }

    @Override protected void onPause() {
        resumed = false;
        ui.removeCallbacks(update);
        if (dialog != null) {
            dialog.dismiss();
            dialog = null;
        }
        web.onPause();
        if(archives!=null)archives.dismiss();
        super.onPause();
    }

    @Override protected void onDestroy() {
        ui.removeCallbacksAndMessages(null);
        ((FrameLayout) web.getParent()).removeView(web);
        web.stopLoading();
        web.destroy();
        super.onDestroy();
    }
}
