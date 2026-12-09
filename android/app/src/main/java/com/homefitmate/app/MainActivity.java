package com.homefitmate.app;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.window.OnBackInvokedDispatcher;
import android.view.WindowInsets;
import android.widget.FrameLayout;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

/**
 * 홈핏 메이트 앱 화면.  담당: 고의찬
 *
 * 1) 켜지면 파이썬을 시작하고 homefit.mobile.start()로 폰 안에 Flask 서버를 띄운다.
 * 2) 그 주소(http://127.0.0.1:포트)를 WebView로 연다. 화면과 계산은 전부 파이썬 앱이 한다.
 * 3) 자바 쪽은 웹 화면이 못 하는 일만 맡는다: 카메라 권한, 영상 파일 고르기, 뒤로 가기, 바깥 링크.
 */
public class MainActivity extends Activity {
    private static final String TAG = "HomeFit";
    private static final int REQ_CAMERA = 1;
    private static final int REQ_FILE = 2;

    private WebView web;
    private String home;                              // 폰 안 서버 주소
    private PermissionRequest pendingCamera;          // 카메라 권한을 묻는 동안 기다리는 웹 요청
    private ValueCallback<Uri[]> pendingFile;         // 영상 파일 고르기를 기다리는 웹 요청

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        web = new WebView(this);
        FrameLayout root = new FrameLayout(this);      // WebView는 자기 여백을 무시하므로 바깥 틀에 여백을 준다
        root.addView(web);
        setContentView(root);
        fitSystemBars(root);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        web.setWebViewClient(new LocalOnlyClient());
        web.setWebChromeClient(new CameraAndFileClient());
        web.loadDataWithBaseURL(null, LOADING, "text/html", "utf-8", null);

        if (Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::goBack);
        }
        startServer();
    }

    /** 파이썬 시작과 서버 띄우기는 몇 초 걸리므로 화면을 멈추지 않게 따로 돌린다. */
    private void startServer() {
        new Thread(() -> {
            try {
                if (!Python.isStarted()) Python.start(new AndroidPlatform(this));
                int port = Python.getInstance().getModule("homefit.mobile")
                        .callAttr("start", getFilesDir().getAbsolutePath()).toInt();
                home = "http://127.0.0.1:" + port;
                runOnUiThread(() -> web.loadUrl(home + "/"));
            } catch (Throwable e) {
                Log.e(TAG, "서버를 시작하지 못했어요", e);
                runOnUiThread(() -> web.loadDataWithBaseURL(null, FAILED, "text/html", "utf-8", null));
            }
        }, "homefit-start").start();
    }

    /** 안드로이드 15+는 화면이 상태 표시줄 밑까지 그려지므로 그만큼 띄운다. */
    private void fitSystemBars(FrameLayout root) {
        if (Build.VERSION.SDK_INT < 30) return;
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.ime());
            v.setPadding(bars.left, bars.top, bars.right, bars.bottom);
            return WindowInsets.CONSUMED;
        });
    }

    private void goBack() {
        if (web.canGoBack()) web.goBack();
        else finish();
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {            // 안드로이드 12 이하
        goBack();
    }

    /** 폰 안 서버 주소는 앱 안에서 열고, 바깥 링크는 기본 브라우저로 넘긴다. */
    private class LocalOnlyClient extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            if ("127.0.0.1".equals(url.getHost())) return false;
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, url));
            } catch (Exception e) {
                Log.w(TAG, "링크를 열 앱이 없어요: " + url);
            }
            return true;
        }
    }

    private class CameraAndFileClient extends WebChromeClient {
        @Override
        public void onPermissionRequest(PermissionRequest request) {
            runOnUiThread(() -> {
                boolean wantsCamera = false;
                for (String r : request.getResources()) {
                    if (PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(r)) wantsCamera = true;
                }
                boolean fromApp = request.getOrigin() != null
                        && "127.0.0.1".equals(request.getOrigin().getHost());
                if (!wantsCamera || !fromApp) {         // 우리 화면의 카메라 요청만 받는다
                    request.deny();
                } else if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
                    request.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
                } else {
                    pendingCamera = request;
                    requestPermissions(new String[]{Manifest.permission.CAMERA}, REQ_CAMERA);
                }
            });
        }

        @Override
        public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
            if (pendingFile != null) pendingFile.onReceiveValue(null);
            pendingFile = callback;
            try {
                startActivityForResult(params.createIntent(), REQ_FILE);
            } catch (Exception e) {
                pendingFile = null;
                return false;
            }
            return true;
        }
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(code, permissions, results);
        if (code != REQ_CAMERA || pendingCamera == null) return;
        if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) {
            pendingCamera.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
        } else {
            pendingCamera.deny();               // 웹 화면이 "카메라를 쓸 수 없어요" 안내를 띄운다
        }
        pendingCamera = null;
    }

    @Override
    protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (code != REQ_FILE || pendingFile == null) return;
        pendingFile.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data));
        pendingFile = null;
    }

    private static final String PAGE =
            "<html><head><meta name='viewport' content='width=device-width'></head>"
            + "<body style='margin:0;height:100vh;display:flex;align-items:center;justify-content:center;"
            + "background:#F0EBEA;font-family:sans-serif;color:#111;text-align:center'>%s</body></html>";
    private static final String LOADING = String.format(PAGE, "<div><b>홈핏 메이트</b><br><small>준비하는 중…</small></div>");
    private static final String FAILED = String.format(PAGE, "<div><b>앱을 시작하지 못했어요</b><br><small>앱을 껐다가 다시 켜 주세요.</small></div>");
}
