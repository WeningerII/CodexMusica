/* exported listenHref, listenDestinations */
// Spotify indexes recordings by name. The longer demonstration query is specific to YouTube.
const listenHref = (name, instrument = false, service = 'YouTube') =>
  service === 'Spotify'
    ? 'https://open.spotify.com/search/' + encodeURIComponent(name)
    : 'https://www.youtube.com/results?search_query=' +
      encodeURIComponent(name + (instrument ? ' musical instrument solo demonstration' : ' music'));

function listenDestinations(name, instrument, esc) {
  return [
    ['YouTube', 'assets/services/youtube.png'],
    ['Spotify', 'assets/services/spotify.svg'],
  ]
    .map(([service, mark]) => {
      const label = `Search ${service} for ${esc(name)} (opens in a new tab)`;
      return `<a class="cm-btn cm-btn-outline cm-listen-service" href="${listenHref(name, instrument, service)}" target="_blank" rel="noopener noreferrer" aria-label="${label}" title="${label}"><img src="${mark}" width="24" height="24" alt="">${service}</a>`;
    })
    .join('');
}
