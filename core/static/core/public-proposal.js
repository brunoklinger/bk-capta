// Keep the company identity readable when an uploaded logo is unavailable.
document.querySelectorAll('[data-company-logo]').forEach((container) => {
  const image = container.querySelector('img');
  const fallback = container.querySelector('.company-monogram');
  if (!image || !fallback) return;
  const showFallback = () => {
    image.hidden = true;
    fallback.hidden = false;
  };
  image.addEventListener('error', showFallback, { once: true });
  if (image.complete && image.naturalWidth === 0) showFallback();
});
