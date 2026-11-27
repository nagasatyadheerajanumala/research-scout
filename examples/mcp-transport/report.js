const select = document.querySelector('#source-filter');
const cards = [...document.querySelectorAll('.evidence-card')];
if (select) {
  select.closest('label').hidden = false;
  const update = () => {
    let visible = 0;
    cards.forEach(card => {
      card.hidden = select.value !== 'all' && card.dataset.status !== select.value;
      if (!card.hidden) visible += 1;
    });
    document.querySelector('#filter-count').textContent = `${visible} of ${cards.length} sources shown`;
  };
  select.addEventListener('change', update);
  update();
  window.addEventListener('hashchange', () => {
    if (cards.some(card => `#${card.id}` === window.location.hash)) {
      select.value = 'all';
      update();
      document.getElementById(window.location.hash.slice(1))?.scrollIntoView();
    }
  });
}
