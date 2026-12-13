// Mobile menu, navbar border on scroll, and current year in the footer.
(function () {
  const nav = document.getElementById('nav');
  const toggle = document.getElementById('navToggle');
  const links = document.getElementById('navLinks');

  if (toggle && links) {
    toggle.addEventListener('click', () => {
      const open = links.classList.toggle('is-open');
      toggle.setAttribute('aria-expanded', String(open));
    });
    links.querySelectorAll('a').forEach((a) =>
      a.addEventListener('click', () => {
        links.classList.remove('is-open');
        toggle.setAttribute('aria-expanded', 'false');
      })
    );
  }

  const onScroll = () => nav && nav.classList.toggle('is-scrolled', window.scrollY > 8);
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();

  // WhatsApp: on a computer, open the chat straight in WhatsApp Web;
  // on a phone, keep wa.me, which opens the WhatsApp app.
  const wa = document.getElementById('whatsappLink');
  const isPhone = /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent);
  if (wa && !isPhone) {
    const url = new URL(wa.href);
    const phone = url.pathname.replace(/\D/g, '');
    const text = url.searchParams.get('text') || '';
    wa.href = 'https://web.whatsapp.com/send?phone=' + phone + (text ? '&text=' + encodeURIComponent(text) : '');
  }

  const year = document.getElementById('year');
  if (year) year.textContent = new Date().getFullYear();
})();
