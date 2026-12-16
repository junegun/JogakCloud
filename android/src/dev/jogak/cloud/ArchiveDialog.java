package dev.jogak.cloud;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.text.Editable;
import android.text.InputType;
import android.view.View;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.text.SimpleDateFormat;
import java.util.Arrays;
import java.util.Date;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicBoolean;

/** Only a document URI crosses the system picker. Passwords stay in the native UI. */
final class ArchiveDialog {
    private static final int PICK = 0x4a60;
    private static final AtomicBoolean busy = new AtomicBoolean();
    private final MainActivity activity;
    private AlertDialog active;

    ArchiveDialog(MainActivity activity) { this.activity = activity; }

    void dismiss() {
        if (active != null) active.dismiss();
        active = null;
    }

    void open(boolean ko) {
        if (busy.get()) {
            toast(activity, ko ? "백업 또는 복원 작업이 진행 중입니다." : "A transfer is already in progress.");
            return;
        }
        String[] choices = ko ? new String[]{"암호화 백업 만들기", "백업에서 복원하기"}
                              : new String[]{"Create encrypted backup", "Restore from backup"};
        active = new AlertDialog.Builder(activity)
                .setTitle(ko ? "백업 및 복원" : "Backup and restore")
                .setItems(choices, (d, i) -> choose(ko, i == 1))
                .setNegativeButton(ko ? "취소" : "Cancel", null).show();
    }

    private void choose(boolean ko, boolean restore) {
        Intent picker = new Intent(restore ? Intent.ACTION_OPEN_DOCUMENT : Intent.ACTION_CREATE_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE)
                .setType(restore ? "*/*" : "application/octet-stream");
        if (!restore) {
            String time = new SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(new Date());
            picker.putExtra(Intent.EXTRA_TITLE, "JogakCloud-" + time + ".jogak");
        }
        try {
            // Encode only these two booleans so activity recreation is harmless.
            activity.startActivityForResult(picker, PICK + (restore ? 2 : 0) + (ko ? 1 : 0));
        } catch (RuntimeException unavailable) {
            toast(activity, ko ? "파일 선택기를 열 수 없습니다." : "The file picker is unavailable.");
        }
    }

    boolean result(int requestCode, int resultCode, Intent data) {
        if (requestCode < PICK || requestCode > PICK + 3) return false;
        if (resultCode != Activity.RESULT_OK || activity.isFinishing() || activity.isDestroyed()) return true;
        boolean ko = (requestCode & 1) != 0, restore = (requestCode & 2) != 0;
        Uri uri = data == null ? null : data.getData();
        if (uri == null || !ContentResolver.SCHEME_CONTENT.equals(uri.getScheme())
                || uri.getAuthority() == null) {
            toast(activity, ko ? "파일을 다시 선택하세요." : "Choose the document again.");
        } else {
            prompt(ko, restore, uri);
        }
        return true;
    }

    private EditText password(String hint, int action) {
        EditText box = new EditText(activity);
        box.setSingleLine(true);
        box.setHint(hint);
        box.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD
                | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        box.setImeOptions(EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING | action);
        box.setSaveEnabled(false);
        box.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        box.setImportantForContentCapture(View.IMPORTANT_FOR_CONTENT_CAPTURE_NO);
        return box;
    }

    private void prompt(boolean ko, boolean restore, Uri uri) {
        LinearLayout form = new LinearLayout(activity);
        form.setOrientation(LinearLayout.VERTICAL);
        int pad = Math.round(24 * activity.getResources().getDisplayMetrics().density);
        form.setPadding(pad, pad / 2, pad, 0);
        TextView warning = new TextView(activity);
        warning.setText(restore
            ? (ko ? "신뢰하는 백업만 선택하세요. 복원을 시작하면 JogakCloud 서비스가 잠시 중단되고 Wi-Fi 공유가 꺼집니다."
                  : "Use only a trusted backup. Starting a restore temporarily stops JogakCloud services and turns off Wi-Fi sharing.")
            : (ko ? "서비스 데이터와 접속 비밀번호를 암호화합니다. 백업 중 JogakCloud 서비스가 잠시 중단됩니다. 백업 암호를 잊으면 복원할 수 없습니다."
                  : "Service data and credentials will be encrypted. JogakCloud services pause during backup. Keep your passphrase safe. It cannot be recovered."));
        form.addView(warning);
        EditText first = password(ko ? "백업 암호 (12자 이상)" : "Passphrase (12+ characters)", EditorInfo.IME_ACTION_NEXT);
        EditText second = password(ko ? "암호 다시 입력" : "Confirm passphrase", EditorInfo.IME_ACTION_DONE);
        form.addView(first);
        form.addView(second);
        CheckBox replace = new CheckBox(activity);
        if (restore) {
            replace.setText(ko ? "현재 네 서비스의 데이터와 접속 비밀번호를 백업 내용으로 덮어씁니다. 이 작업은 되돌릴 수 없습니다."
                               : "Replace all four services’ data and passwords with this backup. This cannot be undone.");
            replace.setFilterTouchesWhenObscured(true);
            form.addView(replace);
        }
        ScrollView scroll = new ScrollView(activity);
        scroll.addView(form);
        AlertDialog dialog = new AlertDialog.Builder(activity)
                .setTitle(restore ? (ko ? "백업 복원" : "Restore backup") : (ko ? "암호화 백업" : "Encrypted backup"))
                .setView(scroll)
                .setNegativeButton(ko ? "취소" : "Cancel", null)
                .setPositiveButton(restore ? (ko ? "덮어쓰기" : "Replace data") : (ko ? "백업" : "Back up"), null)
                .create();
        active = dialog;
        dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        dialog.setOnDismissListener(d -> {
            first.getText().clear();
            second.getText().clear();
            if (active == dialog) active = null;
        });
        dialog.show();
        android.widget.Button confirm = dialog.getButton(AlertDialog.BUTTON_POSITIVE);
        confirm.setFilterTouchesWhenObscured(true);
        if (restore) {
            confirm.setTextColor(0xffb33039);
            confirm.setEnabled(false);
            replace.setOnCheckedChangeListener((v, checked) -> confirm.setEnabled(checked));
        }
        confirm.setOnClickListener(v -> {
            if (restore && !replace.isChecked()) return;
            Editable text = first.getText(), repeated = second.getText();
            if (Character.codePointCount(text, 0, text.length()) < 12) {
                first.setError(ko ? "12자 이상 입력하세요." : "Enter at least 12 characters.");
                first.requestFocus();
                return;
            }
            if (!android.text.TextUtils.equals(text, repeated)) {
                second.setError(ko ? "암호가 일치하지 않습니다." : "The passphrases do not match.");
                second.requestFocus();
                return;
            }
            if (!busy.compareAndSet(false, true)) return;
            char[] passphrase = new char[text.length()];
            text.getChars(0, text.length(), passphrase, 0);
            dialog.dismiss();
            Context app = activity.getApplicationContext();
            toast(app, ko ? "작업이 끝날 때까지 앱을 열어 두세요." : "Keep the app open until the transfer finishes.");
            new Thread(() -> transfer(app, ko, restore, uri, passphrase), "jogak-archive").start();
        });
    }

    private static void transfer(Context app, boolean ko, boolean restore, Uri uri, char[] passphrase) {
        String message;
        try {
            CloudService service = CloudService.current();
            if (service == null) throw new IOException();
            ContentResolver resolver = app.getContentResolver();
            if (restore) {
                try (InputStream in = resolver.openInputStream(uri)) {
                    if (in == null) throw new IOException();
                    service.transfer(true, in, null, passphrase);
                }
                message = ko ? "복원이 끝났습니다. Wi-Fi 공유는 꺼져 있습니다." : "Restore complete. Wi-Fi sharing remains off.";
            } else {
                try (OutputStream out = resolver.openOutputStream(uri, "wt")) {
                    if (out == null) throw new IOException();
                    service.transfer(false, null, out, passphrase);
                }
                message = ko ? "암호화 백업을 저장했습니다." : "Encrypted backup saved.";
            }
        } catch (Exception failure) {
            message = restore
                ? (ko ? "복원 실패. 암호, 백업 파일, 여유 공간을 확인하세요." : "Restore failed. Check the passphrase, backup file and free space.")
                : (ko ? "백업 실패. 저장 위치와 여유 공간을 확인한 뒤 새 파일로 다시 시도하세요."
                      : "Backup failed. Check the destination and free space, then choose a new file.");
        } finally {
            Arrays.fill(passphrase, '\0');
            busy.set(false);
        }
        String notice = message;
        new Handler(Looper.getMainLooper()).post(() -> toast(app, notice));
    }

    private static void toast(Context context, String text) {
        Toast.makeText(context, text, Toast.LENGTH_LONG).show();
    }
}
