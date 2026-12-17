package dev.jogak.cloud;

/** Public landing page. Only the phone dashboard can issue a sign-in code. */
final class LanLogin {
    private LanLogin() {}

    static String template() { return template(false); }

    static String template(boolean trustedNetwork) {
        return HTML.replace("@TRUSTED_BROWSER@", trustedNetwork ?
                "<label class='remember'><input id='remember' type='checkbox' autocomplete='off'>" +
                "<span id='rememberTitle'></span></label><p id='rememberHelp'></p>" : "");
    }

    private static final String HTML =
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>\n" +
        "<meta name='viewport' content='width=device-width,initial-scale=1'><title>JogakCloud</title>\n" +
        "<style>\n" +
        "*{box-sizing:border-box}\n" +
        "body{margin:0;background:#f4f8ff;color:#172949;font:15px/1.55 -apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo','Noto Sans KR',sans-serif;letter-spacing:-.02em;word-break:keep-all;overflow-wrap:anywhere}\n" +
        "main{width:min(440px,92%);margin:clamp(20px,9vh,100px) auto 24px}\n" +
        "header,.brand,#languages{display:flex;align-items:center}\n" +
        "header{justify-content:space-between;gap:8px;flex-wrap:wrap;margin:0 0 18px}\n" +
        ".brand{gap:8px;font-size:23px;font-weight:780;letter-spacing:-1px}.blue{color:#376bec}\n" +
        "button{font:inherit;font-weight:650;cursor:pointer;border:0}\n" +
        "button:focus-visible,input:focus{outline:3px solid #6892f5;outline-offset:3px}\n" +
        "#languages{background:#e6efff;border-radius:11px;padding:3px;gap:2px}\n" +
        "#languages button{background:none;color:#425b85;font-size:13px;border-radius:8px;min-height:34px;padding:6px 11px}\n" +
        "#languages [aria-pressed=true]{background:#fff;color:#2457c7;box-shadow:0 1px 4px #1b478529}\n" +
        "section{background:#fff;border:1px solid #dbe5f3;border-radius:19px;box-shadow:0 6px 20px #234d8810;overflow:hidden}\n" +
        ".sky{display:block;width:100%;background:linear-gradient(#a8d8ff,#e3f6ff)}\n" +
        "form{padding:clamp(18px,6vw,30px)}\n" +
        "h1{margin:0;font-size:26px;line-height:1.25;letter-spacing:-.04em}\n" +
        "p{margin:10px 0 0;color:#496182}\n" +
        "label{display:block;font-weight:650;margin:22px 0 7px}\n" +
        "#code{width:100%;border:1px solid #9db6d8;border-radius:11px;padding:13px 0 13px .3em;text-align:center;color:inherit;font:600 clamp(18px,6vw,24px) ui-monospace,monospace;letter-spacing:.3em}\n" +
        "input[aria-invalid=true]{border-color:#b42335}#error{color:#a2182b;font-size:14px}#error:empty{margin:0}\n" +
        ".remember{display:flex;align-items:center;gap:8px;margin:17px 0 0;cursor:pointer}\n" +
        "#remember{width:18px;height:18px;margin:0;accent-color:#2862d9}#rememberHelp{font-size:13px;margin:3px 0 0 26px}\n" +
        "#submit{margin-top:16px;width:100%;padding:12px;background:#2862d9;color:#fff;border-radius:11px}\n" +
        "#submit:hover{background:#1d50be}#submit:disabled{opacity:.65;cursor:wait}\n" +
        "#verify{font-size:14px;padding:12px 15px;background:#eff5ff;border-radius:10px;margin-top:15px;color:#324f7e}\n" +
        "</style></head><body><main><header>\n" +
        "<div class='brand'><svg aria-hidden='true' width='40' height='31' viewBox='0 0 40 31' shape-rendering='crispEdges'>" +
        "<path fill='#4073ed' d='M1 13h5V8h6V3h15v5h5v5h6v11h-5v4H6v-4H1z'/>" +
        "<path fill='#75bcff' d='M1 13h5V8h6V3h15v4H14v5H8v5H1z'/>" +
        "<path fill='white' d='M12 14h3v5h-3zm12 0h3v5h-3zm-7 6h5v2h-5z'/></svg>" +
        "<span>Jogak<span class='blue'>Cloud</span></span></div>\n" +
        "<div id='languages' role='group'><button id='en' lang='en' aria-label='English'>EN</button>" +
        "<button id='ko' lang='ko'>한국어</button></div></header>\n" +
        "<section><svg class='sky' aria-hidden='true' viewBox='0 0 140 24' shape-rendering='crispEdges'>" +
        "<path fill='#ffce5b' d='M107 7h2V5h2V3h7v2h2v2h2v7h-2v2h-2v2h-7v-2h-2v-2h-2z'/>" +
        "<path fill='white' d='M10 10h4V7h3V5h7v2h3v3h6v3H10zM65 6h2V4h6v2h4v2H65zM112 13h5v-3h8v3h5v3h-18z'/>" +
        "<path fill='#a2c4fa' d='M0 16h16v2h19v-3h10v-2h10v3h9v3h12v-2h15v-2h8v2h12v3h29v4H0z'/>" +
        "<path fill='#85dacc' d='M0 20h14v-2h12v2h15v2h24v-2h17v-2h10v2h9v2h39v2H0z'/>" +
        "<path fill='#58b9ad' d='M0 21h20v1h14v2H0zM88 24v-2h22v-2h14v-2h16v6z'/></svg>\n" +
        "<noscript>Enable JavaScript to sign in. 로그인하려면 자바스크립트를 켜세요.</noscript>\n" +
        "<form id='login' method='post' novalidate hidden><h1 id='title'></h1><p id='guide'></p><p id='verify'></p>\n" +
        "<label id='label' for='code'></label><input id='code' type='password' autocomplete='one-time-code' " +
        "inputmode='numeric' pattern='[0-9]{8}' required aria-describedby='guide verify error'>\n" +
        "@TRUSTED_BROWSER@" +
        "<p id='error' role='alert'></p><button id='submit' type='submit'></button></form></section></main>\n" +
        "<script nonce='@SCRIPT_NONCE@'>\n" +
        "'use strict';\n" +
        "const copy={en:{language:'Language',title:'Sign in to the dashboard',\n" +
        " guide:'On your phone, open JogakCloud and go to Settings → Wi-Fi sharing to generate a one-time code.',\n" +
        " verify:'Before entering the code, check that the SHA-256 certificate fingerprint in your browser matches the one on your phone.',\n" +
        " rememberTitle:'Stay signed in for 30 days',rememberHelp:'Only on this trusted Wi-Fi network. Leave unchecked on a shared device.',\n" +
        " label:'8-digit code',submit:'Sign in',busy:'Signing in…',invalid:'Enter all 8 digits of the code.',\n" +
        " denied:'This code is incorrect or has expired. Generate a new code on your phone.',\n" +
        " limited:'Too many attempts. Wait a while before trying again.',\n" +
        " failed:'Could not sign in. Check your Wi-Fi connection and try again.'},\n" +
        "ko:{language:'언어',title:'대시보드 로그인',\n" +
        " guide:'휴대폰에서 JogakCloud를 열고 설정 → Wi-Fi 공유에서 일회용 코드를 발급하세요.',\n" +
        " verify:'코드를 입력하기 전에 브라우저와 휴대폰에 표시된 인증서 지문(SHA-256)이 일치하는지 확인하세요.',\n" +
        " rememberTitle:'이 브라우저에서 30일간 로그인 유지',rememberHelp:'이 Wi-Fi에서만 유지됩니다. 공용 기기에서는 선택하지 마세요.',\n" +
        " label:'일회용 코드 8자리',submit:'로그인',busy:'로그인 중…',invalid:'숫자 8자리를 모두 입력하세요.',\n" +
        " denied:'코드가 틀렸거나 만료됐습니다. 휴대폰에서 새 코드를 발급하세요.',\n" +
        " limited:'시도 횟수를 초과했습니다. 잠시 후 다시 시도하세요.',\n" +
        " failed:'로그인할 수 없습니다. Wi-Fi 연결을 확인하고 다시 시도하세요.'}};\n" +
        "const $=id=>document.getElementById(id),code=$('code'),form=$('login'),preference='jogakcloud.language';\n" +
        "const remember=$('remember');\n" +
        "let lang=/^ko(?:-|$)/i.test(navigator.language)?'ko':'en',error='',busy=false;\n" +
        "try{const saved=localStorage.getItem(preference);if(saved==='en'||saved==='ko')lang=saved}catch{}\n" +
        "function render(){\n" +
        " const text=copy[lang];document.documentElement.lang=lang;document.title='JogakCloud · '+text.title;\n" +
        " for(const id of ['title','guide','verify','label'])$(id).textContent=text[id];\n" +
        " if(remember){$('rememberTitle').textContent=text.rememberTitle;$('rememberHelp').textContent=text.rememberHelp;remember.disabled=busy}\n" +
        " $('languages').setAttribute('aria-label',text.language);\n" +
        " for(const id of ['en','ko'])$(id).setAttribute('aria-pressed',String(lang===id));\n" +
        " $('submit').textContent=busy?text.busy:text.submit;$('submit').disabled=busy;code.readOnly=busy;\n" +
        " code.setAttribute('aria-invalid',String(error==='invalid'||error==='denied'));\n" +
        " $('error').textContent=error?text[error]:'';\n" +
        "}\n" +
        "for(const id of ['en','ko'])$(id).onclick=()=>{lang=id;try{localStorage.setItem(preference,lang)}catch{}render()};\n" +
        "code.oninput=()=>{code.value=code.value.replace(/[\\s-]/g,'');if(error){error='';render()}};\n" +
        "form.onsubmit=async event=>{\n" +
        " event.preventDefault();if(busy)return;\n" +
        " if(!/^[0-9]{8}$/.test(code.value)){error='invalid';render();code.focus();return}\n" +
        " const pin=code.value;code.value='';busy=true;error='';render();\n" +
        " try{\n" +
        "  const headers={'X-JogakCloud':'1','X-Jogak-Code':pin};\n" +
        "  if(remember&&remember.checked)headers['X-Jogak-Remember']='1';\n" +
        "  const result=await fetch('/login',{method:'POST',credentials:'same-origin',redirect:'error',headers});\n" +
        "  if(result.status===200){location.replace('/');return}\n" +
        "  error=result.status===403?'denied':result.status===429?'limited':'failed';\n" +
        " }catch{error='failed'}\n" +
        " busy=false;render();code.focus();\n" +
        "};\n" +
        "window.addEventListener('pagehide',()=>{code.value='';if(remember)remember.checked=false});\n" +
        "render();form.hidden=false;\n" +
        "</script></body></html>";
}
