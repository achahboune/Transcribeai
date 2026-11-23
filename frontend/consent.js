/* Cookie notice + optional analytics for static pages. No tracking runs unless the visitor accepts. */
(function () {
  var KEY = 'cookie_consent', GA = '';
  var T = {
    en: { text: 'We use essential storage to keep you signed in. With your consent we also use analytics cookies to improve the site.', accept: 'Accept', decline: 'Decline', privacy: 'Privacy policy', manage: 'Cookie settings' },
    fr: { text: 'Nous utilisons un stockage essentiel pour vous garder connecté. Avec votre accord, nous utilisons aussi des cookies d\'analyse pour améliorer le site.', accept: 'Accepter', decline: 'Refuser', privacy: 'Politique de confidentialité', manage: 'Paramètres des cookies' },
    ar: { text: 'نستخدم تخزينًا أساسيًا لإبقائك مسجّلًا. وبموافقتك نستخدم أيضًا ملفات تعريف ارتباط للتحليلات لتحسين الموقع.', accept: 'موافق', decline: 'رفض', privacy: 'سياسة الخصوصية', manage: 'إعدادات الكوكيز' }
  };
  function lang() {
    try { var l = localStorage.getItem('ui_lang'); if (T[l]) return l; } catch (e) {}
    var n = (navigator.language || 'en').toLowerCase();
    return n.indexOf('ar') === 0 ? 'ar' : n.indexOf('fr') === 0 ? 'fr' : 'en';
  }
  function get() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function loadGA() {
    if (!GA || window.__gaLoaded || get() !== 'granted') return;
    window.__gaLoaded = true;
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag('js', new Date());
    window.gtag('config', GA, { anonymize_ip: true });
    var s = document.createElement('script');
    s.async = true; s.src = 'https://www.googletagmanager.com/gtag/js?id=' + encodeURIComponent(GA);
    document.head.appendChild(s);
  }
  function setConsent(v) {
    try { localStorage.setItem(KEY, v); } catch (e) {}
    var b = document.getElementById('cc-banner'); if (b) b.remove();
    if (v === 'granted') loadGA();
  }
  function banner() {
    if (document.getElementById('cc-banner')) return;
    var t = T[lang()], d = document.createElement('div');
    d.id = 'cc-banner'; d.setAttribute('role', 'region'); d.setAttribute('aria-label', 'Cookies');
    if (lang() === 'ar') d.dir = 'rtl';
    d.style.cssText = 'position:fixed;left:12px;right:12px;bottom:12px;z-index:9500;background:#fff;color:#0B1B2B;border:1px solid #B8DDFF;border-radius:14px;box-shadow:0 8px 30px rgba(0,0,0,.2);padding:14px 16px;display:flex;flex-wrap:wrap;gap:10px 16px;align-items:center;justify-content:space-between;max-width:760px;margin:0 auto;font:14px/1.5 "Space Grotesk",system-ui,sans-serif';
    d.innerHTML = '<p style="margin:0;flex:1 1 280px">' + t.text + ' <a href="/privacy" style="color:#0B1B2B">' + t.privacy + '</a></p>' +
      '<div style="display:flex;gap:8px;flex:1 1 auto;justify-content:flex-end"><button type="button" id="cc-no" style="min-height:44px;padding:0 18px;border-radius:100px;border:1px solid #B8DDFF;background:#fff;color:#0B1B2B;font:inherit;font-weight:600;cursor:pointer;flex:1">' + t.decline + '</button>' +
      '<button type="button" id="cc-yes" style="min-height:44px;padding:0 18px;border-radius:100px;border:1px solid #0D7A6C;background:#0D7A6C;color:#fff;font:inherit;font-weight:600;cursor:pointer;flex:1">' + t.accept + '</button></div>';
    document.body.appendChild(d);
    document.getElementById('cc-no').onclick = function () { setConsent('declined'); };
    document.getElementById('cc-yes').onclick = function () { setConsent('granted'); };
  }
  function addFooterLink() {
    var f = document.querySelector('footer'); if (!f || f.querySelector('[data-cookie-settings]')) return;
    var b = document.createElement('button'); b.type = 'button'; b.setAttribute('data-cookie-settings', '');
    b.textContent = T[lang()].manage; b.style.cssText = 'background:none;border:none;padding:0;font:inherit;color:inherit;text-decoration:underline;cursor:pointer';
    b.onclick = banner; f.appendChild(document.createTextNode(' · ')); f.appendChild(b);
  }
  function start() {
    addFooterLink();
    fetch('/api/public-config').then(function (r) { return r.ok ? r.json() : {}; }).then(function (c) { GA = (c && c.ga_id) || ''; loadGA(); }).catch(function () {});
    if (!get()) banner();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
