/* AgriPulse platform modes (PC / Android / Apple). Load in <head>, NOT deferred. */

/* 1) detect + manual override */
/* AgriPulse platform mode: auto-detect (Android / Apple / PC) + manual override */
(function(){var d=document.documentElement,ua=navigator.userAgent||"",saved=null;
try{saved=localStorage.getItem("ap_platform")}catch(e){}
try{if(!localStorage.getItem("ap_font19"))d.setAttribute("data-pf-font","1")}catch(e){}
function auto(){if(/Android/i.test(ua))return"android";
if(/iPhone|iPad|iPod/i.test(ua)||(/Macintosh/i.test(ua)&&navigator.maxTouchPoints>1))return"apple";return"pc"}
window.__apPlatform={auto:auto,set:function(m){var ok=m==="pc"||m==="android"||m==="apple";
try{ok?localStorage.setItem("ap_platform",m):localStorage.removeItem("ap_platform")}catch(e){}
d.setAttribute("data-platform",ok?m:auto());d.setAttribute("data-platform-src",ok?"manual":"auto");
document.dispatchEvent(new CustomEvent("ap-platform"))},get:function(){return d.getAttribute("data-platform")},manual:function(){return d.getAttribute("data-platform-src")==="manual"}};
var m=(saved==="pc"||saved==="android"||saved==="apple")?saved:null;
d.setAttribute("data-platform",m||auto());d.setAttribute("data-platform-src",m?"manual":"auto")})();

/* 2) native-app flag + --ap-vh */
(function(){try{var d=document.documentElement,C=window.Capacitor;
 var native=!!(C&&C.isNativePlatform&&C.isNativePlatform());
 d.classList.add(native?"ap-native":"ap-web");
 if(/Android/i.test(navigator.userAgent))d.classList.add("ap-android");
 var vh=function(){d.style.setProperty("--ap-vh",window.innerHeight*0.01+"px")};
 vh();window.addEventListener("resize",vh);window.addEventListener("orientationchange",vh);
}catch(e){}})();

/* 3) mode switch bar (Auto | PC | Android | Apple) */
(function(){
  var P=window.__apPlatform; if(!P) return;
  var L={auto:"Auto",pc:"PC",android:"Android",apple:"Apple"};
  function build(){
    if(document.getElementById("pf-bar")||!document.body) return;
    var bar=document.createElement("div"); bar.id="pf-bar"; bar.setAttribute("role","group"); bar.setAttribute("aria-label","Device style");
    var lab=document.createElement("span"); lab.className="pf-l"; lab.textContent="Style:"; bar.appendChild(lab);
    ["auto","pc","android","apple"].forEach(function(k){
      var b=document.createElement("button"); b.type="button"; b.setAttribute("data-pf",k); b.textContent=L[k];
      b.addEventListener("click",function(){P.set(k)}); bar.appendChild(b);
    });
    document.body.insertBefore(bar,document.body.firstChild);
    sync();
  }
  function sync(){
    var bar=document.getElementById("pf-bar"); if(!bar) return;
    var cur=P.get(), man=P.manual();
    [].forEach.call(bar.querySelectorAll("button"),function(b){
      var k=b.getAttribute("data-pf"), on=man?(k===cur):(k==="auto");
      b.setAttribute("aria-pressed",on?"true":"false");
      if(k==="auto") b.textContent="Auto ("+L[P.auto()]+")";
    });
  }
  document.addEventListener("ap-platform",sync);
  /* Android ripple origin */
  document.addEventListener("pointerdown",function(e){
    if(P.get()!=="android")return;
    var t=e.target&&e.target.closest&&e.target.closest("button,a,.h19-tile,.h19-ct");if(!t)return;
    var r=t.getBoundingClientRect();t.style.setProperty("--rx",(e.clientX-r.left)+"px");t.style.setProperty("--ry",(e.clientY-r.top)+"px");
  },true);
  /* user picked a font in Settings -> platform default font steps aside */
  document.addEventListener("click",function(e){if(e.target&&e.target.closest&&e.target.closest("[data-font]"))document.documentElement.removeAttribute("data-pf-font")},true);
  if(document.readyState==="loading") document.addEventListener("DOMContentLoaded",build); else build();
})();

/* 4) layout forcing: mode decides layout, not window size */
/* AgriPulse: chosen mode decides the LAYOUT (not only colours).
   Android/Apple -> phone layout (bottom tab bar, one column). PC -> desktop layout (sidebar). */
(function(){
  var P=window.__apPlatform; if(!P) return;
  var d=document.documentElement, orig=new Map(), vp=null, vpOrig=null, busy=false;
  function mode(){return P.get()}
  function realW(){return window.innerWidth||d.clientWidth||1024}
  function vw(){
    var w=realW(), m=mode();
    if(m==="pc") return w>=961?w:1280;
    return w<=600?w:430;
  }
  window.__apVW=vw;
  function px(v,u){v=parseFloat(v);return u==="em"||u==="rem"?v*16:v}
  function fix(txt,W){
    return txt.replace(/\(\s*(min|max)-width\s*:\s*([\d.]+)(px|em|rem)\s*\)/gi,function(_,k,v,u){
      var n=px(v,u), ok=(k.toLowerCase()==="min")?(W>=n):(W<=n);
      return ok?"(min-width:0px)":"(min-width:99999px)";
    });
  }
  function walk(rules,W,force){
    for(var i=0;i<rules.length;i++){
      var r=rules[i];
      if(r.type===4){ // CSSMediaRule
        var t=r.media.mediaText;
        if(!orig.has(r)) orig.set(r,t);
        var o=orig.get(r);
        var nt=force?fix(o,W):o;
        if(nt!==t){try{r.media.mediaText=nt}catch(e){}}
      }
      if(r.cssRules&&r.cssRules.length) walk(r.cssRules,W,force);
    }
  }
  function viewport(){
    if(!vp){vp=document.querySelector('meta[name=viewport]'); if(vp) vpOrig=vp.getAttribute("content")}
    if(!vp) return;
    // phone forced into PC mode -> render as a desktop page; otherwise normal
    var phoneReal=realW()<961 && (window.matchMedia&&matchMedia("(pointer:coarse)").matches);
    if(mode()==="pc"&&phoneReal&&screen.width<961) vp.setAttribute("content","width=1280,initial-scale="+(screen.width/1280).toFixed(3)+",viewport-fit=cover");
    else vp.setAttribute("content",vpOrig);
  }
  function apply(){
    if(busy) return; busy=true;
    try{
      var m=mode(), W=vw(), rw=realW();
      var force=(Math.abs(W-rw)>1);
      for(var i=0;i<document.styleSheets.length;i++){
        var s=document.styleSheets[i], rules;
        try{rules=s.cssRules}catch(e){continue}
        if(rules) walk(rules,W,force);
      }
      d.setAttribute("data-pf-layout",W>=961?"desktop":"phone");
      viewport();
      window.dispatchEvent(new Event("resize"));
    }finally{busy=false}
  }
  var raf=0;
  function soon(){cancelAnimationFrame(raf);raf=requestAnimationFrame(apply)}
  document.addEventListener("ap-platform",function(){setTimeout(apply,0);setTimeout(apply,250)});
  window.addEventListener("load",apply);
  var lastW=realW();
  window.addEventListener("resize",function(){if(busy)return;var w=realW();if(w!==lastW){lastW=w;soon()}});
  if(document.readyState==="complete") apply(); else document.addEventListener("DOMContentLoaded",apply);
})();
