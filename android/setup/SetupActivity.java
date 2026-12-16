package dev.jogak.cloud.setup;

import android.app.Activity;
import android.content.ClipData;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.content.pm.Signature;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.lang.ref.WeakReference;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.util.Arrays;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Download only on request. Verification never grants permission to install silently. */
public final class SetupActivity extends Activity {
    private static final String APP = "dev.jogak.cloud";
    private static final int REQUEST_INSTALL = 81;
    private static final int INK = 0xff13294e, BLUE = 0xff215acd, MUTED = 0xff506581;
    private static final int PAPER = 0xfff3f7ff, WHITE = 0xffffffff, SUCCESS = 0xff067665;
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final ExecutorService WORK = Executors.newSingleThreadExecutor();

    // The job survives rotation. Only the resumed screen can present a system prompt.
    private enum Stage { START, FETCH, CHECK, READY, DONE, CONFLICT, NEWER, UNSUPPORTED, FAILED }
    private static Stage stage = Stage.START;
    private static WeakReference<SetupActivity> active = new WeakReference<>(null);
    private static volatile boolean cancel;
    private static long current, total;
    private static String source = "";
    private static boolean promptFailed;
    private boolean ko;
    private Button language, action;
    private TextView step, heading, message, detail, hint;
    private ProgressBar progress;

    private static PackageInfo self(Context context) {
        try {
            return context.getPackageManager().getPackageInfo(context.getPackageName(),
                    PackageManager.GET_SIGNING_CERTIFICATES);
        } catch (PackageManager.NameNotFoundException missing) {
            throw new IllegalStateException(missing);
        }
    }

    private static boolean trusted(PackageInfo app, PackageInfo setup) {
        if (app == null || !APP.equals(app.packageName) || app.signingInfo == null ||
                setup.signingInfo == null || app.applicationInfo == null ||
                (app.applicationInfo.flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0) return false;
        Signature[] ours = setup.signingInfo.getApkContentsSigners();
        return ours != null && ours.length == 1 &&
                Arrays.equals(ours, app.signingInfo.getApkContentsSigners());
    }

    private static boolean sameRelease(PackageInfo app, PackageInfo setup) {
        return app.getLongVersionCode() == setup.getLongVersionCode()
                && setup.versionName != null && setup.versionName.equals(app.versionName);
    }

    private Stage installed() {
        try {
            PackageInfo existing = getPackageManager().getPackageInfo(APP, PackageManager.GET_SIGNING_CERTIFICATES);
            PackageInfo setup = self(this);
            if (!trusted(existing, setup)) return Stage.CONFLICT;
            if (sameRelease(existing, setup)) return Stage.DONE;
            if (existing.getLongVersionCode() >= setup.getLongVersionCode()) return Stage.NEWER;
        } catch (PackageManager.NameNotFoundException missing) {
            // New install.
        }
        return null;
    }

    private static void cleanup(File dir) {
        File apk = new File(dir, PackageProvider.NAME);
        if (Files.isRegularFile(apk.toPath(), LinkOption.NOFOLLOW_LINKS)) apk.delete();
        File cache = new File(dir, "packages");
        if (!Files.isDirectory(cache.toPath(), LinkOption.NOFOLLOW_LINKS)) return;
        File[] files = cache.listFiles();
        if (files != null) for (File file : files) {
            String name = file.getName();
            if ((name.endsWith(".part") || name.endsWith(".pkg")) &&
                    Files.isRegularFile(file.toPath(), LinkOption.NOFOLLOW_LINKS)) file.delete();
        }
        cache.delete();
    }

    private boolean reconcile() {
        Stage target = installed();
        if (target == Stage.DONE && stage != Stage.DONE) {
            File dir = getFilesDir();
            WORK.execute(() -> cleanup(dir));
        }
        if (target != null) stage = target;
        else if (stage == Stage.DONE || stage == Stage.CONFLICT || stage == Stage.NEWER)
            stage = Stage.START;
        return target != null;
    }

    private static boolean working() { return stage == Stage.FETCH || stage == Stage.CHECK; }

    private static final class Progress implements Provision.Progress {
        private long last;
        @Override public void update(long done, long size, String name) throws IOException {
            if (cancel) throw new IOException("Cancelled");
            long now = SystemClock.elapsedRealtime();
            if (now - last < 200 && done < size) return;
            last = now;
            MAIN.post(() -> {
                current = done;
                total = size;
                source = name;
                SetupActivity screen = active.get();
                if (screen != null) screen.render();
            });
        }
    }

    private static void run(Context app, boolean download, boolean install) {
        File dir = app.getFilesDir();
        File apk = new File(dir, PackageProvider.NAME);
        boolean valid = false;
        try {
            if (download) {
                try (InputStream plan = app.getAssets().open("plan.bin");
                     InputStream template = app.getAssets().open("template.bin")) {
                    if (!apk.equals(Provision.assemble(dir, plan, template, new Progress())))
                        throw new IOException("Unexpected file");
                }
                MAIN.post(() -> {
                    stage = Stage.CHECK;
                    SetupActivity screen = active.get();
                    if (screen != null) screen.render();
                });
            }
            if (!Files.isRegularFile(apk.toPath(), LinkOption.NOFOLLOW_LINKS))
                throw new IOException("No package");
            try (InputStream plan = app.getAssets().open("plan.bin")) {
                Provision.verify(apk, plan);
            }
            PackageInfo info = app.getPackageManager().getPackageArchiveInfo(
                    apk.getAbsolutePath(), PackageManager.GET_SIGNING_CERTIFICATES);
            PackageInfo setup = self(app);
            valid = trusted(info, setup) && sameRelease(info, setup);
        } catch (IOException | RuntimeException unavailable) {
            // Do not expose URLs, storage paths or stack traces in the setup UI.
        }
        if (!valid && !cancel) apk.delete();
        boolean passed = valid;
        MAIN.post(() -> {
            stage = cancel ? Stage.START : passed ? Stage.READY : Stage.FAILED;
            SetupActivity screen = active.get();
            if (screen == null) return;
            screen.reconcile();
            if (install && stage == Stage.READY && screen.allowed()) screen.openInstaller();
            screen.render();
        });
    }

    private void begin(boolean download, boolean install) {
        if (working() || reconcile()) { render(); return; }
        Context app = getApplicationContext();
        cancel = promptFailed = false;
        current = total = 0;
        source = "";
        stage = download ? Stage.FETCH : Stage.CHECK;
        render();
        WORK.execute(() -> run(app, download, install));
    }

    private boolean allowed() { return getPackageManager().canRequestPackageInstalls(); }

    // A browser or another third-party APK viewer must never receive the grant.
    private Intent systemHandler(Intent request, boolean installer) {
        PackageManager pm = getPackageManager();
        for (ResolveInfo candidate : pm.queryIntentActivities(request,
                PackageManager.MATCH_SYSTEM_ONLY | PackageManager.MATCH_DEFAULT_ONLY)) {
            ActivityInfo a = candidate.activityInfo;
            if (a == null || !a.exported || (a.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) == 0)
                continue;
            if (installer && pm.checkPermission("android.permission.INSTALL_PACKAGES", a.packageName)
                    != PackageManager.PERMISSION_GRANTED) continue;
            return request.setClassName(a.packageName, a.name);
        }
        throw new android.content.ActivityNotFoundException();
    }

    private void openInstaller() {
        Intent view = new Intent(Intent.ACTION_VIEW)
                .setDataAndType(PackageProvider.URI, PackageProvider.MIME)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                .putExtra(Intent.EXTRA_RETURN_RESULT, true);
        view.setClipData(ClipData.newRawUri(PackageProvider.NAME, PackageProvider.URI));
        try {
            startActivityForResult(systemHandler(view, true), REQUEST_INSTALL);
        } catch (RuntimeException unavailable) {
            promptFailed = true;
        }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == REQUEST_INSTALL) {
            revokeUriPermission(PackageProvider.URI, Intent.FLAG_GRANT_READ_URI_PERMISSION);
            // Recheck the installed identity on resume, including when an OEM omits the result.
            promptFailed = result != RESULT_OK;
        }
    }

    private void act() {
        promptFailed = false;
        if (stage == Stage.FETCH) { cancel = true; render(); return; }
        if (working()) return;
        try {
            if (reconcile()) {
                if (stage == Stage.DONE)
                    startActivity(new Intent().setClassName(APP, APP + ".MainActivity"));
            } else if (stage == Stage.READY) {
                if (allowed()) begin(false, true);
                else startActivity(systemHandler(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:" + getPackageName())), false));
            } else if (stage == Stage.START || stage == Stage.FAILED) {
                begin(true, false);
            }
        } catch (RuntimeException unavailable) {
            promptFailed = true;
        }
        render();
    }

    @Override protected void onResume() {
        super.onResume();
        active = new WeakReference<>(this);
        if (!working() && !reconcile()) {
            if (!Arrays.asList(Build.SUPPORTED_ABIS).contains("arm64-v8a")) stage = Stage.UNSUPPORTED;
            else if (stage == Stage.START && new File(getFilesDir(), PackageProvider.NAME).isFile())
                begin(false, false); // Process restart. No network and no automatic install.
        }
        render();
    }

    @Override protected void onPause() {
        if (active.get() == this) active.clear();
        super.onPause();
    }

    private String t(String korean, String english) { return ko ? korean : english; }

    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }

    private GradientDrawable box(int start, int end, int radius) {
        GradientDrawable result = new GradientDrawable(GradientDrawable.Orientation.TL_BR, new int[]{start, end});
        result.setCornerRadius(dp(radius));
        return result;
    }

    private void add(LinearLayout parent, View child, int gap) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.topMargin = dp(gap);
        parent.addView(child, params);
    }

    private TextView text(LinearLayout parent, int size, int color, boolean bold, int gap) {
        TextView label = new TextView(this);
        label.setTextColor(color);
        label.setTextSize(size);
        label.setLineSpacing(dp(2), 1f);
        if (bold) label.setTypeface(Typeface.DEFAULT_BOLD);
        add(parent, label, gap);
        return label;
    }

    private Button button(int background, int color) {
        Button b = new Button(this, null, android.R.attr.borderlessButtonStyle);
        b.setAllCaps(false);
        b.setTextColor(color);
        b.setTextSize(15);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setPadding(dp(12), dp(10), dp(12), dp(10));
        b.setMinHeight(dp(48));
        b.setFilterTouchesWhenObscured(true);
        b.setBackground(new RippleDrawable(ColorStateList.valueOf(0x33275091),
                box(background, background, 14), null));
        return b;
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        ko = getPreferences(MODE_PRIVATE).getBoolean("ko",
                "ko".equals(getResources().getConfiguration().getLocales().get(0).getLanguage()));
        ScrollView root = new ScrollView(this);
        root.setFillViewport(true);
        root.setBackgroundColor(PAPER);
        root.setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        if (Build.VERSION.SDK_INT >= 30) getWindow().setDecorFitsSystemWindows(false);
        root.setOnApplyWindowInsetsListener((v, i) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets safe = i.getInsets(
                        WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                v.setPadding(safe.left, safe.top, safe.right, safe.bottom);
            } else {
                v.setPadding(i.getSystemWindowInsetLeft(), i.getSystemWindowInsetTop(),
                        i.getSystemWindowInsetRight(), i.getSystemWindowInsetBottom());
            }
            return i;
        });

        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        int side = dp(Math.max(18, (getResources().getConfiguration().screenWidthDp - 520) / 2));
        column.setPadding(side, dp(16), side, dp(24));
        root.addView(column);
        LinearLayout bar = new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        add(column, bar, 0);
        ImageView cloud = new ImageView(this);
        cloud.setImageResource(R.drawable.cloud);
        bar.addView(cloud, dp(38), dp(38));
        TextView brand = text(bar, 18, INK, true, 0);
        brand.setPadding(dp(8), 0, 0, 0);
        brand.setText("JogakCloud");
        brand.setLayoutParams(new LinearLayout.LayoutParams(0, -2, 1));
        language = button(0xffe3eeff, BLUE);
        language.setOnClickListener(v -> {
            ko = !ko;
            getPreferences(MODE_PRIVATE).edit().putBoolean("ko", ko).apply();
            render();
        });
        bar.addView(language, -2, -2);

        LinearLayout hero = new LinearLayout(this);
        hero.setOrientation(LinearLayout.VERTICAL);
        hero.setPadding(dp(22), dp(21), dp(22), dp(23));
        hero.setBackground(box(0xff122c55, 0xff2258bd, 22));
        add(column, hero, 20);
        step = text(hero, 13, 0xffb6dcff, true, 0);
        heading = text(hero, 25, WHITE, true, 8);
        message = text(hero, 15, 0xffe0edff, false, 10);

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(20), dp(21), dp(20), dp(20));
        card.setBackground(box(WHITE, WHITE, 22));
        add(column, card, 14);
        detail = text(card, 17, INK, true, 0);
        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setMax(1000);
        progress.setProgressTintList(ColorStateList.valueOf(BLUE));
        progress.setIndeterminateTintList(ColorStateList.valueOf(BLUE));
        add(card, progress, 10);
        hint = text(card, 15, MUTED, false, 10);
        action = button(BLUE, WHITE);
        action.setOnClickListener(v -> act());
        add(card, action, 18);
        TextView footer = text(column, 13, MUTED, false, 18);
        footer.setGravity(Gravity.CENTER);
        footer.setText("JogakCloud Setup  ·  " + self(this).versionName + "  ·  ARM64");
        setContentView(root);
    }

    private void show(int number, String title, String intro, String info, String help, String cta) {
        language.setText(t("English", "한국어"));
        step.setText(t("설치 ", "STEP ") + number + " / 3");
        heading.setText(title);
        message.setText(intro);
        detail.setText(info);
        detail.setTextColor(stage == Stage.DONE || stage == Stage.READY ? SUCCESS : INK);
        hint.setText(help);
        action.setVisibility(cta == null ? View.GONE : View.VISIBLE);
        action.setText(cta);
        progress.setVisibility(working() ? View.VISIBLE : View.GONE);
        boolean determinate = stage == Stage.FETCH && total > 0 && current < total;
        progress.setIndeterminate(!determinate);
        if (determinate) progress.setProgress((int)(1000d * current / total));
        getWindow().getDecorView().setKeepScreenOn(working());
    }

    private void render() {
        String size = t("약 473 MB 다운로드", "About 473 MB to download");
        String space = t("Wi-Fi 연결과 3 GB 이상의 여유 공간을 권장합니다.",
                "Use Wi-Fi and allow 3 GB of free space.");
        switch (stage) {
            case START:
                show(1, t("폰에 서버 설치하기", "Set up a server on your phone"),
                        t("컴퓨터 없이 nginx, Redis, PostgreSQL, MySQL과 SSH를 사용할 수 있습니다.",
                          "Run nginx, Redis, PostgreSQL, MySQL and SSH without a computer."),
                        size, space + "\n\n" +
                        t("아래 버튼을 누르면 원본 배포처에서 구성요소를 받아 이 폰에서 APK를 만듭니다. 파일과 서명을 확인한 후 설치 여부를 다시 묻습니다.",
                          "Tap below to download components from their publishers and assemble the APK on this phone. After checking the file and signature, Setup will ask you to confirm installation."),
                        t("다운로드 시작", "Start download"));
                break;
            case FETCH:
            case CHECK:
                boolean check = stage == Stage.CHECK;
                boolean assemble = !check && total > 0 && current >= total;
                String amount = total > 0 ? String.format(Locale.ROOT, "%.1f / %.1f MiB", current / 1048576d, total / 1048576d) : size;
                show(check ? 2 : 1, cancel ? t("취소하는 중", "Cancelling") :
                        check ? t("앱 확인 중", "Verifying the app") :
                        assemble ? t("APK 준비 중", "Assembling the APK") : t("구성요소 받는 중", "Downloading components"),
                        t("완료될 때까지 이 화면을 열어 두세요.", "Keep this screen open until this step finishes."),
                        check ? t("SHA-256 및 앱 서명", "SHA-256 and signing certificate") : amount,
                        check || assemble ? t("몇 분이 걸릴 수 있습니다.", "This can take a few minutes.") :
                        source == null || source.isEmpty() ? space : source,
                        check || cancel ? null : t("취소", "Cancel"));
                break;
            case READY:
                boolean permission = allowed();
                show(2, t("설치 준비 완료", "Ready to install"),
                        t("앱 파일과 서명을 확인했습니다. Android에서 설치를 최종 승인하세요.",
                          "File and signature verified. Confirm installation in Android."),
                        "JogakCloud  ·  " + self(this).versionName,
                        (promptFailed ? t("설치가 완료되지 않았습니다. 다시 시도하세요.\n\n",
                                "Installation did not finish. Try again.\n\n") : "") +
                        (permission ? t("설치할 앱은 dev.jogak.cloud입니다.", "The app ID is dev.jogak.cloud.") :
                         t("설정에서 JogakCloud Setup에만 ‘이 출처 허용’을 켠 다음 이 화면으로 돌아오세요.",
                           "Allow installs from JogakCloud Setup in Android settings, then return here.")),
                        permission ? t("JogakCloud 설치", "Install JogakCloud") : t("설치 권한 설정", "Open install settings"));
                break;
            case DONE:
                show(3, t("설치 완료", "Installation complete"),
                        t("JogakCloud에서 실행할 서버를 선택하세요.", "Open JogakCloud and start a service."),
                        t("서버 앱은 따로 설치됩니다", "JogakCloud is a separate app"),
                        t("이제 JogakCloud Setup의 설치 권한을 끄거나 Setup만 삭제해도 됩니다.",
                          "You can revoke install permission or remove JogakCloud Setup. Keep JogakCloud installed."),
                        t("JogakCloud 열기", "Open JogakCloud"));
                break;
            case CONFLICT:
            case NEWER:
                show(1, t("기존 앱을 유지합니다", "Keeping your current app"),
                        stage == Stage.CONFLICT ? t("기존 JogakCloud의 서명이 다릅니다.", "The installed JogakCloud has a different signature.") :
                        t("기존 버전보다 낮은 버전으로 바꿀 수 없습니다.", "This installer cannot downgrade your version."),
                        t("기존 앱을 삭제하지 마세요", "Keep the existing app"),
                        t("앱을 삭제하면 서버 데이터도 사라집니다. 같은 키로 서명된 업데이트를 사용하세요.",
                          "Uninstalling deletes server data. Use an update signed by the same key."), null);
                break;
            case UNSUPPORTED:
                show(1, t("ARM64 기기 필요", "ARM64 device required"), "JogakCloud",
                        t("이 기기는 지원되지 않습니다.", "This device is unsupported."),
                        t("ARM64 Android 폰에서 설치하세요.", "Use an ARM64 Android phone."), null);
                break;
            case FAILED:
                show(1, t("앱 준비 실패", "Could not prepare the app"),
                        t("다운로드 또는 파일 확인에 실패했습니다.", "A download or verification failed."),
                        t("연결과 저장 공간을 확인하세요", "Check your network and storage"),
                        space, t("다시 시도", "Retry"));
                break;
        }
    }
}
