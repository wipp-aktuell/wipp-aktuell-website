(() => {
  const parts = new Intl.DateTimeFormat('de-DE', {
    timeZone: 'Europe/Berlin',
    year: 'numeric',
    month: 'numeric',
    day: 'numeric'
  }).formatToParts(new Date());

  const number = type =>
    Number(parts.find(p => p.type === type).value);

  if (
    number('year') !== 2026 ||
    number('month') !== 12 ||
    number('day') < 18 ||
    number('day') > 26
  ) {
    return;
  }

  const brand = document.querySelector('.masthead .brand');

  if (!brand || brand.querySelector('.christmas-hat')) {
    return;
  }

  brand.classList.add('has-christmas-hat');

  const hat = document.createElement('span');
  hat.className = 'christmas-hat';
  hat.setAttribute('aria-hidden', 'true');
  hat.appendChild(document.createElement('span'));

  brand.appendChild(hat);
})();
