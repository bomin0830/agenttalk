// AgentTalk 사이트 공통 스크립트: 설치 페이지 OS 고르기 + 모든 「복사」 버튼
(function () {
  var tabs = document.querySelectorAll('.tabs button');
  if (tabs.length) {
    var ua = navigator.userAgent;
    var touchMac = /Macintosh/.test(ua) && navigator.maxTouchPoints > 1; // iPad
    var mobile = /Android|iPhone|iPad|iPod/.test(ua) || touchMac;
    var os = /Windows/.test(ua) ? 'windows'
           : (/Macintosh|Mac OS X/.test(ua) && !mobile) ? 'mac'
           : (/Linux|X11/.test(ua) && !mobile) ? 'linux' : null;
    var show = function (name) {
      tabs.forEach(function (t) { t.setAttribute('aria-pressed', String(t.dataset.os === name)); });
      document.querySelectorAll('[data-panel]').forEach(function (p) { p.hidden = p.dataset.panel !== name; });
    };
    tabs.forEach(function (t) { t.addEventListener('click', function () { show(t.dataset.os); }); });
    if (os) { show(os); } else {
      show('mac');
      document.getElementById('hint').textContent = '쓰는 컴퓨터를 위에서 골라 주세요.';
      if (mobile) document.getElementById('mobile').hidden = false;
    }
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
    return new Promise(function (ok, fail) {
      var ta = document.createElement('textarea');
      ta.value = text; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      var done = document.execCommand('copy'); document.body.removeChild(ta);
      done ? ok() : fail();
    });
  }
  // 설치 명령 복사 뒤 「GitHub 별」 안내: 브라우저마다 한 번만(localStorage). 복사는 먼저 끝난다
  var star = document.getElementById('star'), KEY = 'agenttalk-star-asked';
  var NEXT = {
    mac: '이제 터미널을 열고 ⌘ + V로 붙여 넣은 뒤 Enter를 누르세요.',
    windows: '이제 PowerShell을 열고 Ctrl + V로 붙여 넣은 뒤 Enter를 누르세요.',
    linux: '이제 터미널을 열고 Ctrl + Shift + V로 붙여 넣은 뒤 Enter를 누르세요.'
  };
  function asked() { try { return localStorage.getItem(KEY) === '1'; } catch (e) { return false; } }
  function askStar(panel) {
    if (!star || !star.showModal || asked() || star.open) return;
    try { localStorage.setItem(KEY, '1'); } catch (e) {}
    document.getElementById('star-next').textContent = NEXT[panel] || NEXT.mac;
    star.showModal();
  }
  if (star) {
    star.querySelectorAll('[data-close]').forEach(function (b) { b.addEventListener('click', function () { star.close(); }); });
    star.addEventListener('click', function (e) { if (e.target === star) star.close(); }); // 바깥(배경) 누르면 닫기
  }

  document.querySelectorAll('.copy').forEach(function (btn) {
    var timer;
    btn.addEventListener('click', function () {
      var text = btn.parentNode.querySelector('code').textContent;
      copyText(text).then(function () {
        btn.textContent = '복사됨'; btn.classList.add('done');
        clearTimeout(timer);
        timer = setTimeout(function () { btn.textContent = '복사'; btn.classList.remove('done'); }, 2000);
        var panel = btn.closest('[data-panel]');
        if (panel) askStar(panel.dataset.panel);
      }, function () {
        btn.textContent = '직접 복사해 주세요';
      });
    });
  });
})();
