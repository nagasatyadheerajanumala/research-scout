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

const claimFilter = document.querySelector('#claim-filter');
if (claimFilter) {
  const claims = [...document.querySelectorAll('.claim-card')];
  claimFilter.closest('label').hidden = false;
  const updateClaims = () => {
    claims.forEach(card => {
      card.hidden = claimFilter.value === 'supported' ? card.dataset.verdict !== 'supported'
        : claimFilter.value === 'rejected' ? card.dataset.verdict === 'supported' : false;
    });
    document.querySelector('#claim-count').textContent = `${claims.filter(c => !c.hidden).length} of ${claims.length} claims shown`;
  };
  claimFilter.addEventListener('change', updateClaims);
  updateClaims();
}
