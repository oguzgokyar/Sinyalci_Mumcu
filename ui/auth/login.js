// ui/auth/login.js — giriş formu (JSON POST; çerez sunucuda HttpOnly olarak ayarlanır)
(function () {
  const form = document.getElementById('login-form');
  const btn = document.getElementById('login-submit');
  const err = document.getElementById('login-error');

  function showError(msg) {
    err.textContent = msg;
    err.style.display = 'block';
  }

  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    err.style.display = 'none';
    const username = document.getElementById('login-username').value.trim();
    const password = document.getElementById('login-password').value;
    if (!username || !password) { showError('Kullanıcı adı ve şifre gerekli.'); return; }
    btn.disabled = true;
    btn.textContent = 'Giriş yapılıyor...';
    try {
      const res = await fetch('/api/v1/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ username, password }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        window.location.replace('/');
        return;
      }
      showError(data.detail || 'Giriş başarısız.');
    } catch (e) {
      showError('Sunucuya ulaşılamadı. Bağlantınızı kontrol edin.');
    } finally {
      btn.disabled = false;
      btn.textContent = 'Giriş Yap';
    }
  });
})();
